"""A nine-convolution role classifier with an auditable, identity-preserving start.

This model predicts Jet/Drain only. It does not confirm existence, geometry or
defects. Transfer is not supervised training and is never reported as an accuracy
improvement. Run as python -m imprint_ml.residual_classifier --help.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import math
import os
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

SOURCE_ARCH = "imprint-instance-rgb-cnn-16-32-64-center-context-v2"
ARCHITECTURE = "imprint-instance-rgb-res9-16-32-64-center-context-v1"
MODEL_ID = "jet-drain-res9-transfer"
CONTRACT = "imprint-physical-role-v1"
INPUT = "RGB float32 CHW uint8/255"
CLASSES = ("Jet", "Drain")
THRESHOLDS = {"confidence": 0.8, "margin": 0.2}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                    allow_nan=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


class ResidualBlock(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, 3, padding=1)
        self.conv2 = nn.Conv2d(channels, channels, 3, padding=1)
        nn.init.zeros_(self.conv2.weight)
        nn.init.zeros_(self.conv2.bias)

    def forward(self, x):
        return torch.relu(x + self.conv2(torch.relu(self.conv1(x))))


class ResidualRoleClassifier(nn.Module):
    architecture = ARCHITECTURE

    def __init__(self):
        super().__init__()
        self.stems = nn.ModuleList([
            nn.Conv2d(3, 16, 5, stride=2, padding=2),
            nn.Conv2d(16, 32, 3, stride=2, padding=1),
            nn.Conv2d(32, 64, 3, stride=2, padding=1),
        ])
        self.residuals = nn.ModuleList([ResidualBlock(c) for c in (16, 32, 64)])
        self.output = nn.Linear(128, 2)

    def feature_map(self, rgb):
        z = rgb
        for stem, residual in zip(self.stems, self.residuals):
            z = residual(torch.relu(stem(z)))
        return z

    @staticmethod
    def pooled(z):
        context = z.mean(dim=(2, 3), keepdim=True)
        center = z[:, :, 3:9, 3:9].mean(dim=(2, 3), keepdim=True)
        return context, center, torch.cat([context.flatten(1), center.flatten(1)], 1)

    def forward(self, rgb):
        _, _, features = self.pooled(self.feature_map(rgb))
        return self.output(features)


class SourceRoleClassifier(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 16, 5, stride=2, padding=2), nn.ReLU(),
            nn.Conv2d(16, 32, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(32, 64, 3, stride=2, padding=1), nn.ReLU())
        self.output = nn.Linear(128, 2)

    def forward(self, rgb):
        _, _, features = ResidualRoleClassifier.pooled(self.features(rgb))
        return self.output(features)


class ExplanationWrapper(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, rgb):
        z, trace = rgb, []
        for stem, residual in zip(self.model.stems, self.model.residuals):
            conv = stem(z)
            z = torch.relu(conv)
            trace.extend((conv, z))
            skip = z
            conv = residual.conv1(z)
            z = torch.relu(conv)
            trace.extend((conv, z))
            conv = residual.conv2(z)
            z = torch.relu(skip + conv)
            trace.extend((conv, z))
        context, center, features = self.model.pooled(z)
        return (self.model.output(features), *trace, z, context, center, features)


def explanation_layers(training_state="weight_transfer_only"):
    layers = []
    for stage, (channels, side) in enumerate(zip((16, 32, 64), (48, 24, 12))):
        for offset in range(3):
            number = stage * 3 + offset + 1
            layers.append({
                "layer": number, "stage": stage + 1,
                "shape": [1, channels, side, side],
                "convolution": f"conv_{number:02d}",
                "activation": f"activation_{number:02d}",
                "kernel": 5 if number == 1 else 3,
                "stride": 2 if offset == 0 else 1,
                "padding": 2 if number == 1 else 1,
                "activation_semantics": "relu_after_residual_add" if offset == 2 else "relu",
                "residual_branch": offset != 0,
                "learning_state": ("source_trained" if offset == 0 else "identity_initialized_untrained")
                if training_state == "weight_transfer_only" else "finetuned",
            })
    return layers


def read_checkpoint(path):
    raw = Path(path).read_bytes()
    state = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
    if (state.get("architecture") not in (SOURCE_ARCH, ARCHITECTURE)
            or state.get("label_contract") != CONTRACT
            or state.get("class_names") != list(CLASSES)
            or state.get("input_normalization") != INPUT
            or state.get("crop_size") != 96 or state.get("context_scale") != 2.5):
        raise ValueError("Checkpoint input, role or architecture contract mismatch")
    if (state.get("training_policy") not in ("verified_supervision", "pseudo_diagnostic")
            or not state.get("dataset_sha256")
            or any(state.get("class_counts", {}).get(c, 0) < 1 for c in CLASSES)
            or state.get("training_scope") == "synthetic_contract_only"):
        raise ValueError("Checkpoint needs real-data training provenance for both roles")
    if state.get("architecture") == SOURCE_ARCH:
        if type(state.get("trainedSteps")) is not int or state["trainedSteps"] < 1:
            raise ValueError("Source classifier must contain genuinely trained weights")
        model = SourceRoleClassifier()
    else:
        if state.get("training_state") not in ("weight_transfer_only", "supervised_finetuned", "pseudo_finetuned"):
            raise ValueError("Residual checkpoint needs explicit training state")
        if (type(state.get("optimizer_updates_this_architecture")) is not int
                or state["optimizer_updates_this_architecture"] < 0
                or state.get("trainedSteps") != state["optimizer_updates_this_architecture"]):
            raise ValueError("Residual cumulative training counters disagree")
        if state.get("training_state") == "weight_transfer_only" and state.get("optimizer_updates_this_architecture") != 0:
            raise ValueError("Transfer must not claim optimizer updates")
        if state.get("training_state") == "weight_transfer_only":
            if (state.get("trainedSteps") != 0 or state.get("source_training_steps", 0) < 1
                    or len(state.get("source_checkpoint_sha256", "")) != 64):
                raise ValueError("Transfer needs an explicit genuinely trained source")
            if any(bool(torch.count_nonzero(v)) for k, v in state["model"].items()
                   if k.startswith("residuals.") and ".conv2." in k):
                raise ValueError("An untrained identity transfer must keep residual outputs zero")
        elif (state.get("optimizer_updates_this_architecture", 0) < 1
              or state.get("trainedSteps", 0) < 1):
            raise ValueError("A fine-tuned checkpoint must record actual optimizer updates")
        model = ResidualRoleClassifier()
    model.load_state_dict(state["model"], strict=True)
    model.eval()
    state = dict(state, _loaded_checkpoint_sha256=hashlib.sha256(raw).hexdigest())
    return model, state


def transfer_weights(source, source_state, seed=20261217):
    if not isinstance(source, SourceRoleClassifier):
        raise ValueError("Transfer requires the published three-convolution center-context model")
    torch.manual_seed(seed)
    model = ResidualRoleClassifier()
    with torch.no_grad():
        for target, index in zip(model.stems, (0, 2, 4)):
            target.load_state_dict(source.features[index].state_dict())
        model.output.load_state_dict(source.output.state_dict())
    inherited = {key: copy.deepcopy(source_state.get(key)) for key in (
        "dataset_sha256", "class_counts", "panel_splits", "training_policy")}
    state = {
        **inherited, "architecture": ARCHITECTURE, "label_contract": CONTRACT,
        "class_names": list(CLASSES), "input_normalization": INPUT,
        "crop_size": 96, "context_scale": 2.5, "model": model.state_dict(),
        "trainedSteps": 0, "optimizer_updates_this_architecture": 0,
        "training_state": "weight_transfer_only",
        "training_scope": "Function-preserving expansion of trained source weights; no new supervised updates",
        "source_training_steps": source_state["trainedSteps"],
        "source_checkpoint_sha256": source_state["_loaded_checkpoint_sha256"],
        "source_architecture": SOURCE_ARCH,
        "source_training_panel_ids": sorted(source_state.get("panel_splits", {})),
        "initialization": {"kind": "function_preserving_residual_expansion",
                           "seed": seed, "new_residual_last_convolution": "zeros"},
        "unknown_semantics": "abstain_not_background",
        "independent_accuracy": None,
    }
    model.eval()
    return model, state


def parity_inputs(photo=None, seed=20261217):
    rng = np.random.default_rng(seed)
    values = [("zeros", np.zeros((1, 3, 96, 96), np.float32)),
              ("ones", np.ones((1, 3, 96, 96), np.float32)),
              ("random", rng.random((1, 3, 96, 96), dtype=np.float32))]
    if photo:
        from PIL import Image, ImageOps
        with Image.open(photo) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        width, height = image.size
        for i, (fx, fy, extent) in enumerate(((.3, .3, 48), (.45, .5, 60), (.7, .8, 80), (.8, .3, 48))):
            x, y = round(width * fx), round(height * fy)
            crop = image.crop((x-extent//2, y-extent//2, x+extent//2, y+extent//2))
            crop = crop.resize((96, 96), Image.Resampling.BILINEAR)
            array = np.asarray(crop).transpose(2, 0, 1).astype(np.float32)[None] / 255
            values.append((f"private_photo_crop_{i+1}", array))
    return values


def _save_checkpoint(path, state):
    public = {k: v for k, v in state.items() if not k.startswith("_")}
    torch.save(public, path)


def export_package(model, state, directory, model_id=MODEL_ID, inputs=None):
    import onnx
    import onnxruntime as ort

    if state.get("training_scope") == "synthetic_contract_only":
        raise ValueError("Synthetic contract weights cannot be published as a real-image model")

    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    inputs = inputs or parity_inputs()
    model.eval()
    _save_checkpoint(out / "inference.pt", state)
    x = torch.from_numpy(inputs[0][1])
    outputs = ["role_logits"]
    for layer in explanation_layers():
        outputs.extend((layer["convolution"], layer["activation"]))
    outputs += ["feature_map", "context_mean", "center_mean", "features128"]
    for filename, module, names in (("weights.onnx", model, ["role_logits"]),
                                    ("explain.onnx", ExplanationWrapper(model), outputs)):
        torch.onnx.export(module, x, str(out / filename), input_names=["rgb"],
                          output_names=names, opset_version=18, dynamo=False,
                          do_constant_folding=False, external_data=False)
        graph = onnx.load(str(out / filename))
        graph.doc_string = ""
        del graph.metadata_props[:]
        graph.graph.doc_string = ""
        for node in graph.graph.node:
            node.doc_string = ""
        for initializer in graph.graph.initializer:
            initializer.doc_string = ""
        onnx.checker.check_model(graph)
        if sum(n.op_type == "Conv" for n in graph.graph.node) != 9:
            raise ValueError("Export did not preserve all nine convolutions")
        onnx.save(graph, str(out / filename))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    sessions = [ort.InferenceSession(str(out / f), sess_options=options,
                                    providers=["CPUExecutionProvider"])
                for f in ("weights.onnx", "explain.onnx")]
    checks = []
    with torch.inference_mode():
        for name, tensor in inputs:
            expected = model(torch.from_numpy(tensor)).numpy()
            actual = sessions[0].run(None, {"rgb": tensor})[0]
            trace = dict(zip(outputs, sessions[1].run(None, {"rgb": tensor})))
            features = trace["feature_map"]
            reconstructed = np.concatenate((features.mean((2, 3)),
                                            features[:, :, 3:9, 3:9].mean((2, 3))), 1)
            logits = reconstructed @ model.output.weight.detach().numpy().T + model.output.bias.detach().numpy()
            errors = {"onnx_vs_torch_max_abs": float(np.max(np.abs(actual-expected))),
                      "explain_vs_weights_max_abs": float(np.max(np.abs(trace["role_logits"]-actual))),
                      "feature_reconstruction_max_abs": float(np.max(np.abs(logits-actual)))}
            checks.append({"case": name, **errors, "passed": max(errors.values()) <= 1e-5})
    if not all(c["passed"] for c in checks):
        raise ValueError("ONNX or explanation numerical parity failed")
    weights_sha = sha256(out / "weights.onnx")
    checkpoint_sha = sha256(out / "inference.pt")
    parameters = sum(p.numel() for p in model.parameters())
    manifest = {
        "schema_version": "imprint-jet-drain-public-model-v1", "model_id": model_id,
        "weights": "weights.onnx", "onnx_sha256": weights_sha,
        "onnx_bytes": (out / "weights.onnx").stat().st_size,
        "checkpoint_sha256": checkpoint_sha, "architecture": ARCHITECTURE,
        "parameters": parameters, "convolution_layers": 9, "opset": 18,
        "input_name": "rgb", "input_shape": [1, 3, 96, 96], "input_dtype": "float32",
        "input_normalization": "uint8 RGB /255", "input_layout": "NCHW",
        "output_name": "role_logits", "output_shape": [1, 2], "class_names": list(CLASSES),
        "output_transform": "stable softmax over the two role logits",
        "crop_size": 96, "context_scale": 2.5, "thresholds": THRESHOLDS,
        "unknown_semantics": "abstain; not a third logit or background class",
        "probabilities_calibrated": False,
        "training_policy": state.get("training_policy", "verified_supervision"),
        "training_scope": state["training_scope"], "training_state": state["training_state"],
        "optimizer_updates_this_architecture": state["optimizer_updates_this_architecture"],
        "source_training_steps": state.get("source_training_steps", 0),
        "source_checkpoint_sha256": state.get("source_checkpoint_sha256"),
        "independent_accuracy": None, "requires_review": True,
        "no_existence_or_geometry_authority": True,
        "prediction_contract": "Class suggestion only; preserve user-confirmed classes and all geometry",
        "public_checkpoint": "inference.pt", "model_card": "model-card.json",
        "runtime": {"name": "onnxruntime-web", "browser_runtime_version": "1.31.1",
                    "execution_provider": "wasm", "num_threads": 1},
    }
    explain = {
        "schema_version": "imprint-cnn-explanation-model-v1", "model_id": model_id,
        "base_model_sha256": weights_sha, "checkpoint_sha256": checkpoint_sha,
        "architecture": ARCHITECTURE, "training_state": state["training_state"],
        "optimizer_updates_this_architecture": state["optimizer_updates_this_architecture"],
        "source_training_steps": state.get("source_training_steps", 0),
        "weights": "explain.onnx", "onnx_sha256": sha256(out / "explain.onnx"),
        "onnx_bytes": (out / "explain.onnx").stat().st_size,
        "input_name": "rgb", "input_shape": [1, 3, 96, 96], "output_name": "role_logits",
        "layers": explanation_layers(state["training_state"]), "feature_tensor_output": "feature_map",
        "feature_tensor_shape": [1, 64, 12, 12], "context_output": "context_mean",
        "center_output": "center_mean", "feature_output": "features128",
        "center_slice": [3, 9, 3, 9],
        "linear_weights": model.output.weight.detach().numpy().tolist(),
        "linear_bias": model.output.bias.detach().numpy().tolist(),
        "class_names": list(CLASSES), "thresholds": THRESHOLDS,
        "runtime_version": "1.31.1", "probabilities_calibrated": False,
        "independent_accuracy": None, "explanation_only": True,
        "graph_operators_and_initializers_unchanged": True,
    }
    card = {
        "schema_version": "panel-lite-public-jd-model-card-v2", "model_id": model_id,
        "architecture": ARCHITECTURE, "parameters": parameters, "convolution_layers": 9,
        "trainable_weight_layers": 10, "input": "Original upright RGB, 96 x 96, RGB /255",
        "training_state": state["training_state"],
        "optimizer_updates_this_architecture": state["optimizer_updates_this_architecture"],
        "source_training_steps": state.get("source_training_steps", 0),
        "source_architecture": state.get("source_architecture", SOURCE_ARCH),
        "source_checkpoint_sha256": state.get("source_checkpoint_sha256"),
        "initialization": state.get("initialization"),
        "source_class_counts": state.get("class_counts"),
        "independent_accuracy": None, "scores_calibrated": False,
        "improvement_claim": None,
        "status": "Experimental candidate. Expanded capacity; no new-photo accuracy established.",
        "scope": "J/D role only; never presence, full outer boundary, area or defect truth",
        "private_images_and_annotations_published": False,
        "checkpoint_sha256": checkpoint_sha, "onnx_sha256": weights_sha,
        "explanation_sha256": explain["onnx_sha256"],
        "theoretical_max_local_receptive_field_pixels": 73,
        "initial_effective_source_receptive_field_pixels": 17 if state["training_state"] == "weight_transfer_only" else None,
        "receptive_field_note": "The additional residual paths are initially zero; a larger theoretical field is capacity, not learned improvement.",
    }
    report = {"checks": checks, "tolerance": 1e-5, "parameters": parameters,
              "onnx_conv_count": 9, "independent_accuracy": None,
              "contains_private_images": False, "torch_version": torch.__version__,
              "onnxruntime_version": ort.__version__, "onnx_sha256": weights_sha}
    write_json(out / "manifest.json", manifest)
    write_json(out / "explain-manifest.json", explain)
    write_json(out / "model-card.json", card)
    write_json(out / "export-report.json", report)
    return report


def transfer(args):
    torch.set_num_threads(args.threads)
    source, original = read_checkpoint(args.source_checkpoint)
    model, state = transfer_weights(source, original, args.seed)
    inputs = parity_inputs(args.photo, args.seed)
    checks = []
    with torch.inference_mode():
        for name, x in inputs:
            a = source(torch.from_numpy(x)).numpy()
            b = model(torch.from_numpy(x)).numpy()
            error = float(np.max(np.abs(a-b)))
            checks.append({"case": name, "max_abs_logit_difference": error,
                           "same_argmax": bool(np.array_equal(a.argmax(1), b.argmax(1))),
                           "passed": error <= 1e-6})
    if not all(c["passed"] for c in checks):
        raise ValueError("Function-preserving transfer failed")
    report = export_package(model, state, args.output, args.model_id, inputs)
    result = {"kind": "function_preserving_weight_transfer", "new_optimizer_updates": 0,
              "source_training_steps": original["trainedSteps"], "parity": checks,
              "onnx_checks": report["checks"], "improved_accuracy_proven": False,
              "source_checkpoint_sha256": original["_loaded_checkpoint_sha256"],
              "new_checkpoint_sha256": sha256(Path(args.output)/"inference.pt")}
    write_json(Path(args.output) / "transfer-report.json", result)
    return result


def load_dataset(path, allow_pseudo=False):
    from .classification import load_class_sample
    from .data.classification_dataset import SCHEMA

    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data.get("schema_version") != SCHEMA or data.get("class_names") != list(CLASSES)
            or data.get("input_normalization") != INPUT or data.get("crop_size") != 96
            or data.get("context_scale") != 2.5):
        raise ValueError("Prepared classifier dataset must use the published input contract")
    policy = data.get("policy")
    if data.get("training_scope") == "synthetic_contract_only":
        raise ValueError("Production training does not accept synthetic contract fixtures")
    if policy not in ("verified_supervision", "pseudo_diagnostic") or policy != data.get("training_policy"):
        raise ValueError("Unknown dataset policy")
    if policy == "pseudo_diagnostic" and not allow_pseudo:
        raise ValueError("Pseudo-label training requires --allow-pseudo and stays diagnostic")
    groups, seen, partitions = {}, set(), {k: [] for k in ("train", "validation", "test")}
    for record in data.get("samples", []):
        split = record.get("split")
        if split not in ("train", "development", "validation", "test"):
            raise ValueError("Every sample needs an explicit split")
        split = "train" if split == "development" else split
        panel = record.get("panel_id")
        if not panel or panel in groups and groups[panel] != split:
            raise ValueError("Physical panel crosses dataset partitions")
        groups[panel] = split
        key = (record.get("photo_id"), record.get("instance_id"))
        if key in seen:
            raise ValueError("Duplicate instance label; prepare latest human-precedence labels first")
        seen.add(key)
        image, target, meta = load_class_sample(path.parent, record, policy)
        if image.shape != (3, 96, 96):
            raise ValueError("Classifier crop shape mismatch")
        human = meta["provenance"]["source"] in ("human_verified", "user_accepted")
        if split != "train" and not human:
            raise ValueError("Validation/test references must be human-confirmed")
        partitions[split].append((image, target, meta, record, 1.0 if human else 0.25))
    return path, data, partitions, groups


def metrics(model, samples):
    confusion = np.zeros((2, 2), np.int64)
    accepted_confusion = np.zeros((2, 2), np.int64)
    loss_sum, abstentions = 0.0, 0
    model.eval()
    with torch.inference_mode():
        for image, label, *_ in samples:
            logits = model(torch.from_numpy(image[None]))
            loss_sum += float(nn.functional.cross_entropy(logits, torch.tensor([label])))
            p = torch.softmax(logits, 1).numpy()[0]
            prediction = int(p.argmax())
            confusion[label, prediction] += 1
            if p.max() >= THRESHOLDS["confidence"] and abs(float(p[0]-p[1])) >= THRESHOLDS["margin"]:
                accepted_confusion[label, prediction] += 1
            else:
                abstentions += 1
    classes = {}
    for i, name in enumerate(CLASSES):
        tp, support, predicted = int(confusion[i, i]), int(confusion[i].sum()), int(confusion[:, i].sum())
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        classes[name] = {"support": support, "precision_argmax": precision,
                         "recall_argmax": recall,
                         "f1_argmax": 2*precision*recall/(precision+recall) if precision+recall else 0.0}
    accepted = int(accepted_confusion.sum())
    return {"samples": len(samples), "mean_cross_entropy": loss_sum/max(1, len(samples)),
            "confusion_argmax": confusion.tolist(), "class_metrics": classes,
            "macro_f1_argmax": float(np.mean([v["f1_argmax"] for v in classes.values()])),
            "abstentions": abstentions, "abstention_rate": abstentions/max(1, len(samples)),
            "accepted_confusion": accepted_confusion.tolist(),
            "accepted_accuracy": float(np.trace(accepted_confusion))/accepted if accepted else None,
            "prediction_source": "raw_model_before_manual_overrides", "scores_calibrated": False}


def assert_holdout_disjoint(state, groups):
    inherited = set(state.get("source_training_panel_ids", [])) | {
        k for k, v in state.get("panel_splits", {}).items() if v in ("train", "development")}
    overlap = sorted(p for p, s in groups.items() if s != "train" and p in inherited)
    if overlap:
        raise ValueError("Holdout panel was used by the source model: " + ", ".join(overlap))
    selection = set(state.get("validation_selection_panel_ids", []))
    reused = sorted(p for p, split in groups.items() if split == "test" and p in selection)
    if reused:
        raise ValueError("Final test panel was previously used for model selection: " + ", ".join(reused))


class BalancedSampler:
    def __init__(self, samples, rng):
        self.rng = rng
        self.by_class = [np.array([i for i, s in enumerate(samples) if s[1] == c]) for c in (0, 1)]
        if any(not len(v) for v in self.by_class):
            raise ValueError("Training requires Jet and Drain labels")
        self.queues = [[], []]

    def batch(self, size):
        chosen = []
        for c in (0, 1):
            for _ in range(size//2):
                if not self.queues[c]:
                    self.queues[c] = self.rng.permutation(self.by_class[c]).tolist()
                chosen.append(self.queues[c].pop())
        self.rng.shuffle(chosen)
        return chosen


def augmented(image, rng):
    x = np.rot90(image, int(rng.integers(4)), axes=(1, 2))
    if rng.random() < .5:
        x = x[:, :, ::-1]
    if rng.random() < .5:
        x = x[:, ::-1, :]
    brightness, contrast = rng.uniform(.85, 1.15), rng.uniform(.9, 1.1)
    x = (x-x.mean((1, 2), keepdims=True))*contrast + x.mean((1, 2), keepdims=True)
    return np.ascontiguousarray(np.clip(x*brightness, 0, 1), dtype=np.float32)


def train(args):
    if (not 1 <= args.steps <= 100000 or not 2 <= args.batch_size <= 64
            or args.batch_size % 2 or args.eval_every < 1 or args.patience < 1
            or not 1 <= args.threads <= 32 or not math.isfinite(args.learning_rate)
            or args.learning_rate <= 0):
        raise ValueError("Valid positive training bounds and an even batch size are required")
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    path, data, partitions, groups = load_dataset(args.dataset, args.allow_pseudo)
    model, state = read_checkpoint(args.init_checkpoint)
    if state["architecture"] == SOURCE_ARCH:
        model, state = transfer_weights(model, state, args.seed)
    assert_holdout_disjoint(state, groups)
    out = Path(args.run_dir)
    out.mkdir(parents=True, exist_ok=False)
    samples, validation = partitions["train"], partitions["validation"]
    sampler = BalancedSampler(samples, rng)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, weight_decay=1e-4)
    coverage = np.zeros(len(samples), np.int64)
    initial_validation = metrics(model, validation) if validation else None
    best_loss, stale, best_state, best_step, log = math.inf, 0, None, None, []
    initial_updates = state.get("optimizer_updates_this_architecture", 0)
    start = time.perf_counter()
    with (out/"training.jsonl").open("w", encoding="utf-8") as handle:
        for step in range(1, args.steps+1):
            model.train()
            ids = sampler.batch(args.batch_size)
            np.add.at(coverage, ids, 1)
            images = [augmented(samples[i][0], rng) if not args.no_augmentation else samples[i][0] for i in ids]
            x = torch.from_numpy(np.stack(images))
            labels = torch.tensor([samples[i][1] for i in ids])
            weights = torch.tensor([samples[i][4] for i in ids], dtype=torch.float32)
            optimizer.zero_grad(set_to_none=True)
            per_sample = nn.functional.cross_entropy(model(x), labels, reduction="none")
            loss = (per_sample*weights).sum()/weights.sum()
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite training loss")
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 5)
            optimizer.step()
            row = {"step": step, "loss": float(loss.detach())}
            if validation and (step % args.eval_every == 0 or step == args.steps):
                row["validation"] = metrics(model, validation)
                score = row["validation"]["mean_cross_entropy"]
                if score < best_loss-1e-5:
                    best_loss, stale = score, 0
                    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                    best_step = step
                else:
                    stale += 1
            handle.write(json.dumps(row, allow_nan=False)+"\n")
            handle.flush()
            log.append(row)
            if step == 1 or step % args.eval_every == 0:
                print(json.dumps(row), flush=True)
            if validation and stale >= args.patience:
                break
    completed = len(log)
    if best_state is not None:
        model.load_state_dict(best_state)
    selected_step = best_step or completed
    state = {**state, "model": model.state_dict(), "trainedSteps": initial_updates+selected_step,
             "optimizer_updates_this_architecture": initial_updates+selected_step,
             "optimizer_updates_executed_this_run": completed,
             "selected_optimizer_step_this_run": selected_step,
             "training_state": "pseudo_finetuned" if data["policy"] == "pseudo_diagnostic" else "supervised_finetuned",
             "training_scope": "Grouped classification finetuning; segmentation/existence are separate tasks",
             "dataset_sha256": sha256(path), "training_policy": data["policy"],
             "panel_splits": groups,
             "class_counts": {c: sum(s[1] == i for s in samples) for i, c in enumerate(CLASSES)},
             "source_training_panel_ids": sorted(set(state.get("source_training_panel_ids", [])) |
                                                  {p for p, split in groups.items() if split == "train"}),
             "validation_selection_panel_ids": sorted(set(state.get("validation_selection_panel_ids", [])) |
                                                      {p for p, split in groups.items() if split == "validation"})}
    _save_checkpoint(out/"inference.pt", state)
    final_validation = metrics(model, validation) if validation else None
    report = {
        "architecture": ARCHITECTURE, "training_state": state["training_state"],
        "steps_completed": completed, "dataset_sha256": sha256(path),
        "selected_optimizer_step_this_run": selected_step,
        "initial_validation": initial_validation, "final_validation": final_validation,
        "validation_scope": "held-out declared physical panel IDs" if validation else "unavailable",
        "test_samples_not_used_for_training_or_selection": len(partitions["test"]),
        "unique_gradient_samples": int((coverage > 0).sum()), "training_samples": len(samples),
        "minimum_exposures": int(coverage.min()), "maximum_exposures": int(coverage.max()),
        "sampler": "equal Jet/Drain; shuffled class queues without replacement until exhausted",
        "pseudo_loss_weight": .25, "human_loss_weight": 1.0,
        "augmentation": "none" if args.no_augmentation else "90 degree rotations, flips, brightness0.85..1.15, contrast0.9..1.1",
        "first_loss": log[0]["loss"], "last_loss": log[-1]["loss"],
        "elapsed_seconds": time.perf_counter()-start, "auto_promotion": False,
        "checkpoint_sha256": sha256(out/"inference.pt"),
    }
    write_json(out/"training-report.json", report)
    write_json(out/"training-config.json", {k: v for k, v in vars(args).items() if k != "operation"})
    return report


def evaluate(args):
    torch.set_num_threads(args.threads)
    _, _, partitions, groups = load_dataset(args.dataset, args.allow_pseudo)
    candidate, state = read_checkpoint(args.checkpoint)
    assert_holdout_disjoint(state, groups)
    if not partitions[args.split]:
        raise ValueError("Requested held-out split is empty")
    result = {"split": args.split, "candidate": metrics(candidate, partitions[args.split]),
              "scope": "raw predictions on declared held-out physical panels",
              "checkpoint_sha256": state["_loaded_checkpoint_sha256"]}
    if args.baseline:
        baseline, old = read_checkpoint(args.baseline)
        assert_holdout_disjoint(old, groups)
        result["baseline"] = metrics(baseline, partitions[args.split])
        result["baseline_checkpoint_sha256"] = old["_loaded_checkpoint_sha256"]
    write_json(args.output, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    q = sub.add_parser("transfer", help="Expand the trained source without changing predictions")
    q.add_argument("--source-checkpoint", required=True)
    q.add_argument("--output", required=True)
    q.add_argument("--model-id", default=MODEL_ID)
    q.add_argument("--photo", help="Optional private photograph for numerical parity only; never copied")
    q.add_argument("--seed", type=int, default=20261217)
    q.add_argument("--threads", type=int, default=2)
    q = sub.add_parser("train", help="Fine-tune from reviewed, prepared role labels")
    q.add_argument("--dataset", required=True)
    q.add_argument("--init-checkpoint", required=True)
    q.add_argument("--run-dir", required=True)
    q.add_argument("--steps", type=int, default=1000)
    q.add_argument("--batch-size", type=int, default=32)
    q.add_argument("--learning-rate", type=float, default=.0003)
    q.add_argument("--eval-every", type=int, default=100)
    q.add_argument("--patience", type=int, default=5)
    q.add_argument("--seed", type=int, default=20261217)
    q.add_argument("--threads", type=int, default=2)
    q.add_argument("--allow-pseudo", action="store_true")
    q.add_argument("--no-augmentation", action="store_true")
    q = sub.add_parser("evaluate", help="Compare raw predictions on a held-out panel split")
    q.add_argument("--dataset", required=True)
    q.add_argument("--checkpoint", required=True)
    q.add_argument("--baseline")
    q.add_argument("--split", choices=("validation", "test"), default="test")
    q.add_argument("--output", required=True)
    q.add_argument("--threads", type=int, default=2)
    q.add_argument("--allow-pseudo", action="store_true")
    q = sub.add_parser("export", help="Export an explicitly identified candidate; no auto-promotion")
    q.add_argument("--checkpoint", required=True)
    q.add_argument("--output", required=True)
    q.add_argument("--model-id", required=True)
    q.add_argument("--photo")
    q.add_argument("--threads", type=int, default=2)
    args = parser.parse_args(argv)
    if args.operation == "transfer":
        result = transfer(args)
    elif args.operation == "train":
        result = train(args)
    elif args.operation == "evaluate":
        result = evaluate(args)
    else:
        torch.set_num_threads(args.threads)
        model, state = read_checkpoint(args.checkpoint)
        if not isinstance(model, ResidualRoleClassifier):
            raise ValueError("Use transfer before exporting the residual architecture")
        result = export_package(model, state, args.output, args.model_id, parity_inputs(args.photo))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return result


if __name__ == "__main__":
    main()
