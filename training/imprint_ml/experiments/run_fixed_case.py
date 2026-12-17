"""Run an archived original-RGB fixed-observation case through real A/B/C.

No model -> explicit A-only fallback. Learned probabilities must be produced by
predict from an actual trained checkpoint. B's minimal components stay
diagnostic; A/C retain the frozen fitting-stage photo/geometry acceptance rules.
This is a development fitting experiment, not independently labeled accuracy.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from imprint_ml.classic_bridge import (ClassicBackend, CostWeights, ProbabilityMaps,
    frozen_fitting_arm, pixel_sha256)
from imprint_ml.hybrid import FixedSite, neural_only_candidates


def serial(value):
    if isinstance(value, np.ndarray): return value.tolist()
    if isinstance(value, np.generic): return value.item()
    if isinstance(value, dict): return {str(k): serial(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [serial(v) for v in value]
    return value


def save_json(path, value):
    path.write_text(json.dumps(serial(value), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def render(rgb, fit, title):
    canvas = Image.fromarray(rgb.copy()); draw = ImageDraw.Draw(canvas)
    for row in fit.get("accepted", []):
        q = [tuple(p) for p in np.asarray(row["polygon"]).tolist()]
        if len(q) >= 3: draw.line(q+[q[0]], fill="#17f4d6", width=1)
    for row in fit.get("metadata", {}).get("outerBoundaryReviews", []):
        x, y = row["rectifiedReviewCenter"]; draw.ellipse((x-3, y-3, x+3, y+3), outline="#eeeeee")
        for arc in row.get("partialOuterArcs", []):
            points = [tuple(p) for p in arc["points"]]
            if len(points) >= 2: draw.line(points, fill="white", width=1)
    panel = Image.new("RGB", (rgb.shape[1], rgb.shape[0]+28), "#10201e")
    panel.paste(canvas, (0, 28)); ImageDraw.Draw(panel).text((5, 7), title, fill="white")
    return panel


def run(args):
    case_dir = Path(args.case).resolve(); out = Path(args.out).resolve(); out.mkdir(parents=True, exist_ok=False)
    case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    rgb = cv2.cvtColor(cv2.imdecode(np.frombuffer((case_dir / "rgb.png").read_bytes(), np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    if pixel_sha256(rgb) != case["patchPixelSHA256"]: raise ValueError("Case RGB SHA mismatch")
    raw = json.loads((case_dir / "frozen_observations.json").read_text(encoding="utf-8"))
    for c in raw:
        c["seed"] = np.asarray(c["seed"], float)
        for name in ("polygon", "observedBoundaryPolygon"):
            if c.get(name) is not None: c[name] = np.asarray(c[name], float)
    p = json.loads((case_dir / "parameters.json").read_text(encoding="utf-8"))
    with np.load(case_dir / "context.npz", allow_pickle=False) as context:
        confidence = context["confidence"].copy(); foreground = context["observed_foreground"].copy()
    backend = ClassicBackend.load(case["mathSource"], case["mathSourceManifest"])
    bridge_files = [ROOT / "imprint_ml/classic_bridge.py", ROOT / "imprint_ml/hybrid.py", Path(__file__)]
    loaded_bridge = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in bridge_files}
    start = time.perf_counter()
    result = {"A": frozen_fitting_arm(backend, raw, rgb, confidence, p, observed_foreground=foreground,
           notify=lambda *a: print("A", *a, flush=True))}
    times = {"A": time.perf_counter()-start}
    bundle = None
    b = None
    if args.probabilities:
        with np.load(args.probabilities, allow_pickle=False) as values:
            bundle = {key: values[key].copy() for key in ("prob_center", "prob_foreground", "prob_boundary")}
            bundle["model_info"] = json.loads(str(values["model_info_json"].item()))
        maps = ProbabilityMaps.validated(bundle, rgb)
        sites = [FixedSite(**row) for row in json.loads((case_dir / "sites.json").read_text(encoding="utf-8"))]
        b = neural_only_candidates(rgb, sites, maps)
        start = time.perf_counter()
        result["C"] = frozen_fitting_arm(backend, raw, rgb, confidence, p, probability_bundle=bundle,
            weights=CostWeights(neural=args.neural_weight, classic_image=args.classic_image_weight),
            observed_foreground=foreground, notify=lambda *a: print("C", *a, flush=True))
        times["C"] = time.perf_counter()-start
    panels = [render(rgb, {}, "Original RGB - development window")]
    summary = dict(scope=__doc__, case=str(case_dir), fixedSites=len(raw), elapsedSeconds=times,
        model_info=bundle["model_info"] if bundle else None, sourceRGBSHA256=pixel_sha256(rgb),
        sourceCaseManifestSHA256=hashlib.sha256((case_dir / "case.json").read_bytes()).hexdigest(),
        classicSourceManifest=backend.manifest, sameInitialCentersClassesScalesAndObservations=True,
        bridgeSourceSHA256=loaded_bridge,
        configuredImageWeights=dict(neural=args.neural_weight, classic_image=args.classic_image_weight,
                                   boundary=1., foreground_transition=.25, probability_epsilon=1e-5),
        frozenParameters=p, boundaryAccuracy=None, independentGroundTruthAvailable=False,
        fallbackReason=None if bundle else "No model: explicit Classic A only", arms={})
    for arm, data in result.items():
        (out / f"{arm}_accepted_contour_mask.png").write_bytes(cv2.imencode(".png", data["accepted_contour_mask"])[1].tobytes())
        np.save(out / f"{arm}_instance_labels.npy", data["instance_labels"], allow_pickle=False)
        save_json(out / f"{arm}_fitting_result.json", {key: value for key, value in data.items() if key not in ("accepted_contour_mask", "instance_labels")})
        summary["arms"][arm] = dict(finalPolygons=len(data["accepted"]),
             outerBoundaryReviews=len(data["metadata"].get("outerBoundaryReviews", [])),
             sourcePositionRejections=sum(r.get("stage") == "source_exclusion" for r in data["metadata"]["rejections"]),
             neuralJointCalls=len(data["neuralJointCoverage"]), rasterPassed=data["rasterAudit"]["passed"],
             fixedPhotoScore=data["metadata"]["score"], scoreIsNotIndependentAccuracy=True)
    panels.append(render(rgb, result["A"], "A - frozen Classic full fitting stage"))
    if b is not None:
        preview = np.uint8(np.round(np.repeat(bundle["prob_foreground"][:, :, None], 3, axis=2)*255))
        red = np.uint8(np.round(bundle["prob_boundary"]*255)); preview[:, :, 0] = np.maximum(preview[:, :, 0], red)
        bfit = {"accepted": [dict(polygon=row["polygon"]) for row in b if row["polygon"] is not None]}
        panels.append(render(preview, bfit, "B - neural probabilities / diagnostic iso-traces"))
        panels.append(render(rgb, result["C"], "C - learned unary + same frozen mathematics"))
        save_json(out / "B_diagnostic_components.json", dict(candidates=b, finalMeasurementAuthority=False))
        a_by_id = {r["instanceId"]: r for r in result["A"]["accepted"]}
        c_by_id = {r["instanceId"]: r for r in result["C"]["accepted"]}
        changes = []
        for identity in sorted(set(a_by_id) | set(c_by_id)):
            left, right = a_by_id.get(identity), c_by_id.get(identity)
            equal = left is not None and right is not None and np.array_equal(left["polygon"], right["polygon"])
            changes.append(dict(instanceId=identity, A_final=left is not None, C_final=right is not None,
                identicalFinalPath=bool(equal), geometryChangeIsNotAccuracy=not equal))
        summary["fixedFinalPathComparison"] = changes
    canvas = Image.new("RGB", (sum(p.width for p in panels), panels[0].height), "#10201e")
    for i, panel in enumerate(panels): canvas.paste(panel, (i*panel.width, 0))
    canvas.save(out / "actual_fixed_ABC.png")
    backend.assert_unchanged()
    if loaded_bridge != {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in bridge_files}:
        raise RuntimeError("Bridge implementation changed during experiment")
    if pixel_sha256(rgb) != case["patchPixelSHA256"]: raise RuntimeError("Source changed")
    save_json(out / "summary.json", summary)
    print(json.dumps(dict(done=str(out), arms=summary["arms"])), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True); parser.add_argument("--out", required=True)
    parser.add_argument("--probabilities"); parser.add_argument("--neural-weight", type=float, default=1.)
    parser.add_argument("--classic-image-weight", type=float, default=1.)
    run(parser.parse_args())
