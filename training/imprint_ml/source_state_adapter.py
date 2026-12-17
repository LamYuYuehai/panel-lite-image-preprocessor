"""Nonowning source-state authority for the experimental ML pipeline.

Only an in-invocation pre-fit ledger can retain a lost stable source ID. This
does not restore any old accepted polygon, make a CNN contour, change a frozen
center, or add pixels/areas/instance labels. Visible source and physical print
identity are separate. Weak/no-raw hypotheses remain explicitly unconfirmed.
"""
from __future__ import annotations
from dataclasses import dataclass
import copy
import hashlib
import json
import math

import numpy as np

VERSION = "hybrid-source-state-authority-1.2.0"


def _sha(rgb):
    a = np.asarray(rgb)
    if a.dtype != np.uint8 or a.ndim != 3 or a.shape[2] != 3: raise ValueError("Original rectified uint8 RGB required")
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def _serial(value):
    if isinstance(value, np.ndarray): return value.tolist()
    if isinstance(value, np.generic): return value.item()
    raise TypeError(type(value).__name__)


def _project(points, matrix):
    p = np.column_stack((np.asarray(points, float), np.ones(len(points)))) @ np.asarray(matrix, float).T
    if not np.isfinite(p).all() or np.any(abs(p[:, 2]) < 1e-12): raise ValueError("Invalid current inverse homography")
    return p[:, :2]/p[:, 2, None]


@dataclass(frozen=True)
class CurrentSourceLedger:
    rectified_pixel_sha256: str
    rectified_shape: tuple
    frame_key: str
    sites: tuple
    signature: str

    @classmethod
    def capture(cls, rgb, observations, frame_key):
        """Call BEFORE fitting with current fresh source observations, not A results."""
        if not isinstance(frame_key, str) or not frame_key: raise ValueError("Current frame key required")
        digest = _sha(rgb); h, w = rgb.shape[:2]; rows = []; seen = set()
        names = ("instanceId", "seed", "kind", "modelArea", "classRadius", "observedRadius", "localPitch",
                 "visualClass", "classIndex", "seedSource", "photoCenterEvidence", "photoCenterRefinement",
                 "photoBodyEvidence", "observedBoundaryPolygon", "originalObservedBoundaryPolygon", "sourceIndex")
        for source in observations:
            if source.get("kind") == "internal": continue
            identity = source.get("instanceId"); point = np.asarray(source.get("seed"), float)
            if not isinstance(identity, str) or identity in seen: raise ValueError("Current source IDs must be unique")
            if point.shape != (2,) or not np.isfinite(point).all() or not (0 <= point[0] < w and 0 <= point[1] < h):
                raise ValueError("Current frozen source center must be finite and inside the frame")
            seen.add(identity); row = {name: copy.deepcopy(source[name]) for name in names if name in source}
            for name in ("originalObservedBoundaryPolygon", "observedBoundaryPolygon", "polygon"):
                if source.get(name) is not None:
                    row["measuredSourceTrace"] = copy.deepcopy(source[name]); row["measuredSourceTraceOrigin"] = name; break
            rows.append(row)
        encoded = json.dumps(rows, default=_serial, sort_keys=True, separators=(",", ":"), allow_nan=False)
        signature = hashlib.sha256((digest+frame_key+encoded).encode()).hexdigest()
        return cls(digest, tuple(rgb.shape[:2]), frame_key, tuple(rows), signature)

    def validate(self, model, rgb):
        encoded = json.dumps(self.sites, default=_serial, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if hashlib.sha256((self.rectified_pixel_sha256+self.frame_key+encoded).encode()).hexdigest() != self.signature:
            raise ValueError("Frozen source ledger was mutated")
        if (_sha(rgb) != self.rectified_pixel_sha256 or tuple(rgb.shape[:2]) != self.rectified_shape or
                model.get("rectifiedPixelSHA256") != self.rectified_pixel_sha256 or model.get("frameKey") != self.frame_key):
            raise ValueError("Stale or wrong-frame source ledger")


def make_native_presence_policy(backend, rgb, parameters, ledger):
    """Fresh original-RGB first-fall proof, not old flags or physical identity.

    Reuse the exact baseline's narrow source-presence test. Cache fields once per
    polarity. No closed source trace means no source-footprint confirmation.
    """
    from .classic_bridge import _temporary_classic_imports
    with _temporary_classic_imports(backend.source_directory):
        import fitting_flow
        measure = fitting_flow._current_native_source_presence
        source_core = fitting_flow.original_source_core_consensus
        outer_role = fitting_flow._existing_source_outer_role
        photo_gray = fitting_flow.photo_gray
    fields = {}; measured = {}; final_roles = {}; canonical = {r["instanceId"]: r for r in ledger.sites}
    centers = np.asarray([r["seed"] for r in ledger.sites], float)
    def context(site):
        polarity = site.get("photoBodyEvidence", {}).get("sourcePolarity", parameters.get("polarity", "bright"))
        if polarity not in ("bright", "dark"): return None
        if polarity not in fields:
            from scipy.ndimage import gaussian_filter
            photo = rgb if polarity == "bright" else 255-rgb
            gray = photo_gray(photo); residual = gray-gaussian_filter(gray, parameters["backgroundRadius"])
            noise = np.maximum(2., np.sqrt(gaussian_filter(residual*residual, parameters["rmsRadius"]))* .16)
            fields[polarity] = photo, gray, noise
        photo, gray, noise = fields[polarity]; c = copy.deepcopy(site)
        x, y = np.rint(c["seed"]).astype(int); c["noiseEstimate"] = float(noise[y, x])
        return photo, gray, c
    def policy(site):
        identity = site.get("instanceId")
        if identity not in canonical: return dict(accepted=False, reason="not_in_current_source_ledger")
        # A current source ID selects its immutable captured observation; caller
        # flags, replacement polygons or prior-model proof are not authority.
        site = canonical[identity]
        if identity in measured: return copy.deepcopy(measured[identity])
        if site.get("seedSource") != "native_photo_body": return dict(accepted=False, reason="no_current_native_source_trace")
        raw = site.get("measuredSourceTrace")
        if raw is None: return dict(accepted=False, reason="no_measured_source_trace")
        if not assess_numeric_polygon(raw)["eligible"]: return dict(accepted=False, reason="source_trace_numerically_unmeasurable")
        current = context(site)
        if current is None: return dict(accepted=False, reason="unresolved_source_phase")
        photo, gray, c = current
        # The original kernel's strict, fresh multi-channel measurement can
        # provide a clean INNER source footprint when the threshold/raw extent
        # has texture attachments. No invented polygon or outer supervision.
        core, consensus = source_core(c, photo, gray, centers)
        if (core is not None and consensus.get("accepted") is True and
            len(consensus.get("consensusFields", [])) >= 3 and assess_numeric_polygon(core)["eligible"]):
            evidence = {**consensus, "proofRole": "current_original_three_channel_inner_body_only",
                "currentInnerBodySourceTrace": np.asarray(core).tolist(), "sourcePresenceOnly": True,
                "createsOwner": False, "sourcePixelsUnchanged": True,
                "sourceObservationRole": "inner_body_source_footprint_not_confirmed_outer",
                "eligibleForOuterBoundarySupervision": False, "targetPhysicalIdentityConfirmed": False,
                "proofScope": "current_original_inner_body_presence_not_complete_outer"}
            measured[identity] = copy.deepcopy(evidence)
            return evidence
        polarity = site.get("photoBodyEvidence", {}).get("sourcePolarity", parameters.get("polarity", "bright"))
        _, evidence = measure(c, np.asarray(raw, float), gray, photo, centers, {**parameters, "polarity": polarity})
        evidence = {**evidence, "targetPhysicalIdentityConfirmed": False,
                "proofScope": "current_measured_visible_source_only_not_complete_outer_or_manufacturing_identity"}
        measured[identity] = copy.deepcopy(evidence)
        return evidence
    def verify_final_outer(candidate, site):
        identity = site.get("instanceId")
        if identity not in canonical or candidate.get("instanceId") != identity:
            return dict(qualified=False, reason="not_in_current_source_ledger")
        source = canonical[identity]; q = np.asarray(candidate.get("polygon", candidate.get("rectifiedPoints")), float)
        if not assess_numeric_polygon(q)["eligible"]:
            return dict(qualified=False, reason="final_path_not_numerically_measurable")
        path_sha = hashlib.sha256(np.ascontiguousarray(q, dtype=np.float64).tobytes()).hexdigest()
        center = np.asarray(candidate.get("seed", candidate.get("fittedCenter")), float)
        if not np.array_equal(center, np.asarray(source["seed"], float)):
            return dict(qualified=False, reason="final_center_differs_from_frozen_source")
        key = identity, path_sha
        if key in final_roles: return copy.deepcopy(final_roles[key])
        current = context(source)
        if current is None: return dict(qualified=False, reason="unresolved_source_phase")
        photo, gray, c = current; presence = policy(source)
        core = presence.get("currentInnerBodySourceTrace")
        if core is None and presence.get("accepted") is True: core = source.get("measuredSourceTrace")
        role = outer_role(c, q, gray, photo, None if core is None else np.asarray(core, float))
        result = {**role, "actualFinalPolygonSHA256": path_sha,
            "rectifiedPixelSHA256": ledger.rectified_pixel_sha256,
            "currentFinalPathReevaluated": True, "roleBindingVersion": VERSION,
            "physicalIdentityConfirmed": False}
        final_roles[key] = copy.deepcopy(result)
        return result
    policy.verify_final_outer = verify_final_outer
    return policy


def apply_source_state_authority(model, rgb, ledger, *, presence_policy=None):
    """Retain every current external source ID in one of three typed buckets.

    New sourcePositionReviews are hypotheses/reviews, never counted as filled
    instances. Inherited fields are discarded and recomputed from the ledger.
    Geometry, final contours, masks and label mappings are not modified.
    """
    ledger.validate(model, rgb)
    output = dict(model)
    output.pop("sourcePositionReviews", None); output.pop("sourceStateAuthority", None)
    canonical = {r["instanceId"] for r in model.get("contours", [])+model.get("outerBoundaryReviews", [])}
    mapping_ids = set(model.get("label_to_instance", {}).values())
    inverse = np.asarray(model["inverseHomography"], float)
    markers = []; errors = []
    reasons = {}
    for item in model.get("diagnostics", {}).get("rejections", []):
        if item.get("instanceId") is not None: reasons.setdefault(item["instanceId"], set()).add(item.get("reason", "unresolved_source"))
    for site in ledger.sites:
        identity = site["instanceId"]
        if identity in canonical: continue
        point = np.asarray(site["seed"], float)
        radius = float(site.get("observedRadius") or site.get("classRadius") or 1.)
        if not np.isfinite(radius) or radius <= 0: radius = 1.
        projected = _project([point, point+[radius, 0.], point+[0., radius]], inverse)
        source = projected[0]; source_radius = float(np.mean(np.linalg.norm(projected[1:]-source, axis=1)))
        if not np.isfinite(source_radius) or source_radius <= 0: raise ValueError("Unresolved source radius transport failed")
        evidence = presence_policy(copy.deepcopy(site)) if presence_policy is not None else dict(accepted=False, reason="source_presence_not_independently_remeasured")
        measured_presence = evidence.get("accepted") is True
        marker = dict(id="SR-"+identity, instanceId=identity, associatedInstanceId=identity,
            sourceInstanceId=identity, kind="source_position_review", status="review", physicalRole="unknown",
            visualClass=site.get("visualClass", "unresolved"), sourceIndex=site.get("sourceIndex"),
            x=float(source[0]), y=float(source[1]), rectifiedX=float(point[0]), rectifiedY=float(point[1]),
            sourceReviewCenter=source.tolist(), sourceFittedCenter=source.tolist(),
            sourceReviewBounds=[float(source[0]-source_radius), float(source[1]-source_radius), 2*source_radius, 2*source_radius],
            sourceReviewPoints=[], sourcePartialOuterArcs=[], radius=radius, sourceRadius=source_radius,
            confidence=None, confidenceRole="unconfirmed_source_position_not_physical_identity",
            sourcePresenceState="current_visible_source_evidence_retained" if measured_presence else "unconfirmed_source_hypothesis",
            targetExistenceStatus="unconfirmed", existenceStatus="visible_source_only" if measured_presence else "unconfirmed",
            outerBoundaryComplete=False, annotationOnly=True, filledInstance=False, countsAsInstance=False,
            finalOuterPolygon=None, finalArea=None, area=None, perimeter=None, rectifiedArea=None, rasterArea=None, rasterLabel=None,
            observedSourceArea=None, canRecoverVisible=False, newPhysicalObject=False,
            reason="current_source_id_retained_after_boundary_rejection", reviewReasons=sorted(reasons.get(identity, {"current_source_not_committed"})),
            sourcePresenceEvidence=copy.deepcopy(evidence), sourceObservation=dict(seedSource=site.get("seedSource"), modelArea=site.get("modelArea"),
                photoCenterEvidence=copy.deepcopy(site.get("photoCenterEvidence")), photoCenterRefinement=copy.deepcopy(site.get("photoCenterRefinement"))),
            sourceProofOrigin="current_invocation_prefit_ledger", sourcePresenceIsNotPhysicalPrintConfirmation=True)
        measured = site.get("measuredSourceTrace")
        marker["sourceObservedTracePoints"] = _project(measured, inverse).tolist() if measured is not None and len(measured) >= 2 else []
        marker["sourceObservedTraceClosed"] = False
        marker["sourceObservedTraceScope"] = "current_raw_unvalidated_polyline_not_final_outer"
        if identity in mapping_ids: errors.append(identity)
        markers.append(marker)
    if errors: raise ValueError("Nonowning source reviews have final raster labels: " + str(errors))
    output["sourcePositionReviews"] = markers
    ledger.validate(model, rgb)
    output["sourceStateAuthority"] = dict(version=VERSION, ledgerSHA256=ledger.signature, frameKey=ledger.frame_key,
        rectifiedPixelSHA256=ledger.rectified_pixel_sha256, currentExternalSourceCount=len(ledger.sites),
        nonowningSourcePositions=len(markers), finalGeometryModified=False, masksOrLabelsModified=False,
        lostSourceIdentityPositionsRetained=True, physicalIdentityNotInferred=True)
    return output


def assess_numeric_polygon(points):
    """A roundoff-scale closure gate; it never edits vertices or fixes shape.

    Tolerance is max(1e-12 px, 128*float64_epsilon*max(1,abs(coordinates))).
    Real concavity, U notches and finite thin necks are not shape priors here.
    """
    from shapely.geometry import Polygon, Point
    q = np.asarray(points, float)
    if q.ndim != 2 or q.shape[1:] != (2,) or len(q) < 3 or not np.isfinite(q).all():
        return dict(eligible=False, reason="invalid_nonfinite_or_missing_polygon", minimumClearancePx=None, roundoffTolerancePx=None)
    scale = float(max(1., np.max(abs(q)))); tolerance = float(max(1e-12, 128*np.finfo(np.float64).eps*scale))
    shape = Polygon(q)
    if not shape.is_valid or not np.isfinite(shape.area) or shape.area <= 0:
        return dict(eligible=False, reason="invalid_or_zero_area_polygon", minimumClearancePx=None,
                    coordinateScale=scale, roundoffTolerancePx=tolerance)
    clearance = float(shape.minimum_clearance)
    return dict(eligible=bool(np.isfinite(clearance) and clearance > tolerance),
        reason="closed_geometry_resolved_above_roundoff" if clearance > tolerance else "float64_roundoff_near_self_touch",
        minimumClearancePx=clearance, coordinateScale=scale, roundoffTolerancePx=tolerance,
        toleranceFormula="max(1e-12,128*float64_epsilon*max(1,abs(coordinates)))", verticesModified=False)


class SourceGraphReplayRequired(ValueError):
    """A weak owner must leave the original graph before final commitment."""
    def __init__(self, events):
        self.events = copy.deepcopy(events)
        self.instance_ids = [r["instanceId"] for r in events]
        super().__init__("Current source authority requires original-input graph replay: " + ",".join(self.instance_ids))


def native_outer_unresolved_reason(candidate, parameters):
    """Read a CURRENT kernel decision, never infer exterior from core Q=1.

    This does not affect a distinct bright_body branch, measured source partial,
    or an explicitly qualified existing exterior. The full raw entry strips
    inherited Native proposal/outer-review fields before current measurement.
    """
    if parameters.get("boundaryTarget") != "outer-visible-including-dark-rim": return None
    if candidate.get("annotationOnly") or candidate.get("boundaryMode") != "native_photo_silhouette": return None
    role = (candidate.get("nativeOuterProposalDiagnostics") or {}).get("existingSourceRole") or {}
    if role.get("qualified") is True: return "native_qualified_outer_requires_final_path_revalidation"
    reasons = candidate.get("reviewReasons", [])
    if "native_photo_body_outer_dark_rim_not_yet_adjudicated" in reasons:
        return "chosen_native_source_outer_not_yet_adjudicated"
    if role.get("qualified") is False:
        return "chosen_native_source_has_no_qualified_target_outer_role"
    return None


def _current_outer_status(candidate, site, parameters, presence_policy):
    reason = native_outer_unresolved_reason(candidate, parameters)
    if reason is None: return None, None
    verifier = getattr(presence_policy, "verify_final_outer", None)
    final = verifier(candidate, site) if verifier is not None and site is not None else None
    if final is not None and final.get("qualified") is True:
        return None, final
    if reason == "native_qualified_outer_requires_final_path_revalidation":
        reason = "native_outer_qualification_failed_actual_final_path_revalidation"
    return reason, final


def _with_final_outer_role(candidate, proof):
    reasons = list(candidate.get("reviewReasons", []))
    resolved = [r for r in reasons if r == "native_photo_body_outer_dark_rim_not_yet_adjudicated"]
    return {**candidate, "finalOuterQualification": proof, "outerBoundaryComplete": True,
        "outerTargetStatus": "current_original_photo_outer_role_qualified",
        "measurementRole": "current_photo_qualified_visible_outer",
        "sourceQuality": candidate.get("quality"), "finalOuterQuality": proof.get("phaseQuality"),
        "qualityRole": "legacy_source_score_with_separate_actual_final_outer_evidence",
        "reviewReasons": [r for r in reasons if r not in resolved],
        "authorityResolvedReviewReasons": resolved,
        "physicalIdentityConfirmed": False}


def _outer_source_decision(candidate, site, peers, parameters, presence_policy, *, status=None, nonowning_ids=None):
    """Reliable source site retains its planes; an unproven site is pruned."""
    from shapely.geometry import Polygon, Point
    reason, final_role = _current_outer_status(candidate, site, parameters, presence_policy) if status is None else status
    if reason is None: return None
    if site is None: raise ValueError("Outer demotion has no current source ledger identity")
    presence = presence_policy(copy.deepcopy(site)) if presence_policy is not None else dict(accepted=False)
    raw = presence.get("currentInnerBodySourceTrace", site.get("measuredSourceTrace"))
    reliable = bool(presence.get("accepted") is True and raw is not None and assess_numeric_polygon(raw)["eligible"])
    event = dict(instanceId=candidate["instanceId"], center=np.asarray(site["seed"]).tolist(),
        stage="outer_target_authority", reason=reason, currentNativeSourceEvidence=copy.deepcopy(presence),
        sourceObservationRole="inner_body_source_footprint_not_confirmed_outer", finalOuterConfirmed=False,
        sourceTraceWillNotBecomeOuterSupervision=True, sharedGraphCenterUnchanged=True,
        decision="trusted_source_retained_nonowning" if reliable else "weak_owner_removed_then_neighbors_refitted")
    if final_role is not None: event["actualFinalOuterRole"] = final_role
    if reliable:
        center = np.asarray(candidate.get("seed", candidate.get("fittedCenter")), float)
        if not np.array_equal(center, np.asarray(site["seed"], float)):
            raise ValueError("Trusted Native source center changed; its graph must be rebuilt")
        source = Polygon(raw); chosen = Polygon(candidate.get("polygon", candidate.get("rectifiedPoints")))
        event["chosenFootprintContainsMeasuredSource"] = bool(chosen.is_valid and chosen.covers(source))
        # A freshly measured source may differ from an old core by subpixels.
        # It need not be a subset of that old core. The necessary final-state
        # invariant is actual source exclusion against every surviving peer.
        safe = bool(source.is_valid and source.contains(Point(center)))
        distances = []
        for peer in peers:
            if peer["instanceId"] == candidate["instanceId"] or peer.get("annotationOnly"): continue
            peer_center = peer.get("seed", peer.get("fittedCenter"))
            if source.covers(Point(peer_center)): safe = False
            # Every unresolved Native below is demoted synchronously; it is
            # not a formal filled peer after this authority decision. All
            # surviving formal paths still require the original positive gap.
            if nonowning_ids is not None and peer["instanceId"] in nonowning_ids: continue
            q = peer.get("polygon", peer.get("rectifiedPoints")); distance = float(source.distance(Polygon(q)))
            distances.append(distance)
            if distance < parameters["separationGap"]-1e-8: safe = False
        event["minimumSourcePeerDistancePx"] = min(distances) if distances else None
        if not safe:
            event.update(decision="trusted_source_requires_source_core_graph_rebuild",
                         reason="trusted_source_trace_not_exclusive_in_current_graph")
        event["sourceCoreGeometryExclusive"] = bool(safe)
    return event


def _make_source_only_review(candidate, site, presence, backend):
    from .classic_bridge import _temporary_classic_imports
    current = copy.deepcopy(site)
    current["reviewReasons"] = sorted(set(candidate.get("reviewReasons", []) + ["native_inner_source_is_not_confirmed_outer"]))
    with _temporary_classic_imports(backend.source_directory):
        import fitting_flow
        review = fitting_flow._outer_source_review(current, np.asarray(presence.get("currentInnerBodySourceTrace", site["measuredSourceTrace"]), float),
            {**presence, "proofRole": "current_native_visible_first_fall_only"},
            dict(partialArcs=[], reason="target_outer_unadjudicated_no_forced_closed_path", selectedOuterArcsUnavailable=True))
    review.update(sourceObservationRole="inner_body_source_footprint_not_confirmed_outer",
        sourceBoundaryRole="inner_body", observedSourceAreaRole="inner_body_source_footprint_not_final_outer",
        sourceTraceIsConfirmedOuter=False, eligibleForOuterBoundarySupervision=False,
        sourceProofRole="current_native_inner_body_source_footprint",
        sourcePresenceEvidence=copy.deepcopy(presence), sourceAuthorityVersion=VERSION,
        sourceExclusionSiteRetained=True, ownershipIdentityRemoved=False, canRecoverVisible=False)
    return review


def plan_native_outer_authority(model, ledger, backend, *, presence_policy=None):
    """Quarantine uncertain source/conflict groups without inventing identity.

    This changes measurement state, not the frozen center cohort or source
    traces. An unconfirmed exterior is not a disproved source identity. Only
    the separate pre-existing numeric/weak-identity guard requests a refit.
    """
    from shapely.geometry import Polygon, Point, box
    from shapely.strtree import STRtree
    parameters = model["parameters"]; sites = {s["instanceId"]: s for s in ledger.sites}
    candidates = model.get("contours", []); by_id = {c["instanceId"]: c for c in candidates}
    # AABB queries are conservative candidate filtering only. All admitted pairs
    # still use the identical exact distance/covers predicates in original row
    # order. Cache GEOS objects instead of reconstructing each far-away pair.
    index_ids=[c["instanceId"]for c in candidates if not c.get("annotationOnly")]
    shapes={i:Polygon(by_id[i]["rectifiedPoints"])for i in index_ids}
    centers={i:Point(by_id[i]["fittedCenter"])for i in index_ids}
    shape_tree=STRtree([shapes[i]for i in index_ids]);center_tree=STRtree([centers[i]for i in index_ids])
    def nearby(shape, include_centers=False):
        lo_x,lo_y,hi_x,hi_y=shape.bounds;gap=max(0.,parameters["separationGap"])
        indices=set(map(int,shape_tree.query(box(lo_x-gap,lo_y-gap,hi_x+gap,hi_y+gap))))
        if include_centers:indices.update(map(int,center_tree.query(box(lo_x,lo_y,hi_x,hi_y))))
        return [index_ids[k]for k in sorted(indices)]
    events = []; reviews = []; keep = []; footprints = {}; presences = {}; causes = {}
    statuses = {c["instanceId"]: _current_outer_status(c, sites.get(c["instanceId"]), parameters, presence_policy) for c in candidates}
    nonowning = {identity for identity, status in statuses.items() if status[0] is not None}
    for identity in nonowning: causes[identity] = dict(reason=statuses[identity][0], kind="unconfirmed_target_outer")
    def measure_source(identity):
        if identity in presences:return presences[identity]
        site=sites.get(identity)
        if site is None:raise ValueError("Quarantine site is absent from the current source ledger")
        evidence=presence_policy(copy.deepcopy(site))if presence_policy is not None else dict(accepted=False)
        trace=evidence.get("currentInnerBodySourceTrace",site.get("measuredSourceTrace"))
        if evidence.get("accepted")is True and trace is not None and assess_numeric_polygon(trace)["eligible"]:
            shape=Polygon(trace)
            if shape.contains(Point(site["seed"])):footprints[identity]=(np.asarray(trace,float),shape)
        presences[identity]=evidence;return evidence
    # Existing source-review footprints are already current measured source,
    # never accepted exterior polygons. Include them in the same conflict audit.
    for review in model.get("outerBoundaryReviews",[]):
        trace=review.get("sourceReviewRectifiedPoints")
        if trace is not None and assess_numeric_polygon(trace)["eligible"]:
            footprints[review["instanceId"]]=(np.asarray(trace,float),Polygon(trace))
    # Runtime numeric rejection may already have removed a Native measurement
    # from contours. Its identity was not disproved: carry its actual frozen
    # center through the FINAL closure too, even without a measured footprint.
    retained_context={r["instanceId"] for r in model.get("outerBoundaryReviews",[])}
    numeric_native={r["instanceId"] for r in model.get("diagnostics",{}).get("rejections",[])
        if r.get("decision")=="native_source_measurement_quarantined_context_retained"}
    retained_context|=numeric_native
    if not retained_context<=set(sites):raise ValueError("Retained provisional context is absent from the current source ledger")
    edges=[];iterations=0
    while True:
        iterations+=1;added=set()
        for identity in sorted(nonowning):measure_source(identity)
        for identity,(_,shape)in list(footprints.items()):
            for other in nearby(shape,include_centers=True):
                peer=by_id[other]
                if other==identity or other in nonowning or peer.get("annotationOnly"):continue
                distance=float(shape.distance(shapes[other]))
                if distance<parameters["separationGap"]-1e-8 or shape.covers(centers[other]):
                    added.add(other);causes[other]=dict(reason="source_footprint_conflict_group_requires_review",kind="source_conflict",peerInstanceId=identity,distancePx=distance)
                    edges.append(dict(a=identity,b=other,distancePx=distance))
        # No measured footprint does not erase a retained source position.
        # Include its frozen center in the same closure, rather than discovering
        # this ordinary ambiguity only in the final fail-closed assertion.
        for identity in sorted(nonowning|retained_context):
            center=Point(sites[identity]["seed"])
            for k in sorted(map(int,shape_tree.query(center))):
                other=index_ids[k];peer=by_id[other]
                if other in nonowning or other==identity or peer.get("annotationOnly"):continue
                if shapes[other].covers(center):
                    added.add(other);causes[other]=dict(reason="provisional_source_center_conflict_group_requires_review",kind="source_center_conflict",peerInstanceId=identity,distancePx=0.)
                    edges.append(dict(a=identity,b=other,distancePx=0.,conflictRole="provisional_frozen_center"))
        # A cap influenced by an uncertain neighbor must still be an actual
        # final photo boundary. Reuse the existing strict role test; do not
        # change image cost, optics, vertices, or small/source-partial branches.
        uncertain=nonowning|retained_context|added
        verifier=getattr(presence_policy,"verify_final_outer",None)
        for peer in candidates:
            identity=peer["instanceId"]
            if identity in uncertain or peer.get("annotationOnly")or peer.get("classRadius",0)<16.:continue
            if peer.get("boundaryMode")not in("dark_ring","joint_dark_ring"):continue
            cap=peer.get("clippedAreaFraction",0)>1e-10 or (peer.get("jointDiagnostics")or{}).get("separatorLimitedFraction",0)>0
            if not cap or not(set(peer.get("neighborIds",[]))&uncertain):continue
            proof=verifier(peer,sites[identity])if verifier is not None else None
            if proof is None or proof.get("qualified")is not True:
                added.add(identity);causes[identity]=dict(reason="cap_affected_final_outer_not_confirmed",kind="provisional_neighbor_context")
                statuses[identity]=("cap_affected_final_outer_not_confirmed",proof)
            else:statuses[identity]=(None,proof)
        if not added:break
        nonowning|=added
        if iterations>len(candidates)+1:raise ValueError("Source conflict quarantine did not stabilize")
    inverse = np.asarray(model["inverseHomography"], float)
    for candidate in candidates:
        identity=candidate["instanceId"];status=statuses[identity]
        if identity not in nonowning:
            keep.append(_with_final_outer_role(candidate, status[1]) if status[1] is not None else candidate)
            continue
        evidence=measure_source(identity);reliable=identity in footprints
        event=dict(instanceId=identity,center=np.asarray(candidate["fittedCenter"]).tolist(),stage="outer_target_authority",
            reason=causes[identity]["reason"],cause=causes[identity],currentNativeSourceEvidence=evidence,
            decision="source_state_quarantined_context_retained",sourceIdentityDisproved=False,
            provisionalFrozenCenterContextRetained=True,sourceFootprintAvailable=reliable,
            actualFinalOuterRole=status[1],sourceTraceWillNotBecomeOuterSupervision=True)
        events.append(event)
        if not reliable:continue # same-ID position review is created from ledger
        site = sites[identity]
        review = _make_source_only_review(candidate, site, evidence, backend)
        source = _project(review["sourceReviewRectifiedPoints"], inverse)
        center = _project([site["seed"]], inverse)[0]
        lo, hi = source.min(0), source.max(0)
        review.update(sourceReviewPoints=source.tolist(), sourceReviewCenter=center.tolist(), sourceFittedCenter=center.tolist(),
            sourceReviewBounds=[float(lo[0]), float(lo[1]), float(hi[0]-lo[0]), float(hi[1]-lo[1])],
            sourcePartialOuterArcs=[], observedSourceArea=float(Polygon(source).area),
            x=float(center[0]), y=float(center[1]), coordinateSystem=model.get("coordinateSystem"),
            provisionalFrozenCenterContextRetained=True,sourceIdentityDisproved=False,quarantineCause=causes[identity])
        reviews.append(review)
    for identity in sorted(numeric_native-set(by_id)):
        events.append(dict(instanceId=identity,center=np.asarray(sites[identity]["seed"]).tolist(),stage="outer_target_authority",
            reason="native_numeric_measurement_context_retained",cause=dict(kind="native_numeric_measurement",reason="numeric_measurement_is_not_identity_disproof"),
            decision="source_state_quarantined_context_retained",sourceIdentityDisproved=False,
            provisionalFrozenCenterContextRetained=True,sourceFootprintAvailable=identity in footprints,
            actualFinalOuterRole=None,sourceTraceWillNotBecomeOuterSupervision=True))
    # Honest final-state invariant: no surviving formal path covers a retained
    # reliable source footprint or a newly quarantined former owner's center.
    footprint_ids=list(footprints);footprint_tree=STRtree([footprints[i][1]for i in footprint_ids])
    context_ids=sorted(nonowning|retained_context);context_tree=STRtree([Point(sites[i]["seed"])for i in context_ids])
    for peer in keep:
        if peer.get("annotationOnly"):continue
        shape=shapes[peer["instanceId"]];lo_x,lo_y,hi_x,hi_y=shape.bounds;gap=max(0.,parameters["separationGap"])
        for k in sorted(map(int,footprint_tree.query(box(lo_x-gap,lo_y-gap,hi_x+gap,hi_y+gap)))):
            identity=footprint_ids[k];_,body=footprints[identity]
            if identity!=peer["instanceId"]and shape.distance(body)<parameters["separationGap"]-1e-8:
                raise ValueError("Residual formal/source-footprint conflict after quarantine")
        if any(shape.covers(Point(sites[context_ids[int(k)]]["seed"]))for k in context_tree.query(shape)):
            raise ValueError("Formal polygon covers a quarantined source center")
    return dict(contours=keep, outerBoundaryReviews=reviews, events=events,
        requiresGraphReplay=[],provisionalSourceSites=sorted(nonowning|retained_context),conflictEdges=edges,
        quarantineIterations=iterations,sourceContextAuditPassed=True)


def guard_numeric_fit(accepted, metadata, base, rgb, parameters, ledger, backend, *,
                      presence_policy=None, reference_count=None, source_inverse=None):
    """Wrap one frozen fitting pass, so weak owners get the existing refit.

    Weak invalid closed paths enter postGraphPhotoRejectedIds. The unchanged
    _fit_round removes those sites and synchronously rebuilds/refits neighbors.
    A proven Native source whose actual valid raw footprint is contained in the
    rejected proposal may stay as a nonowning source exclusion site; its center
    and original planes remain appropriate. No invalid proposal becomes source.
    """
    from shapely.geometry import Polygon
    from .classic_bridge import _temporary_classic_imports
    sites = {row["instanceId"]: row for row in ledger.sites}
    inverse = np.eye(3) if source_inverse is None else np.asarray(source_inverse)
    events = []; kept = []; weak = set(); meta = copy.deepcopy(metadata)
    reviews = list(meta.get("outerBoundaryReviews", []))
    for candidate in accepted:
        if candidate.get("annotationOnly") or candidate.get("kind") == "internal": kept.append(candidate); continue
        # Outer uncertainty is a FINAL state quarantine, never an identity
        # deletion request. This runtime retry remains the old numeric guard.
        evidence = dict(rectified=assess_numeric_polygon(candidate["polygon"]),
                        source=assess_numeric_polygon(_project(candidate["polygon"], inverse)))
        if all(part["eligible"] for part in evidence.values()): kept.append(candidate); continue
        identity = candidate["instanceId"]; site = sites.get(identity)
        if site is None: raise ValueError("Numeric rejection has no current source ledger identity")
        presence = presence_policy(copy.deepcopy(site)) if presence_policy is not None else dict(accepted=False)
        raw = presence.get("currentInnerBodySourceTrace", site.get("measuredSourceTrace"))
        trusted = bool(presence.get("accepted") is True and raw is not None and assess_numeric_polygon(raw)["eligible"])
        if site.get("seedSource") == "native_photo_body":
            # A numerically invalid measurement does not disprove a current
            # photo-body identity. Retain its center provisionally and let the
            # final conflict closure quarantine any incompatible measurements.
            event=dict(instanceId=identity,center=np.asarray(site["seed"]).tolist(),stage="numeric_geometry",
                reason="closed_measurement_below_float64_coordinate_resolution",numericEvidence=evidence,
                decision="native_source_measurement_quarantined_context_retained",sourceIdentityDisproved=False)
            events.append(event);meta.setdefault("rejections",[]).append(event)
            if trusted:
                review=_make_source_only_review(candidate,site,presence,backend)
                if not any(r["instanceId"]==identity for r in reviews):reviews.append(review)
            original=next(r for r in base if r["instanceId"]==identity)
            meta.setdefault("_sourceReviewAnchors",[]).append(copy.deepcopy(original))
            continue
        independently_present = trusted
        if trusted:
            source_shape = Polygon(raw); proposed = Polygon(candidate["polygon"])
            trusted = bool(proposed.is_valid and proposed.covers(source_shape))
            if trusted:
                for peer in accepted:
                    if peer["instanceId"] == identity or peer.get("annotationOnly"): continue
                    if source_shape.distance(Polygon(peer["polygon"])) < parameters["separationGap"]-1e-8:
                        trusted = False; break
        if independently_present and not trusted:
            raise ValueError("Trusted current source requires a new source-core graph before numeric closure rejection; no weak-owner deletion or final measurements committed: " + identity)
        event = dict(instanceId=identity, center=np.asarray(site["seed"]).tolist(), stage="numeric_geometry",
            reason="closed_measurement_below_float64_coordinate_resolution", sourceWindowRetainedForReview=True,
            classRadius=site.get("classRadius"), numericEvidence=evidence,
            decision="trusted_source_retained_nonowning" if trusted else "weak_owner_removed_then_neighbors_refitted")
        events.append(event); meta.setdefault("rejections", []).append(event)
        if trusted:
            with _temporary_classic_imports(backend.source_directory):
                import fitting_flow
                review = fitting_flow._outer_source_review(candidate, raw,
                     {**presence, "proofRole": "current_native_visible_first_fall_only"}, {"partialArcs": []})
            review["reviewReasons"] = sorted(set(review["reviewReasons"]+[event["reason"]]))
            reviews.append(review)
            original = next(r for r in base if r["instanceId"] == identity)
            meta.setdefault("_sourceReviewAnchors", []).append(copy.deepcopy(original))
        else:
            weak.add(identity); kept.append(candidate)
    if weak:
        meta["postGraphPhotoRejectedIds"] = sorted(set(meta.get("postGraphPhotoRejectedIds", [])) | weak)
    meta["outerBoundaryReviews"] = reviews
    if events and not weak:
        from .classic_bridge import _temporary_classic_imports
        with _temporary_classic_imports(backend.source_directory):
            from geometry_authority import _audit
            values = [{**r, "seed": np.asarray(r["seed"])} for r in kept]
            meta["geometry"] = {**meta["geometry"], **_audit(values,
                {i: Polygon(r["polygon"]) for i, r in enumerate(values) if not r.get("annotationOnly")}, parameters["separationGap"])}
        count = reference_count if reference_count is not None else sum(r.get("kind") != "internal" for r in base)
        exterior = [r for r in kept if not r.get("annotationOnly")]
        meta["score"] = sum(r["quality"] for r in exterior)/max(count, 1)-.5*(count-len(exterior))/max(count, 1)
    return kept, meta, events


def finalize_source_authority(model, stages, ledger, backend, *, presence_policy=None):
    """Rebuild masks/labels only from numerically eligible authoritative paths.

    In the full runtime weak numerical owners were already removed and refitted
    by guard_numeric_fit. This final gate also protects imported/comparison A
    artifacts; its audit explicitly says if no graph replay was performed.
    """
    from shapely.geometry import Polygon
    from .classic_bridge import _temporary_classic_imports
    rgb = stages["rectified"]; ledger.validate(model, rgb)
    plan = plan_native_outer_authority(model, ledger, backend, presence_policy=presence_policy)
    if plan["requiresGraphReplay"]: raise SourceGraphReplayRequired(plan["requiresGraphReplay"])
    output = dict(model); rejected = []; keep = []
    output["outerBoundaryReviews"] = list(model.get("outerBoundaryReviews", [])) + plan["outerBoundaryReviews"]
    review_ids = [r["instanceId"] for r in output["outerBoundaryReviews"]]
    if len(review_ids) != len(set(review_ids)): raise ValueError("Duplicate canonical outer source-review ID")
    if plan["events"]:
        output["warnings"] = sorted(set(model.get("warnings", []) + ["outer_boundary_unresolved"]))
    for row in plan["contours"]:
        if row.get("annotationOnly"): keep.append(row); continue
        evidence = dict(rectified=assess_numeric_polygon(row["rectifiedPoints"]), source=assess_numeric_polygon(row["contourPoints"]))
        if all(r["eligible"] for r in evidence.values()): keep.append(row)
        else: rejected.append(dict(instanceId=row["instanceId"], reason="numeric_closed_geometry_not_measurable", evidence=evidence,
                 proposedFinalRectifiedPoints=copy.deepcopy(row["rectifiedPoints"]), proposalIsDiagnosticNotObservedRaw=True))
    ids = {r["instanceId"] for r in keep if not r.get("annotationOnly")}
    keep = [r for r in keep if not r.get("annotationOnly") or r.get("parentInstanceId") in ids]
    output["contours"] = copy.deepcopy(keep)
    values = [dict(instanceId=r["instanceId"], seed=np.asarray(r["fittedCenter"], float), polygon=np.asarray(r["rectifiedPoints"], float),
        kind="internal" if r.get("annotationOnly") else "external", annotationOnly=bool(r.get("annotationOnly"))) for r in keep]
    scale = int(model.get("analysisRasterScale", 2)); p = model["parameters"]
    mask, labels, mapping, raster = backend.rasterize_instances(values, model["width"], model["height"], scale)
    with _temporary_classic_imports(backend.source_directory):
        from geometry_authority import _audit
        geometry = _audit(values, {i: Polygon(r["polygon"]) for i, r in enumerate(values) if not r["annotationOnly"]}, p["separationGap"])
    if not raster["passed"] or not geometry["passed"]: raise ValueError("New final source authority geometry/raster failed")
    output["label_to_instance"] = mapping
    inverse = {identity: int(label) for label, identity in mapping.items()}
    areas = {r["instanceId"]: r["pixelArea"] for r in raster["objects"]}
    for row in output["contours"]:
        row["rasterLabel"] = inverse.get(row["instanceId"]); row["rasterArea"] = areas.get(row["instanceId"])
    diagnostics = dict(output.get("diagnostics", {})); diagnostics["kernelGeometryAudit"] = diagnostics.get("geometryAudit")
    diagnostics["kernelRasterAudit"] = diagnostics.get("rasterAudit")
    diagnostics["geometryAudit"] = {**geometry, "sourceStateAuthorityVersion": VERSION}
    diagnostics["rasterAudit"] = raster; output["diagnostics"] = diagnostics
    runtime_outer = [r for r in diagnostics.get("rejections", []) if r.get("stage") == "outer_target_authority"]
    weak_replayed = sorted({r["instanceId"] for r in diagnostics.get("rejections", []) if r.get("decision") == "weak_owner_removed_then_neighbors_refitted"})
    demoted_ids = plan["provisionalSourceSites"]
    diagnostics["outerTargetAuthority"] = dict(version=VERSION, demotedNativeSources=runtime_outer+plan["events"],
        sourceBoundaryStateDoesNotDisproveIdentity=True,provisionalFrozenCenterContextRetained=True,
        retainedContextIsNotOwningOrExclusiveGeometry=True,sourceContextAuditPassed=plan["sourceContextAuditPassed"],
        conflictEdges=plan["conflictEdges"],quarantineIterations=plan["quarantineIterations"],
        weakOwnersRemovedWithActualGraphReplay=weak_replayed,
        graphReplayRequired=False, oldAcceptedPolygonsUsedAsObservedSource=False)
    output["numericGeometryReviews"] = rejected
    output = apply_source_state_authority(output, rgb, ledger, presence_policy=presence_policy)
    quarantined={r["instanceId"]:r for r in plan["events"]}
    for row in output.get("sourcePositionReviews",[]):
        if row["instanceId"]in quarantined:
            row.update(provisionalFrozenCenterContextRetained=True,sourceIdentityDisproved=False,
                quarantineCause=quarantined[row["instanceId"]]["cause"],sourceBoundaryRole="unconfirmed_source_position")
    output["sourceStateAuthority"].update(numericFinalRejectedIDs=[r["instanceId"] for r in rejected],
        finalGeometryModified=bool(rejected or plan["events"] or runtime_outer), masksOrLabelsModified=bool(rejected or plan["events"] or runtime_outer),
        finalGateOnlyGeometryModified=bool(rejected or plan["events"]),
        survivingPolygonVerticesModified=False,
        postHocRemovalWithoutGraphReplay=bool(rejected),
        outerSourceDemotedIDs=demoted_ids,
        trustedOuterSourceDemotionIsNotIdentityRemoval=True,
        postHocBoundaryStateQuarantine=True,provisionalFrozenCenterContextRetained=True,
        numericClosureTolerance="max(1e-12px,128*float64_epsilon*max(1,abs(coordinates)))")
    new_stages = dict(stages, accepted_contour_mask=mask, instance_labels=labels)
    return output, new_stages


def merge_source_state_markers(finder_result, model, rgb, ledger):
    """Expose stable source positions, merging nearby ordinary finder aliases."""
    ledger.validate(model, rgb)
    authority = model.get("sourceStateAuthority", {})
    if authority.get("version") != VERSION or authority.get("ledgerSHA256") != ledger.signature:
        raise ValueError("Current source-state authority must be applied before merging markers")
    sites = {r["instanceId"]: np.asarray(r["seed"], float) for r in ledger.sites}
    markers = copy.deepcopy(model.get("sourcePositionReviews", [])); by_id = {m["associatedInstanceId"]: m for m in markers}
    for identity, marker in by_id.items():
        if identity not in sites or not np.array_equal(sites[identity], [marker["rectifiedX"], marker["rectifiedY"]]):
            raise ValueError("Source marker center/identity differs from the frozen ledger")
        if marker.get("rasterLabel") is not None or marker.get("finalArea") is not None:
            raise ValueError("Nonowning source marker cannot carry final measurements")
    output = copy.deepcopy(finder_result); kept = []
    for candidate in output.get("candidates", []):
        identity = candidate.get("associatedInstanceId")
        if identity in by_id:
            by_id[identity].setdefault("finderEvidence", []).append(candidate); continue
        if identity is None and candidate.get("kind") in ("visible_untraced", "pattern_gap") and markers:
            point = np.array([candidate["rectifiedX"], candidate["rectifiedY"]])
            distances = np.array([np.linalg.norm(point-sites[m["associatedInstanceId"]]) for m in markers])
            k = int(distances.argmin()); marker = markers[k]
            gate = max(1.5, .35*min(float(candidate.get("radius", 1.)), marker["radius"]))
            if distances[k] <= gate:
                marker.setdefault("finderEvidence", []).append(candidate); continue
        kept.append(candidate)
    output["candidates"] = kept+markers
    output["sourceStateAuthorityVersion"] = VERSION
    output["sourceStateAssociatedPositions"] = len(markers)
    return output
