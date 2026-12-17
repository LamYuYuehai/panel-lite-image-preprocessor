"""Final vector authority and explicit raster validation.

No image pixels, centers, ideal circles or morphological erosions are invented.
Shared separators are fixed per pair; clips are always applied to the original
candidate polygon. Raster sampling changes analysis resolution, never geometry.
"""
from __future__ import annotations

import copy
import math
from collections.abc import Mapping
import numpy as np
from scipy.ndimage import gaussian_filter, label as component_label
from shapely import contains_xy
from shapely.geometry import Point, Polygon, box
from shapely.strtree import STRtree
from ownership import separator, clip_halfplane

VERSION = 'geometry-authority-1.2.0'
TOLERANCE = 1e-8


def _identity(c, index):
    return str(c.get('instanceId', f'unassigned-{index}'))


def _copy_candidate(c):
    out = copy.copy(c)
    out['polygon'] = np.asarray(c['polygon'], np.float64).copy()
    out['seed'] = np.asarray(c['seed'], np.float64).copy()
    out['reviewReasons'] = list(c.get('reviewReasons', []))
    return out


def _quality(c):
    q = c.get('quality')
    if q is None:
        return None
    q = float(q)
    return q if np.isfinite(q) and 0 <= q <= 1 else None


def _weaker(i, j, candidates):
    # Unknown is a separate state, never implicitly a perfect or zero score.
    qi, qj = _quality(candidates[i]), _quality(candidates[j])
    if qi is None and qj is not None:
        return i
    if qj is None and qi is not None:
        return j
    if qi is not None and qj is not None and abs(qi-qj) > 1e-12:
        return i if qi < qj else j
    # Stable identity resolves an otherwise unassessed/equal-score conflict;
    # area is deliberately not a ranking criterion.
    return max((i, j), key=lambda k: (_identity(candidates[k], k), k))


def _polygon(c):
    q = np.asarray(c['polygon'], np.float64)
    if q.ndim != 2 or q.shape[1] != 2 or len(q) < 3 or not np.all(np.isfinite(q)):
        return None
    p = Polygon(q)
    return p if p.is_valid and not p.is_empty and p.area > 1e-9 else None


def _near_pairs(polygons, gap):
    keys = sorted(polygons)
    if len(keys) < 2:
        return []
    tree = STRtree([polygons[k] for k in keys])
    pairs = set()
    for i in keys:
        x0, y0, x1, y1 = polygons[i].bounds
        for local in tree.query(box(x0-gap-TOLERANCE, y0-gap-TOLERANCE,
                                    x1+gap+TOLERANCE, y1+gap+TOLERANCE)):
            j = keys[int(local)]
            if j > i:
                pairs.add((i, j))
    return sorted(pairs)


def _audit(candidates, polygons, gap):
    violations = []
    for i, poly in polygons.items():
        if not poly.is_valid or not poly.contains(Point(candidates[i]['seed'])):
            violations.append(dict(kind='invalid_or_unowned_center', indices=[i]))
    for i, j in _near_pairs(polygons, gap):
        a, b = polygons[i], polygons[j]
        distance = float(a.distance(b))
        inter = bool(a.intersects(b))
        foreign = (a.covers(Point(candidates[j]['seed'])) or
                   b.covers(Point(candidates[i]['seed'])))
        if inter or distance < gap-TOLERANCE or foreign:
            violations.append(dict(kind='pair_geometry', indices=[i, j],
                intersects=inter, touches=bool(a.touches(b)),
                intersectionArea=float(a.intersection(b).area),
                minimumDistance=distance, foreignCenterOwnership=bool(foreign)))
    minimum = None
    if len(polygons) > 1:
        # This is the actual nearest non-self geometry distance, not merely the
        # minimum among originally intersecting pairs.
        values = list(polygons.values())
        tree = STRtree(values)
        _, distances = tree.query_nearest(values, exclusive=True,
                                          all_matches=False, return_distance=True)
        if len(distances):
            minimum = float(np.min(distances))
    return dict(passed=not violations, violations=violations,
                independentInstanceCount=len(polygons),
                minimumPolygonDistance=minimum, requiredMinimumDistance=gap)


def _validated_shared_planes(shared_planes, candidates):
    """Validate frozen plane snapshots; return only currently present pairs.

    A graph may contain owners withheld before final geometry. Its unused pairs
    need not be removed by the caller, but every present endpoint must still
    match its frozen snapshot exactly. No plane is normalized or recentered.
    """
    if shared_planes is None:
        return {}
    if not isinstance(shared_planes, Mapping):
        raise ValueError('shared_planes must be a mapping keyed by sorted instanceId pairs')
    present = {}
    for i, c in enumerate(candidates):
        identity = _identity(c, i)
        if identity in present:
            raise ValueError('Frozen shared planes require unique current instanceId values')
        present[identity] = np.asarray(c['seed'], np.float64)
    validated = {}
    for key, plane in shared_planes.items():
        if (not isinstance(key, tuple) or len(key) != 2 or
                not all(isinstance(identity, str) for identity in key) or
                key[0] == key[1] or key != tuple(sorted(key)) or
                not isinstance(plane, Mapping)):
            raise ValueError('Invalid frozen shared plane pair key or record')
        a, b = plane.get('a'), plane.get('b')
        if not isinstance(a, str) or not isinstance(b, str) or a == b or tuple(sorted((a, b))) != key:
            raise ValueError('Frozen shared plane instanceId pair does not match its key')
        try:
            ca = np.asarray(plane['centerA'], np.float64)
            cb = np.asarray(plane['centerB'], np.float64)
            normal = np.asarray(plane['normal'], np.float64)
            offset = float(plane['offset'])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('Invalid frozen shared plane geometry') from exc
        if (ca.shape != (2,) or cb.shape != (2,) or normal.shape != (2,) or
                not np.all(np.isfinite(ca)) or not np.all(np.isfinite(cb)) or
                not np.all(np.isfinite(normal)) or not np.isfinite(offset)):
            raise ValueError('Frozen shared plane must have finite 2D centers, normal and offset')
        if abs(float(np.linalg.norm(normal))-1.) > TOLERANCE:
            raise ValueError('Frozen shared plane normal must already be unit length')
        if not float(ca @ normal) < offset < float(cb @ normal):
            raise ValueError('Frozen shared plane centers must lie strictly on their assigned sides')
        for identity, center in ((a, ca), (b, cb)):
            if identity in present and not np.array_equal(center, present[identity]):
                raise ValueError('Stale frozen shared plane center for '+identity)
        evidence = plane.get('evidence', {})
        if not isinstance(evidence, Mapping):
            raise ValueError('Frozen shared plane evidence must be a mapping')
        if a in present and b in present:
            validated[key] = dict(a=a, b=b, normal=normal.copy(), offset=offset,
                                  evidence=copy.deepcopy(dict(evidence)))
    return validated


def finalize_geometry(candidates, rgb, p, notify=None, shared_planes=None):
    """Return ``(accepted, audit, rejections)`` in rectified coordinates.

    ``seed`` must already be frozen. ``quality`` is a common evaluated [0,1]
    boundary score or None. Internal contours remain child annotations and
    never participate as independent filled instances. Parent linkage is owned
    by the caller. No candidate center is moved by this function. Optional
    ``shared_planes`` reuses the DP graph's absolute frozen pair planes. Their
    IDs/centers must match exactly; final gap/2 offsets never move the plane.
    """
    values = [_copy_candidate(c) for c in candidates]
    frozen_planes = _validated_shared_planes(shared_planes, values)
    requested_gap = float(p.get('separationGap', .8))
    if not np.isfinite(requested_gap) or requested_gap < 0:
        raise ValueError('separationGap must be finite and nonnegative')
    # Zero requested gap still forbids point/line contact. This numerical floor
    # is explicit and far below image resolution, not a repeated erosion step.
    gap = max(requested_gap, 1e-6)
    original = {}
    annotations = []
    rejected = set()
    rejections = []

    def reject(i, reason, peer=None, detail=None):
        if i in rejected:
            return
        rejected.add(i)
        row = dict(instanceId=_identity(values[i], i), stage='final_geometry', reason=reason)
        if peer is not None:
            row['peerInstanceId'] = _identity(values[peer], peer)
        if detail is not None:
            row['detail'] = detail
        rejections.append(row)

    for i, c in enumerate(values):
        poly = _polygon(c)
        if poly is None:
            reject(i, 'invalid_polygon')
            continue
        if c.get('kind', 'external') == 'internal':
            c['annotationOnly'] = True
            c['filledInstance'] = False
            annotations.append(i)
            continue
        c['annotationOnly'] = False
        c['filledInstance'] = True
        if not np.all(np.isfinite(c['seed'])) or c['seed'].shape != (2,) or not poly.contains(Point(c['seed'])):
            reject(i, 'frozen_center_not_strictly_owned')
            continue
        if _quality(c) is None:
            c['quality'] = None
            c['reviewReasons'].append('quality_unassessed')
            c['status'] = 'review'
        original[i] = poly

    g = gaussian_filter(np.asarray(rgb)[:, :, 1:].astype(np.float64).mean(2), .4)
    boundaries = []
    constraints = {i: [] for i in original}
    pairs = _near_pairs(original, gap)
    for number, (i, j) in enumerate(pairs):
        if i in rejected or j in rejected:
            continue
        a, b = original[i], original[j]
        distance = float(a.distance(b))
        if not a.intersects(b) and distance >= gap-TOLERANCE:
            continue
        ci, cj = values[i]['seed'], values[j]['seed']
        d = float(np.linalg.norm(cj-ci))
        if d <= gap+2e-7:
            lose = _weaker(i, j, values)
            reject(lose, 'inseparable_frozen_centers', j if lose == i else i,
                   dict(centerDistance=d, requiredMinimumDistance=gap))
            continue
        idi, idj = _identity(values[i], i), _identity(values[j], j)
        frozen = frozen_planes.get(tuple(sorted((idi, idj))))
        if frozen is None:
            n, offset, evidence = separator(ci, cj, values[i]['polygon'], values[j]['polygon'], g)
        else:
            forward = frozen['a'] == idi
            n = frozen['normal'].copy() if forward else -frozen['normal']
            offset = frozen['offset'] if forward else -frozen['offset']
            evidence = copy.deepcopy(frozen['evidence'])
        lower, upper = float(ci@n+gap/2+1e-7), float(cj@n-gap/2-1e-7)
        if not lower < upper:
            lose = _weaker(i, j, values)
            reason = 'no_center_preserving_shared_separator' if frozen is None else 'shared_separator_incompatible_with_final_gap'
            reject(lose, reason, j if lose == i else i)
            continue
        if not lower <= offset <= upper:
            if frozen is not None:
                lose = _weaker(i, j, values)
                reject(lose, 'shared_separator_incompatible_with_final_gap', j if lose == i else i,
                       dict(offset=float(offset), minimumOffset=lower, maximumOffset=upper, gap=gap))
                continue
            offset = float((ci@n+cj@n)/2)
            evidence = {**evidence, 'fallbackReason': 'photo_separator_outside_center_ownership_interval'}
        boundary = dict(a=_identity(values[i], i), b=_identity(values[j], j),
                        normal=n.tolist(), offset=float(offset), gap=gap, evidence=evidence)
        if frozen is not None:
            boundary['planeSource'] = 'frozen_shared_plane'
            boundary['centerA'] = ci.tolist()
            boundary['centerB'] = cj.tolist()
        boundaries.append(boundary)
        constraints[i].append((j, n, offset-gap/2))
        constraints[j].append((i, -n, -offset-gap/2))
        if notify is not None and number % 200 == 0:
            notify('geometry', 90, number+1, len(pairs))

    # Reapply fixed constraints from originals when a rejected neighbor is
    # removed. Never clip an already clipped polygon again by another gap.
    def rebuild():
        output = {}
        failures = []
        for i in original:
            if i in rejected:
                continue
            q = values[i]['polygon'].copy()
            active = [x for x in constraints[i] if x[0] not in rejected]
            for _, normal, offset in active:
                if len(q) < 3:
                    break
                q = clip_halfplane(q, normal, offset)
            c = {**values[i], 'polygon': q}
            poly = _polygon(c)
            if poly is None or not poly.contains(Point(values[i]['seed'])):
                failures.append(i)
                continue
            output[i] = poly
        return output, failures

    polygons, failures = rebuild()
    while failures:
        for i in failures:
            reject(i, 'shared_constraints_invalid_or_unowned_polygon')
        polygons, failures = rebuild()

    result_audit = _audit(values, polygons, gap)
    # A failed global relation cannot be hidden by label overwrite. Resolve by
    # an explicit rejected candidate, selected with the common score semantics.
    while result_audit['violations']:
        for failure in result_audit['violations']:
            indices = failure['indices']
            lose = indices[0] if len(indices) == 1 else _weaker(*indices, values)
            peer = None if len(indices) == 1 else (indices[1] if lose == indices[0] else indices[0])
            reject(lose, 'unresolved_global_geometry', peer, failure)
        polygons, failures = rebuild()
        for i in failures:
            reject(i, 'shared_constraints_invalid_or_unowned_polygon')
        if failures:
            polygons, _ = rebuild()
        result_audit = _audit(values, polygons, gap)

    accepted = []
    for i, c in enumerate(values):
        if i in annotations and i not in rejected:
            if c.get('parentInstanceId') in {r['instanceId'] for r in rejections}:
                reject(i, 'internal_annotation_parent_rejected')
            else:
                accepted.append(c)
            continue
        if i not in polygons:
            continue
        poly = polygons[i]
        q = np.asarray(poly.exterior.coords[:-1], np.float64)
        c['polygon'] = q
        c['clippedAreaFraction'] = float(max(0., 1-poly.area/original[i].area))
        if c['clippedAreaFraction'] > 1e-10:
            c['reviewReasons'].append('shared_photo_separator_limited_arc')
            c['status'] = 'review'
        c['reviewReasons'] = sorted(set(c['reviewReasons']))
        c['finalGeometryChecks'] = dict(valid=True, strictlyOwnsFrozenCenter=True,
                                       independent=True, requiredMinimumDistance=gap)
        accepted.append(c)
    result_audit.update(version=VERSION, requestedMinimumDistance=requested_gap,
                        distanceUnits='rectified_px', sharedBoundaries=boundaries,
                        rejectedCount=len(rejections),
                        childAnnotationCount=sum(c.get('annotationOnly', False) for c in accepted),
                        centersMoved=False)
    if shared_planes is not None:
        result_audit['suppliedSharedPlaneCount'] = len(shared_planes)
        result_audit['currentSharedPlaneCount'] = len(frozen_planes)
        result_audit['reusedSharedPlaneCount'] = sum(b.get('planeSource') == 'frozen_shared_plane' for b in boundaries)
    return accepted, result_audit, rejections


def rasterize_instances(accepted, width, height, analysis_scale=1):
    """Return ``(mask_u8, labels_u32, label_to_instance, audit)``.

    Sample integer-grid analysis pixel centers at
    ``rectified=(analysis_index+.5)/analysis_scale-.5``. Labels are valid final
    output only when audit.passed is true. Existing assigned pixels are never
    overwritten if invalid input polygons conflict; the conflict is explicit.
    No erosion, dilation, interpolation or vector geometry modification occurs.
    A valid connected polygon can sample as several islands with the same ID.
    That is an explicit topology warning, not additional physical instances.
    Zero-pixel instances, cross-label contacts and overwrites remain failures.
    """
    if isinstance(analysis_scale, bool) or int(analysis_scale) != analysis_scale or analysis_scale < 1:
        raise ValueError('analysis_scale must be a positive integer')
    scale = int(analysis_scale)
    width, height = int(width), int(height)
    if min(width, height) < 1 or width*height*scale*scale > 64_000_000:
        raise ValueError('Analysis labels require positive dimensions and at most 64 million pixels')
    rw, rh = width*scale, height*scale
    mask = np.zeros((rh, rw), np.uint8)
    labels = np.zeros((rh, rw), np.uint32)
    independent = [c for c in accepted if c.get('kind', 'external') != 'internal' and not c.get('annotationOnly', False)]
    independent.sort(key=lambda c: str(c['instanceId']))
    ids = [str(c['instanceId']) for c in independent]
    if len(ids) != len(set(ids)):
        raise ValueError('Independent instances must have unique instanceId values')
    mapping = {}
    conflicts = []
    objects = []
    for integer_label, c in enumerate(independent, 1):
        identity = str(c['instanceId'])
        mapping[integer_label] = identity
        poly = _polygon(c)
        if poly is None:
            objects.append(dict(instanceId=identity, label=integer_label, valid=False,
                                pixelArea=0, componentCount=0, componentAreas=[], reason='invalid_polygon'))
            continue
        minx, miny, maxx, maxy = poly.bounds
        x0 = max(0, math.ceil(scale*(minx+.5)-.5))
        x1 = min(rw-1, math.floor(scale*(maxx+.5)-.5))
        y0 = max(0, math.ceil(scale*(miny+.5)-.5))
        y1 = min(rh-1, math.floor(scale*(maxy+.5)-.5))
        if x1 < x0 or y1 < y0:
            objects.append(dict(instanceId=identity, label=integer_label, valid=True,
                                pixelArea=0, componentCount=0, componentAreas=[], reason='no_analysis_pixel_centers'))
            continue
        yy, xx = np.mgrid[y0:y1+1, x0:x1+1]
        inside = contains_xy(poly, (xx+.5)/scale-.5, (yy+.5)/scale-.5)
        region = labels[y0:y1+1, x0:x1+1]
        occupied = inside & (region != 0)
        if np.any(occupied):
            old, counts = np.unique(region[occupied], return_counts=True)
            for other, count in zip(old, counts):
                conflicts.append(dict(a=mapping[int(other)], b=identity, pixelCount=int(count)))
        mask[y0:y1+1, x0:x1+1][inside] = 255
        region[inside & (region == 0)] = integer_label
        own = region == integer_label
        components, count = component_label(own, structure=np.ones((3, 3), np.uint8))
        component_areas = sorted(np.bincount(components.ravel(), minlength=count+1)[1:].astype(int).tolist(), reverse=True)
        object_row = dict(instanceId=identity, label=integer_label, valid=True,
                          pixelArea=int(np.count_nonzero(own)), componentCount=int(count),
                          componentAreas=component_areas)
        if object_row['pixelArea'] == 0:
            object_row['reason'] = 'no_analysis_pixel_centers'
        objects.append(object_row)
    contacts = {}
    for a, b in [(labels[:, :-1], labels[:, 1:]), (labels[:-1], labels[1:]),
                 (labels[:-1, :-1], labels[1:, 1:]), (labels[:-1, 1:], labels[1:, :-1])]:
        different = (a != 0) & (b != 0) & (a != b)
        if not np.any(different):
            continue
        lo = np.minimum(a[different], b[different]).astype(np.uint64)
        hi = np.maximum(a[different], b[different]).astype(np.uint64)
        encoded, counts = np.unique((lo << np.uint64(32)) | hi, return_counts=True)
        for key, count in zip(encoded, counts):
            ia, ib = int(key >> np.uint64(32)), int(key & np.uint64(0xffffffff))
            contacts[(ia, ib)] = contacts.get((ia, ib), 0)+int(count)
    contact_rows = [dict(a=mapping[a], b=mapping[b], neighborPairCount=count)
                    for (a, b), count in sorted(contacts.items())]
    topology_warnings = [dict(instanceId=o['instanceId'], label=o['label'],
                             componentCount=o['componentCount'], componentAreas=o['componentAreas'],
                             analysisScale=scale, reason='raster_sampling_fragmented')
                         for o in objects if o['valid'] and o['pixelArea'] > 0 and o['componentCount'] > 1]
    sampling_passed = not conflicts and not contacts and all(o['valid'] and o['pixelArea'] > 0 for o in objects)
    audit = dict(version=VERSION, analysisScale=scale, width=rw, height=rh,
                 modelWidth=width, modelHeight=height,
                 rectifiedPixelCenterTransform='q=(analysis_index+0.5)/analysisScale-0.5',
                 pixelMembership='strict polygon interior at analysis pixel center',
                 maskForeground=255, backgroundLabel=0, labelDtype='uint32',
                 overwriteConflicts=conflicts, crossLabel8NeighborContacts=contact_rows,
                 topologyWarnings=topology_warnings,
                 connectedSamplingPassed=bool(sampling_passed and not topology_warnings),
                 objects=objects, vectorGeometryChanged=False,
                 passed=bool(sampling_passed))
    audit['labelsAuthoritative'] = audit['passed']
    return mask, labels, mapping, audit
