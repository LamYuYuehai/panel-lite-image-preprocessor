"""Read-only bridge to a hash-pinned Classic source directory.

No PyTorch import, production monkeypatch, buffer operation, or model fallback is
hidden here.  Joint's unchanged fit() calls its unchanged DP twice.  The optional
subclass changes only the image unary passed to that DP; caps, continuity,
Fourier fitting, the 96 vertices and final geometry authority stay Classic.
"""
from __future__ import annotations

from contextlib import contextmanager
import ast
from dataclasses import dataclass, asdict
import hashlib
import importlib
import json
from pathlib import Path
import sys
import threading
from typing import Any

import numpy as np
from scipy.ndimage import map_coordinates

PIXEL_CENTERS = "zero_based_integer_pixel_centers"
MODULES = ("adaptive_outer_trace", "boundary_evidence", "center_candidates",
           "dark_ring_trace", "fitting_flow", "geometry_authority",
           "instance_identity", "joint_dark_ring", "ownership",
           "photo_body_candidates", "pipeline", "quality_tools")
_IMPORT_LOCK = threading.RLock()


def pixel_sha256(rgb: np.ndarray) -> str:
    """Hash canonical original rectified HWC uint8 RGB bytes (not a PNG file)."""
    image = np.asarray(rgb)
    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Expected immutable-source HWC uint8 RGB")
    return hashlib.sha256(np.ascontiguousarray(image).tobytes()).hexdigest()


def source_manifest(directory: str | Path) -> dict[str, str]:
    directory = Path(directory).resolve()
    return {name + ".py": hashlib.sha256((directory / (name + ".py")).read_bytes()).hexdigest()
            for name in MODULES}


@contextmanager
def _temporary_classic_imports(directory: Path):
    """Prevent mixing installed RC2 modules with a frozen RC6 experiment.

    Imported classes keep their own module globals after this context. The four
    bridge modules have no lazy Classic imports. Existing host modules are
    restored, never overwritten for a subsequent production request.
    """
    with _IMPORT_LOCK:
        saved = {name: sys.modules.get(name) for name in MODULES}
        old_path = sys.path[:]
        prior_bytecode = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            for name in MODULES:
                sys.modules.pop(name, None)
            sys.path.insert(0, str(directory))
            importlib.invalidate_caches()
            yield
        finally:
            sys.dont_write_bytecode = prior_bytecode
            sys.path[:] = old_path
            for name, previous in saved.items():
                if previous is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = previous


@dataclass(frozen=True)
class ClassicBackend:
    source_directory: Path
    manifest: dict[str, str]
    core_version: str
    Joint: Any
    finalize_geometry: Any
    rasterize_instances: Any

    @classmethod
    def load(cls, directory: str | Path, expected: dict[str, str] | None = None):
        path = Path(directory).resolve()
        actual = source_manifest(path)
        if expected is not None and actual != expected:
            raise ValueError("Classic 12-module SHA manifest mismatch")
        with _temporary_classic_imports(path):
            joint = importlib.import_module("joint_dark_ring")
            authority = importlib.import_module("geometry_authority")
        if source_manifest(path) != actual:
            raise RuntimeError("Classic source changed while loading")
        version = None
        for node in ast.parse((path / "pipeline.py").read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "VERSION" for t in node.targets):
                version = ast.literal_eval(node.value)
        if not isinstance(version, str):
            raise ValueError("Frozen Classic pipeline VERSION unavailable")
        return cls(path, actual, version, joint.JointDarkRingTracer,
                   authority.finalize_geometry, authority.rasterize_instances)

    def assert_unchanged(self):
        if source_manifest(self.source_directory) != self.manifest:
            raise RuntimeError("Frozen Classic source drifted during experiment")

    def validate_model_compatibility(self, maps):
        compatibility = maps.model_info.get("math_compatibility")
        compatible = compatibility == self.core_version or (isinstance(compatibility, list) and self.core_version in compatibility)
        if not compatible:
            raise ValueError("Trained model does not declare compatibility with " + self.core_version)
        declared_manifest = maps.model_info.get("classic_source_manifest")
        if declared_manifest is not None and declared_manifest != self.manifest:
            raise ValueError("Trained model Classic source SHA manifest mismatch")


@dataclass(frozen=True)
class ProbabilityMaps:
    prob_center: np.ndarray
    prob_foreground: np.ndarray
    prob_boundary: np.ndarray
    model_info: dict

    @classmethod
    def validated(cls, bundle: dict, rgb: np.ndarray):
        from .contracts.predictions import validate_prediction_bundle
        validate_prediction_bundle(bundle, rgb)
        fields = []
        for name in ("prob_center", "prob_foreground", "prob_boundary"):
            array = np.asarray(bundle[name])
            array = array.copy()
            array.setflags(write=False)
            fields.append(array)
        info = dict(bundle.get("model_info", {}))
        return cls(*fields, info)


@dataclass(frozen=True)
class CostWeights:
    classic_image: float = 1.0
    neural: float = 1.0
    boundary: float = 1.0
    foreground_transition: float = 0.25
    probability_epsilon: float = 1e-5

    def __post_init__(self):
        for key in ("classic_image", "neural", "boundary", "foreground_transition"):
            value = getattr(self, key)
            if not np.isfinite(value) or value < 0:
                raise ValueError(f"Nonnegative finite {key} required")
        if not 0 < self.probability_epsilon < .5:
            raise ValueError("probability_epsilon must be in (0,.5)")


def learned_joint_class(base_class):
    """Return a per-experiment subclass; the frozen class is not monkeypatched."""
    class LearnedJoint(base_class):
        @classmethod
        def from_classic(cls, classic, maps: ProbabilityMaps, weights: CostWeights):
            obj = cls.__new__(cls)
            obj.__dict__ = classic.__dict__.copy()
            obj.dp_cache = classic.dp_cache.copy()
            obj.probability_maps, obj.cost_weights = maps, weights
            obj.bridge_trace = []
            return obj

        def fit(self, i, trace=False):
            self._bridge_site = int(i)
            self._bridge_dp_calls = 0
            self.bridge_trace = []
            center = self.centers[i]
            values = np.array([map_coordinates(q, [[center[1]-self.base.y0], [center[0]-self.base.x0]],
                                              order=1, mode="nearest")[0] for q in self.base.responses])
            eligible = (self.base.radii >= .23*self.pitch[i]) & (self.base.radii <= .51*self.pitch[i])
            values[~eligible] = -1e6
            self._bridge_radius = float(self.base.radii[int(values.argmax())])
            result = super().fit(i, trace=trace)
            if self._bridge_dp_calls != 2:
                raise RuntimeError("Joint fit contract changed; expected exactly two image-cost DP calls")
            result["imageEvidenceMode"] = "learned_joint_unary"
            result["checkpointSHA256"] = self.probability_maps.model_info.get("checkpoint_sha256", self.probability_maps.model_info.get("checkpointSHA"))
            result["neuralScoreIsBoundaryConfirmation"] = False
            return result

        def _dp(self, unary):
            stage = self._bridge_dp_calls
            if stage not in (0, 1):
                raise RuntimeError("Unexpected Joint DP hook; refusing silent algorithm drift")
            self._bridge_dp_calls += 1
            w = self.cost_weights
            # Exact original calculation is retained when the learned term is
            # disabled. This is the strict A == C(weight=0) regression path.
            if w.neural == 0 and w.classic_image == 1:
                self.bridge_trace.append(dict(stage=stage, disabled=True))
                return super()._dp(unary)
            i, scale = self._bridge_site, self.sample_scale
            radius, pitch, center = self._bridge_radius, self.pitch[i], self.centers[i]
            radii = np.arange(1.25*scale, min(.71*pitch, radius+3.1*scale)+.001*scale, .14*scale)
            if unary.shape != (len(self.u), len(radii)):
                raise RuntimeError("Joint polar sampling changed; refusing incompatible hook")
            points = center+self.u[:, None, :]*radii[None, :, None]
            inside = center+self.u[:, None, :]*np.maximum(.25*scale, radii-scale)[None, :, None]
            outside = center+self.u[:, None, :]*(radii+scale)[None, :, None]
            def sample(field, coords):
                return map_coordinates(field, [coords[..., 1], coords[..., 0]], order=1, mode="constant", cval=0)
            pb = sample(self.probability_maps.prob_boundary, points)
            fi = sample(self.probability_maps.prob_foreground, inside)
            fo = sample(self.probability_maps.prob_foreground, outside)
            eps = w.probability_epsilon
            learned = -w.boundary*np.log(np.clip(pb, eps, 1))
            learned -= .5*w.foreground_transition*(np.log(np.clip(fi, eps, 1))+np.log(np.clip(1-fo, eps, 1)))
            fused = unary.copy()
            if w.classic_image != 1:
                if stage == 0:
                    geometry = np.broadcast_to(.06*((radii-(radius+.7*scale))/(1.5*scale))**2, unary.shape).copy()
                else:
                    geometry = np.broadcast_to(.045*((radii-(radius+.55*scale))/(1.6*scale))**2, unary.shape).copy()
                    geometry[radii[None, :] > self.caps(i, self.u)[:, None]-.03*scale] += 1e6
                fused += (w.classic_image-1)*(unary-geometry)
            fused += w.neural*learned
            if not np.isfinite(fused).all():
                raise ValueError("Learned image-cost weights overflowed finite Classic DP costs")
            self.bridge_trace.append(dict(stage=stage, radial_grid=radii.copy(),
                boundary_probability=pb, foreground_inside=fi, foreground_outside=fo,
                classic_unary=unary.copy(), learned_image_cost=learned, fused_unary=fused.copy(),
                geometryAndForbiddenCostsRetained=True))
            return super()._dp(fused)
    return LearnedJoint


def frozen_fitting_arm(backend: ClassicBackend, frozen_observations: list[dict], rgb,
                       confidence, parameters: dict, *, probability_bundle=None,
                       weights=CostWeights(), observed_foreground=None,
                       notify=None, round_no=1):
    """A/C through the COMPLETE frozen fitting stage, with honest hook coverage.

    Unlike hybrid.fixed_center_abc's small Joint-kernel experiment, this keeps
    Classic's Adaptive/Native branches, original-source evidence decisions,
    source reviews, graph reconciliation, failure rollback and final authority.
    It does not call center discovery; inputs are the same frozen observations.
    Only this privately imported module's Joint symbol is bound to a subclass.
    Existing installed/production module objects are restored and unmodified.

    Network evidence is only used where the existing engine actually calls
    Joint.fit. Native/source branches that never call Joint are NOT reported as
    neural improvements. Existing photometric acceptance remains an explicit
    baseline policy, not a permanent definition of learned boundary truth.
    """
    import copy
    source_hash = pixel_sha256(rgb)
    original_sites = [(str(c["instanceId"]), np.asarray(c["seed"], float).copy()) for c in frozen_observations]
    if len({key for key, _ in original_sites}) != len(original_sites):
        raise ValueError("Frozen observations require unique stable instance IDs")
    maps = ProbabilityMaps.validated(probability_bundle, rgb) if probability_bundle is not None else None
    if maps is not None:
        backend.validate_model_compatibility(maps)
    coverage = []
    with _temporary_classic_imports(backend.source_directory):
        flow = importlib.import_module("fitting_flow")
        pipeline = importlib.import_module("pipeline")
        p = pipeline.parameters(parameters)
        if maps is not None:
            Learned = learned_joint_class(flow.JointDarkRingTracer)
            class BoundJoint(Learned):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    self.probability_maps = maps
                    self.cost_weights = weights
                    self.bridge_trace = []

                def fit(self, i, trace=False):
                    fitted = super().fit(i, trace=trace)
                    coverage.append(dict(siteIndex=int(self.ids[i]), frozenCenter=self.centers[i].tolist(),
                        sampleScale=self.sample_scale, dpCalls=self._bridge_dp_calls,
                        learnedImageCostApplied=bool(weights.neural != 0),
                        geometryAndPhotometricAcceptancePolicy="unchanged_frozen_classic"))
                    return fitted
            flow.JointDarkRingTracer = BoundJoint
        inputs = copy.deepcopy(frozen_observations)
        progress = notify if notify is not None else (lambda *args: None)
        accepted, meta = flow._fit_round(inputs, rgb, confidence, p, progress, int(round_no),
             reference_count=sum(c.get("kind") != "internal" for c in inputs),
             observed_foreground=observed_foreground)
        mask, labels, mapping, raster = flow.rasterize_instances(accepted, rgb.shape[1], rgb.shape[0], p["analysisRasterScale"])
    after_sites = {str(c["instanceId"]): np.asarray(c["seed"]) for c in accepted}
    for key, point in original_sites:
        if key in after_sites and not np.array_equal(after_sites[key], point):
            raise RuntimeError("Fixed fitting stage moved a frozen center")
    if pixel_sha256(rgb) != source_hash:
        raise RuntimeError("Fixed fitting stage mutated original source RGB")
    if not raster["passed"]:
        raise RuntimeError("Frozen fitting raster contract failed")
    backend.assert_unchanged()
    return dict(accepted=accepted, metadata=meta, accepted_contour_mask=mask,
        instance_labels=labels, label_to_instance=mapping, rasterAudit=raster,
        mode="hybrid_frozen_fitting_stage" if maps is not None else "classic_frozen_fitting_stage",
        neuralJointCoverage=coverage, fixedInitialReferenceCount=len(original_sites),
        fixedCentersMoved=False, originalRGBSHA256=source_hash,
        classicSourceManifest=backend.manifest, parameters=p,
        costWeights=asdict(weights), learnedImageCostEnabled=bool(maps is not None and weights.neural != 0),
        model_info=maps.model_info if maps is not None else None,
        scope="Complete frozen fitting stage; fixed input centers, no center detection or new recovery windows")


def archive_classic_probe(path: str | Path):
    """Close the prior short investigation without claiming a Classic repair."""
    directory = Path(path)
    entry = dict(status="archived_on_neural_transition", scientificSourceChanged=False,
                 completeSceneRerun=False, physicalRepairEstablished=False,
                 scope="Original-source pair measurements only; not the original full pregraph.",
                 newMainline="imprint_ml: trained multi-head U-Net and fixed-center A/B/C")
    (directory / "TRANSITION_ARCHIVE.json").write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
