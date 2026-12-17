"""Fixed-center A/B/C experiments and one final geometry/data authority.

A is the unchanged frozen Joint tracer, B is a diagnostic threshold-component
view of real learned probabilities, C changes image unary only. None is a new
manufacturing identity classifier. A polygon becomes a measurement only through
an explicit current-image BoundaryConfirmation policy *after* geometry clips.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import copy
import math
from typing import Callable

import cv2
import numpy as np
from scipy.ndimage import map_coordinates
from scipy.ndimage import maximum_filter, label as component_label, find_objects
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching
from shapely.geometry import Point, Polygon

from .classic_bridge import (ClassicBackend, CostWeights, ProbabilityMaps,
                             learned_joint_class, pixel_sha256)


@dataclass(frozen=True)
class FixedSite:
    instance_id: str
    center: tuple[float, float]
    pitch: float
    class_radius: float
    visual_class: str = "unresolved"
    appearance_mode: str = "unresolved"
    physical_role: str = "unknown"
    sample_scale: float = 1.0
    observed_source_points: tuple = ()
    boundary_model: str = "joint_radial"

    def __post_init__(self):
        if not self.instance_id or len(self.center) != 2 or not np.isfinite(self.center).all():
            raise ValueError("Stable ID and finite frozen center required")
        if min(self.pitch, self.class_radius, self.sample_scale) <= 0 or not np.isfinite([self.pitch, self.class_radius, self.sample_scale]).all():
            raise ValueError("Positive measured pitch/radius/working scale required")
        if self.boundary_model not in ("joint_radial", "observed_source_trace"):
            raise ValueError("Explicit radial or observed-source boundary model required")
        if self.boundary_model == "observed_source_trace" and len(self.observed_source_points) < 3:
            raise ValueError("A concave/source-trace branch requires an actual measured trace")


@dataclass(frozen=True)
class BoundaryConfirmation:
    complete: bool
    policy_id: str
    reasons: tuple[str, ...] = ()
    quality: float | None = None
    existence: str = "candidate"
    # An explicit source-image decision, never inferred from a heatmap score.
    current_source_evaluated: bool = False


def _project(points, homography):
    q = np.column_stack((np.asarray(points, float), np.ones(len(points)))) @ np.asarray(homography, float).T
    if not np.isfinite(q).all() or np.any(np.abs(q[:, 2]) < 1e-12):
        raise ValueError("Invalid image-to-source homography")
    return q[:, :2]/q[:, 2, None]


def _review(site, reasons, *, source_inverse, existence="candidate"):
    # Only observed source vertices may be displayed as an observed footprint.
    # The unconfirmed radial/neural proposal is deliberately kept diagnostic.
    source = np.asarray(site.observed_source_points, float).reshape(-1, 2)
    points = _project(source, source_inverse).tolist() if len(source) else []
    center = _project([site.center], source_inverse)[0].tolist()
    if len(points):
        xy = np.asarray(points); lo, hi = xy.min(0), xy.max(0)
        bounds = [*lo.tolist(), *(hi-lo).tolist()]
    else:
        bounds = [center[0], center[1], 0., 0.]
    return dict(instanceId=site.instance_id, associatedInstanceId=site.instance_id,
        kind="outer_unresolved", status="review", annotationOnly=True, filledInstance=False,
        visualClass=site.visual_class, appearanceMode=site.appearance_mode, physicalRole=site.physical_role,
        sourceReviewCenter=center, sourceFittedCenter=center, sourceReviewBounds=bounds,
        sourceReviewPoints=points, sourcePartialOuterArcs=[], outerBoundaryComplete=False,
        measurementRole="unconfirmed_boundary_not_final_outer", finalOuterPolygon=None,
        finalArea=None, area=None, perimeter=None, rectifiedArea=None, rasterArea=None, rasterLabel=None,
        observedSourceArea=float(Polygon(points).area) if len(points) >= 3 and Polygon(points).is_valid else None,
        confidence=None, confidenceRole="uncalibrated_candidate_not_physical_probability",
        existenceStatus=existence,
        reviewReasons=list(reasons))


def finalize_fixed_candidates(backend: ClassicBackend, rgb, sites, proposals, *,
                              confirmation: Callable | None = None, source_inverse=None,
                              shared_planes=None, minimum_gap=.8, analysis_scale=2):
    """Final polygons -> confirmation -> canonical records -> identical mask/IDs.

    The callback receives FINAL (possibly clipped) geometry, original RGB and
    FixedSite. With no callback, all proposals are honest unconfirmed reviews.
    Review IDs never enter accepted mask/labels or final area. All fixed sites
    remain the same reference cohort; this adapter does not recover new centers.
    """
    inverse = np.eye(3) if source_inverse is None else np.asarray(source_inverse, float)
    original_sha = pixel_sha256(rgb)
    readonly_source = np.asarray(rgb).view()
    readonly_source.setflags(write=False)
    if inverse.shape != (3, 3) or not np.isfinite(inverse).all():
        raise ValueError("Finite 3x3 source inverse required")
    lookup = {s.instance_id: s for s in sites}
    if len(lookup) != len(sites):
        raise ValueError("Unique fixed instance IDs required")
    candidates = []
    reviews = []
    diagnostics = []
    proposed_ids = [p["instanceId"] for p in proposals]
    if len(set(proposed_ids)) != len(proposed_ids):
        raise ValueError("One diagnostic proposal per fixed site required")
    for sid in sorted(set(lookup)-set(proposed_ids)):
        reviews.append(_review(lookup[sid], ("no_candidate_for_frozen_site",), source_inverse=inverse))
    for proposal in proposals:
        sid = proposal["instanceId"]
        if sid not in lookup:
            raise ValueError("A/B/C proposal introduced an unfrozen site")
        polygon = proposal.get("polygon")
        if polygon is None:
            reviews.append(_review(lookup[sid], proposal.get("reviewReasons", ["no_closed_candidate"]), source_inverse=inverse))
            continue
        candidates.append(dict(instanceId=sid, seed=np.array(lookup[sid].center),
                               polygon=np.array(polygon, float), quality=None, kind="external",
                               reviewReasons=list(proposal.get("reviewReasons", [])), status="review"))
    values, geometry, rejected = backend.finalize_geometry(candidates, rgb, {"separationGap": minimum_gap}, shared_planes=shared_planes)
    accepted = []
    for candidate in values:
        sid = candidate["instanceId"]; site = lookup[sid]
        decision = (confirmation(copy.deepcopy(candidate), readonly_source, site) if confirmation is not None else
                    BoundaryConfirmation(False, "no_boundary_confirmation_policy", ("network_score_does_not_confirm_closed_outer",)))
        if not isinstance(decision, BoundaryConfirmation):
            raise TypeError("Confirmation callback must return BoundaryConfirmation")
        if decision.existence not in ("candidate", "confirmed_visible_source", "unobservable", "confirmed_absent"):
            raise ValueError("Explicit compatible existence state required")
        if decision.complete and (not decision.current_source_evaluated or not decision.policy_id or
                                  decision.existence != "confirmed_visible_source"):
            raise ValueError("Complete boundary requires an explicit current-source policy decision")
        if decision.quality is not None and (not np.isfinite(decision.quality) or not 0 <= decision.quality <= 1):
            raise ValueError("Boundary quality must be None or finite [0,1]")
        diagnostics.append(dict(instanceId=sid, confirmation=asdict(decision), geometry=candidate["finalGeometryChecks"]))
        if decision.complete:
            candidate["quality"] = decision.quality
            candidate["existenceStatus"] = decision.existence
            accepted.append(candidate)
        else:
            reviews.append(_review(site, decision.reasons or ("outer_boundary_unconfirmed",), source_inverse=inverse, existence=decision.existence))
    for rejection in rejected:
        sid = rejection["instanceId"]
        reviews.append(_review(lookup[sid], (rejection["reason"],), source_inverse=inverse))
    mask, labels, mapping, raster = backend.rasterize_instances(accepted, rgb.shape[1], rgb.shape[0], analysis_scale)
    if not geometry["passed"] or not raster["passed"]:
        raise RuntimeError("Final geometry/raster authority failed; no publishable labels")
    label_by_id = {value: int(key) for key, value in mapping.items()}
    contours = []
    for c in accepted:
        site = lookup[c["instanceId"]]
        rect = np.asarray(c["polygon"]); q = _project(rect, inverse); poly = Polygon(q)
        contours.append(dict(instanceId=site.instance_id, contourPoints=q.tolist(),
            rectifiedContourPoints=rect.tolist(), center=_project([site.center], inverse)[0].tolist(),
            rectifiedCenter=list(site.center), visualClass=site.visual_class,
            appearanceMode=site.appearance_mode, physicalRole=site.physical_role,
            area=float(poly.area), finalArea=float(poly.area), perimeter=float(poly.length),
            rectifiedArea=float(Polygon(rect).area), rasterLabel=label_by_id[site.instance_id],
            outerBoundaryComplete=True, finalOuterPolygon=q.tolist(), quality=c["quality"],
            existenceStatus=c["existenceStatus"],
            reviewReasons=c["reviewReasons"], status="review" if c["reviewReasons"] else "valid"))
    if set(mapping.values()) & {r["instanceId"] for r in reviews}:
        raise RuntimeError("Review identity leaked into final instance labels")
    if pixel_sha256(rgb) != original_sha:
        raise RuntimeError("Current-source confirmation mutated the original RGB")
    backend.assert_unchanged()
    return dict(contours=contours, outerBoundaryReviews=reviews, accepted_contour_mask=mask,
                instance_labels=labels, label_to_instance=mapping, geometryAudit=geometry,
                rasterAudit=raster, boundaryDecisions=diagnostics,
                coordinateSystem="source_pixels", sourceInverseHomography=inverse.tolist())


def neural_only_candidates(rgb, sites, maps, *, foreground_threshold=.5):
    """B: minimal native-pixel components, no ideal circles or forced splitting.

    These CLOSED iso-contours are diagnostic proposals, not automatically
    confirmed physical exteriors. Concave/U-shaped source geometry is retained.
    A foreground component containing multiple fixed centers is abstained.
    """
    if not 0 < foreground_threshold < 1:
        raise ValueError("Foreground threshold must lie in (0,1)")
    binary = np.uint8(maps.prob_foreground >= foreground_threshold)
    _, components = cv2.connectedComponents(binary, connectivity=8)
    owners = {}
    site_labels = {}
    h, w = binary.shape
    for site in sites:
        x, y = np.rint(site.center).astype(int)
        value = int(components[y, x]) if 0 <= x < w and 0 <= y < h else 0
        site_labels[site.instance_id] = value
        if value:
            owners.setdefault(value, []).append(site.instance_id)
    results = []
    for site in sites:
        value = site_labels[site.instance_id]
        reason = "no_foreground_at_frozen_center" if not value else "multiple_frozen_centers_in_one_neural_component" if len(owners[value]) != 1 else None
        polygon = None
        if reason is None:
            contours, _ = cv2.findContours(np.uint8(components == value), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            if len(contours) == 1:
                q = contours[0].reshape(-1, 2).astype(float)
                p = Polygon(q) if len(q) >= 3 else None
                if p is not None and p.is_valid and p.contains(Point(site.center)):
                    polygon = q
            if polygon is None:
                reason = "component_trace_invalid_or_center_unowned"
        results.append(dict(instanceId=site.instance_id, polygon=polygon,
                            reviewReasons=[reason] if reason else ["neural_component_requires_boundary_confirmation"],
                            measurementEligible=False, modelScoreIsNotConfirmation=True))
    return results


def learned_center_windows(prob_center, *, probability_threshold=.5,
                           peak_distance=3, maximum_candidates=20000):
    """New original-pixel search windows, NOT owning instances or measured IDs.

    No Classic binary is consulted, so previously absent objects have an entry
    opportunity. A window must subsequently acquire original-source boundary,
    scale/class, one-to-one association and geometry evidence. These uncalibrated
    peak scores never become a physical-presence probability or final area.
    """
    p = np.asarray(prob_center)
    if p.dtype != np.float32 or p.ndim != 2 or not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError("Finite float32 original-grid center probabilities required")
    if not 0 < probability_threshold < 1 or int(peak_distance) != peak_distance or peak_distance < 1:
        raise ValueError("Explicit center threshold and positive integer peak distance required")
    peaks = (p >= probability_threshold) & (p == maximum_filter(p, size=2*int(peak_distance)+1, mode="constant", cval=-1))
    components, count = component_label(peaks, structure=np.ones((3, 3), np.uint8))
    rows = []
    for number, bounds in enumerate(find_objects(components), 1):
        if bounds is None: continue
        yy, xx = np.nonzero(components[bounds] == number)
        xx = xx+bounds[1].start; yy = yy+bounds[0].start
        scores = p[yy, xx]; strongest = scores == scores.max()
        xx, yy, scores = xx[strongest], yy[strongest], scores[strongest]
        # Pick an actual plateau pixel; do not synthesize a subpixel centroid.
        k = int(np.argmin((xx-xx.mean())**2+(yy-yy.mean())**2))
        rows.append(dict(sourceX=float(xx[k]), sourceY=float(yy[k]), score=float(scores[k]),
             confidenceRole="uncalibrated_neural_peak", kind="neural_center_window",
             physicalRole="unknown", visualClass="unresolved", appearanceMode="unresolved",
             requiresCurrentOriginalSourceFit=True, owningInstance=False, finalArea=None, rasterLabel=None))
    rows.sort(key=lambda r: (-r["score"], r["sourceY"], r["sourceX"]))
    if int(maximum_candidates) != maximum_candidates or maximum_candidates < 1:
        raise ValueError("Positive maximum_candidates required")
    retained = rows[:int(maximum_candidates)]
    for rank, row in enumerate(retained, 1): row["proposalId"] = f"neural-window-{rank}"
    return retained, dict(rawPeakComponents=count, returnedWindows=len(retained), truncated=count > len(retained),
        probabilityThreshold=probability_threshold, peakDistancePixels=int(peak_distance),
        pixelsResized=False, positionsAreNotMeasurements=True, noFilledGeometryCreated=True)


def associate_center_windows(windows, existing_sites, *, maximum_distance=15.):
    """Sparse exact one-to-one diagnostic association, with explicit dummies.

    Existing sites include both final objects and source-only reviews. This is
    association with the existing canonical cohort, not TP/FP/FN evaluation.
    Unmatched peaks remain possible search windows, never fabricated objects.
    """
    if not np.isfinite(maximum_distance) or maximum_distance <= 0:
        raise ValueError("Positive source-pixel association distance required")
    rows = copy.deepcopy(windows)
    for row in rows: row.update(association="unmatched_neural_search_window", associatedInstanceId=None)
    if not existing_sites or not rows:
        return rows, dict(matchedSites=0, unmatchedExistingSites=len(existing_sites), unmatchedNeuralWindows=len(rows),
                         independentAccuracyMetric=False, maximumDistance=maximum_distance)
    points = np.array([[r["sourceX"], r["sourceY"]] for r in rows])
    sites = np.array([r["center"] for r in existing_sites], float)
    if not np.isfinite(points).all() or not np.isfinite(sites).all():
        raise ValueError("Finite original-source association coordinates required")
    if len({r["instanceId"] for r in existing_sites}) != len(existing_sites):
        raise ValueError("Canonical final/review site IDs must be unique")
    tree = cKDTree(points)
    ri, ci, costs = [], [], []
    for i, point in enumerate(sites):
        for j in sorted(tree.query_ball_point(point, maximum_distance)):
            distance = float(np.linalg.norm(points[j]-point))
            ri.append(i); ci.append(j); costs.append(distance/maximum_distance+1e-9)
        ri.append(i); ci.append(len(rows)+i); costs.append(1.000001)
    graph = coo_matrix((costs, (ri, ci)), shape=(len(sites), len(rows)+len(sites))).tocsr()
    left, right = min_weight_full_bipartite_matching(graph)
    matches = 0
    for i, j in zip(left, right):
        if j >= len(rows): continue
        rows[int(j)].update(association="one_to_one_existing_canonical_site", associatedInstanceId=existing_sites[int(i)]["instanceId"],
                            associationDistancePx=float(np.linalg.norm(points[int(j)]-sites[int(i)])),
                            existingState=existing_sites[int(i)].get("state", "unknown"))
        matches += 1
    return rows, dict(matchedSites=matches, unmatchedExistingSites=len(sites)-matches,
                     unmatchedNeuralWindows=len(rows)-matches, maximumDistance=maximum_distance,
                     exactOneToOne=True, independentAccuracyMetric=False,
                     unmatchedDoesNotMeanTrueMissingOrFalsePositive=True)


def fixed_center_abc(rgb, sites, backend: ClassicBackend, probability_bundle=None, *,
                     weights=CostWeights(), minimum_gap=.8, analysis_scale=2,
                     source_inverse=None, confirmation=None, strict_model=False, trace=False):
    """Execute real A/B/C with one frozen graph and identical Joint geometry.

    Input RGB must be the ORIGINAL rectified RGB, never an overlay. No file-name
    heuristic can prove that provenance; callers must supply the immutable frame.
    No model -> explicit A-only Classic fallback. Invalid model -> fallback with
    reason unless strict_model=True. Checkpoints trained on pseudo-labels retain
    their diagnostic policy in every result; no independent accuracy claim.
    """
    before = pixel_sha256(rgb)
    sites = list(sites)
    if not sites or len({s.instance_id for s in sites}) != len(sites):
        raise ValueError("Nonempty unique fixed reference sites required")
    centers = np.array([s.center for s in sites], float)
    if np.any(centers < 0) or np.any(centers[:, 0] >= rgb.shape[1]) or np.any(centers[:, 1] >= rgb.shape[0]):
        raise ValueError("Frozen centers must be inside original rectified image")
    pitches = np.array([s.pitch for s in sites])
    scales = np.array([s.sample_scale for s in sites])
    group_keys = sorted(set((s.visual_class, s.sample_scale) for s in sites))
    common_scale = float(np.median(scales))
    graph = backend.Joint(rgb, (0, 0, rgb.shape[1], rgb.shape[0]), centers, pitches,
                          site_ids=np.arange(len(sites)), sample_scale=common_scale)
    shared_planes = {}
    for i, row in enumerate(graph.neighbors):
        for j, normal, dist in row:
            if i >= j: continue
            a, b = sites[i].instance_id, sites[j].instance_id
            shared_planes[tuple(sorted((a, b)))] = dict(a=a, b=b, centerA=centers[i].tolist(), centerB=centers[j].tolist(),
                normal=np.asarray(normal).tolist(), offset=float(centers[i] @ normal+dist), evidence={"method": "same_frozen_classic_joint_photo_graph"})
    maps = None; fallback_reason = None
    if probability_bundle is None:
        fallback_reason = "model_missing_classic_fallback"
    else:
        try:
            maps = ProbabilityMaps.validated(probability_bundle, rgb)
            backend.validate_model_compatibility(maps)
        except (ValueError, KeyError, TypeError) as exc:
            if strict_model: raise
            maps = None
            fallback_reason = "model_incompatible_classic_fallback: " + str(exc)
    predictions = {"A": []}
    traces = {"A": {}, "C": {}}
    if maps is not None:
        predictions.update(B=neural_only_candidates(rgb, sites, maps), C=[])
    for klass, scale in group_keys:
        base = backend.Joint(rgb, (0, 0, rgb.shape[1], rgb.shape[0]), centers, pitches,
             site_ids=np.arange(len(sites)), sample_scale=scale,
             shared_neighbors=graph.neighbors, shared_pairs=graph.pairs,
             shared_center_snapshot=centers, shared_pitch_snapshot=pitches)
        learned = learned_joint_class(backend.Joint).from_classic(base, maps, weights) if maps is not None else None
        for i, site in enumerate(sites):
            if (site.visual_class, site.sample_scale) != (klass, scale): continue
            for arm, tracer in (("A", base), ("C", learned)):
                if tracer is None: continue
                if site.boundary_model == "observed_source_trace":
                    predictions[arm].append(dict(instanceId=site.instance_id,
                        polygon=np.asarray(site.observed_source_points, float).copy(),
                        reviewReasons=["observed_concave_source_not_radially_replaced"],
                        diagnostic=dict(boundaryModel="observed_source_trace", neuralCostApplied=False)))
                    continue
                fitted = tracer.fit(i, trace=trace)
                predictions[arm].append(dict(instanceId=site.instance_id, polygon=fitted["polygon"],
                    reviewReasons=fitted["reviewReasons"], diagnostic=fitted))
                if trace:
                    traces[arm][site.instance_id] = dict(joint=copy.deepcopy(tracer.last_trace),
                         learned=copy.deepcopy(tracer.bridge_trace) if arm == "C" else [])
    results = {}
    for arm, proposals in predictions.items():
        proposals.sort(key=lambda p: p["instanceId"])
        results[arm] = finalize_fixed_candidates(backend, rgb, sites, proposals,
             confirmation=confirmation, source_inverse=source_inverse, shared_planes=shared_planes,
             minimum_gap=minimum_gap, analysis_scale=analysis_scale)
        results[arm]["diagnosticCandidates"] = proposals
    if pixel_sha256(rgb) != before:
        raise RuntimeError("Original RGB was mutated")
    backend.assert_unchanged()
    return dict(mode="fixed_center_ABC" if maps is not None else "classic_fallback",
        fallbackReason=fallback_reason, arms=results, traces=traces,
        model_info=maps.model_info if maps is not None else None,
        costWeights=asdict(weights), classicSourceManifest=backend.manifest,
        rectifiedPixelSHA256=before, fixedSites=[asdict(s) for s in sites],
        fixedCentersMoved=False, sameGraphForAandC=True,
        scope="fixed-center boundary experiment, not full detection or independent physical accuracy")


def save_fixed_run(result, directory):
    """Save real computed artifacts with diagnostic/final names kept distinct."""
    import json
    from pathlib import Path
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    def serial(value):
        if isinstance(value, np.ndarray): return value.tolist()
        if isinstance(value, np.generic): return value.item()
        if isinstance(value, dict): return {str(k): serial(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)): return [serial(v) for v in value]
        return value
    report = {key: value for key, value in result.items() if key != "arms"}
    report["arms"] = {}
    for arm, data in result["arms"].items():
        (path / f"{arm}_accepted_contour_mask.png").write_bytes(cv2.imencode(".png", data["accepted_contour_mask"])[1].tobytes())
        np.save(path / f"{arm}_instance_labels.npy", data["instance_labels"], allow_pickle=False)
        report["arms"][arm] = {key: value for key, value in data.items() if key not in ("accepted_contour_mask", "instance_labels")}
    (path / "fixed_abc.json").write_text(json.dumps(serial(report), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return path / "fixed_abc.json"


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rgb", required=True, help="Original rectified RGB image, never an overlay")
    parser.add_argument("--sites", required=True, help="JSON list of FixedSite fields; fixed observations, not gold boundaries")
    parser.add_argument("--classic-source", required=True, help="Frozen directory containing all 12 Classic modules")
    parser.add_argument("--probabilities", help="Real predict NPZ containing three probability heads and model_info_json")
    parser.add_argument("--out", required=True)
    parser.add_argument("--neural-weight", type=float, default=1.)
    parser.add_argument("--classic-image-weight", type=float, default=1.)
    args = parser.parse_args(argv)
    image = cv2.imdecode(np.frombuffer(Path(args.rgb).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if image is None: parser.error("Cannot decode source RGB")
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    sites = [FixedSite(**row) for row in json.loads(Path(args.sites).read_text(encoding="utf-8"))]
    bundle = None
    if args.probabilities:
        if Path(args.probabilities).is_file():
            with np.load(args.probabilities, allow_pickle=False) as values:
                bundle = {key: values[key].copy() for key in ("prob_center", "prob_foreground", "prob_boundary")}
                bundle["model_info"] = json.loads(str(values["model_info_json"].item()))
        else:
            print("Model probability artifact missing: using explicit Classic fallback.")
    result = fixed_center_abc(rgb, sites, ClassicBackend.load(args.classic_source), bundle,
          weights=CostWeights(classic_image=args.classic_image_weight, neural=args.neural_weight), trace=True)
    print(save_fixed_run(result, args.out))
    print("No automatic boundary confirmation: final measurements require a separately validated current-image policy.")


if __name__ == "__main__":
    main()
