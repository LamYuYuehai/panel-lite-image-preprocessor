"""Reproducible residual-classifier contract regression; no private photographs.

Only the data-reader boundary is replaced with explicit synthetic fixtures.
The real model, initialization, losses, optimizer, checkpoint loader and resume
path run unchanged. Synthetic weights are temporary and cannot be published by
the production residual loader. These checks do not measure image accuracy.

Example (adjust repository paths):
  python tests/test_res9_training.py --training-root tools/preprocessor/training \
    --source-checkpoint tools/preprocessor/models/jet-drain-manual2000/inference.pt \
    --candidate-checkpoint tools/preprocessor/models/jet-drain-res9-transfer/inference.pt \
    --onnx-directory tools/preprocessor/models/jet-drain-res9-transfer \
    --output validation/res9_training_regression.json
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata
import json
import platform
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rejected(call, label):
    try:
        call()
    except ValueError:
        return
    raise AssertionError(label + " was not rejected")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-root", required=True,
                        help="Directory containing the complete imprint_ml package")
    parser.add_argument("--source-checkpoint", required=True)
    parser.add_argument("--candidate-checkpoint", required=True)
    parser.add_argument("--onnx-directory")
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(Path(args.training_root).resolve()))
    from imprint_ml import classification as legacy
    from imprint_ml import residual_classifier as residual

    torch.set_num_threads(2)
    torch.manual_seed(20261217)
    source_path, candidate_path = map(Path, (args.source_checkpoint, args.candidate_checkpoint))
    before = {"source": digest(source_path), "candidate": digest(candidate_path)}
    source, source_state = legacy.load_classifier(source_path)
    candidate, candidate_state = legacy.load_classifier(candidate_path)
    assert candidate_state["training_state"] == "weight_transfer_only"
    assert candidate_state["trainedSteps"] == candidate_state["optimizer_updates_this_architecture"] == 0
    assert candidate_state["source_training_steps"] == source_state["trainedSteps"]
    assert candidate_state["source_checkpoint_sha256"] == before["source"]
    assert sum(isinstance(m, torch.nn.Conv2d) for m in candidate.modules()) == 9
    assert sum(p.numel() for p in candidate.parameters()) == 121602

    tensors = residual.parity_inputs(seed=20261217)
    transfer_checks = []
    with torch.inference_mode():
        for name, value in tensors:
            x = torch.from_numpy(value)
            error = float((source(x)-candidate(x)).abs().max())
            assert error <= 1e-6, (name, error)
            transfer_checks.append({"case": name, "max_abs": error})
    initialized = legacy.make_model(legacy.ARCH_RESIDUAL)
    legacy.initialize_classifier(initialized, source)
    with torch.inference_mode():
        assert float((initialized(torch.from_numpy(tensors[-1][1]))-
                      source(torch.from_numpy(tensors[-1][1]))).abs().max()) <= 1e-6

    onnx_checks = []
    if args.onnx_directory:
        import onnx
        import onnxruntime as ort
        directory = Path(args.onnx_directory)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        sessions = {}
        for filename in ("weights.onnx", "explain.onnx"):
            graph = onnx.load(str(directory/filename))
            onnx.checker.check_model(graph)
            assert sum(node.op_type == "Conv" for node in graph.graph.node) == 9
            sessions[filename] = ort.InferenceSession(str(directory/filename), sess_options=options,
                                                       providers=["CPUExecutionProvider"])
        for name, value in tensors:
            with torch.inference_mode():
                reference = candidate(torch.from_numpy(value)).numpy()
            actual = sessions["weights.onnx"].run(None, {"rgb": value})[0]
            explained = sessions["explain.onnx"].run(["role_logits"], {"rgb": value})[0]
            error = float(np.max(np.abs(actual-reference)))
            explain_error = float(np.max(np.abs(explained-actual)))
            assert error <= 1e-5 and explain_error <= 1e-5
            onnx_checks.append({"case": name, "onnx_vs_torch_max_abs": error,
                                "explain_vs_weights_max_abs": explain_error})

    rng = np.random.default_rng(17)
    fixture_images = [rng.random((3, 96, 96), dtype=np.float32) for _ in range(4)]
    samples = [(image, index % 2,
                {"scope": "synthetic_contract_only", "provenance": {"source": "algorithm_pseudo"}})
               for index, image in enumerate(fixture_images)]
    rows = [{"panel_id": "synthetic-training-panel", "split": "train",
             "label": legacy.CLASS_NAMES[index % 2],
             "sha256": hashlib.sha256(image.tobytes()).hexdigest()}
            for index, image in enumerate(fixture_images)]
    dataset = {"policy": "pseudo_diagnostic", "training_scope": "synthetic_contract_only",
               "crop_size": 96, "context_scale": 2.5, "samples": rows}
    training_checks = []
    with tempfile.TemporaryDirectory(prefix="imprint_res9_regression_") as temporary:
        root = Path(temporary)
        manifest = root/"synthetic-fixture.json"
        manifest.write_text(json.dumps({"scope": "synthetic_contract_only", "samples": 4}), encoding="utf-8")

        def arguments(name, steps, checkpoint, resume=False):
            return argparse.Namespace(dataset=str(manifest), run_dir=str(root/name), steps=steps,
                                      batch_size=4, threads=2, seed=17, learning_rate=.0003,
                                      architecture=None, resume=str(checkpoint) if resume else None,
                                      init_checkpoint=None if resume else str(checkpoint),
                                      operation="train_classifier")

        plans = [arguments("run1", 2, candidate_path),
                 arguments("run2", 2, root/"run1/inference.pt"),
                 arguments("run3", 1, root/"run2/last.pt", resume=True)]
        for configuration, expected, expected_log in zip(plans, (2, 4, 5), ([1, 2], [3, 4], [5])):
            with patch.object(legacy, "read_class_dataset", return_value=(manifest, dataset, rows, samples)):
                report = legacy.train_classifier(configuration)
            checkpoint = Path(configuration.run_dir)/"inference.pt"
            model, state = legacy.load_classifier(checkpoint, allow_synthetic=True)
            assert state["architecture"] == legacy.ARCH_RESIDUAL
            assert state["trainedSteps"] == state["optimizer_updates_this_architecture"] == expected
            assert state["optimizer_updates_this_run"] == configuration.steps
            assert state["source_training_steps"] == source_state["trainedSteps"]
            assert report["trainedSteps"] == expected
            assert report["optimizer_updates_this_run"] == configuration.steps
            assert report["unique_gradient_samples"] == report["training_samples"] == 4
            log = [json.loads(line) for line in (Path(configuration.run_dir)/"train.jsonl").read_text().splitlines()]
            assert [row["step"] for row in log] == expected_log
            assert report["initialization"]["optimizer_restored"] == bool(configuration.resume)
            # This explicitly tests that real-image loading cannot accept our synthetic fixture weights.
            rejected(lambda: residual.read_checkpoint(checkpoint), "synthetic production checkpoint")
            if expected == 2:
                assert bool(torch.count_nonzero(model.residuals[0].conv2.weight))
                model.train()
                model.zero_grad(set_to_none=True)
                loss = torch.nn.functional.cross_entropy(model(torch.from_numpy(np.stack(fixture_images))),
                                                         torch.tensor([0, 1, 0, 1]))
                loss.backward()
                assert float(model.residuals[0].conv1.weight.grad.abs().sum()) > 0
            training_checks.append({"updates_this_run": configuration.steps,
                                    "cumulative_updates": expected, "log_steps": expected_log,
                                    "source_updates": state["source_training_steps"],
                                    "gradient_samples": report["unique_gradient_samples"],
                                    "optimizer_restored": bool(configuration.resume)})

        for key, value in (("crop_size", 128), ("context_scale", 3.0)):
            state = {k: v for k, v in candidate_state.items() if not k.startswith("_")}
            state[key] = value
            bad_checkpoint = root/(key+"-invalid.pt")
            torch.save(state, bad_checkpoint)
            rejected(lambda: legacy.load_classifier(bad_checkpoint), "legacy loader " + key)
            rejected(lambda: residual.read_checkpoint(bad_checkpoint), "residual loader " + key)
            bad_dataset = {**dataset, key: value}
            with patch.object(legacy, "read_class_dataset", return_value=(manifest, bad_dataset, rows, samples)):
                rejected(lambda: legacy.train_classifier(arguments("bad-"+key, 1, candidate_path)), "training " + key)

        bad_state = {k: v for k, v in candidate_state.items() if not k.startswith("_")}
        bad_state["trainedSteps"] = 1
        bad_checkpoint = root/"bad-counter.pt"
        torch.save(bad_state, bad_checkpoint)
        rejected(lambda: legacy.load_classifier(bad_checkpoint), "inconsistent cumulative counter")
        source_panel = next(iter(candidate_state["panel_splits"]))
        rejected(lambda: residual.assert_holdout_disjoint(candidate_state, {source_panel: "test"}),
                 "source training panel in holdout")
        rejected(lambda: residual.assert_holdout_disjoint(
            {**candidate_state, "validation_selection_panel_ids": ["previous-validation"]},
            {"previous-validation": "test"}), "previous model-selection panel in final test")

    assert digest(source_path) == before["source"]
    assert digest(candidate_path) == before["candidate"]
    versions = {"python": platform.python_version(), "torch": str(torch.__version__), "numpy": np.__version__}
    for package in ("Pillow", "onnx", "onnxruntime"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            pass
    result = {"scope": "Synthetic contract regression; no image-accuracy or new real-data training claim",
              "passed": True, "transfer_checks": transfer_checks, "onnx_checks": onnx_checks,
              "training_chain": training_checks, "cumulative_updates": [0, 2, 4, 5],
              "shape_and_context_guards": True, "training_and_selection_holdout_guards": True,
              "published_weights_unchanged": True, "synthetic_weights_only_temporary": True,
              "source_checkpoint_sha256": before["source"], "candidate_checkpoint_sha256": before["candidate"],
              "tested_versions": versions}
    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    main()
