"""Training-workflow/export integration checks without new optimizer updates.

Run from the repository: PYTHONPATH=training python -m unittest discover -s tests
 -p test_segmentation_review_integration.py
The scheduling fixture is synthetic test data, not a training or accuracy claim.
"""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from imprint_ml import __main__ as cli
from imprint_ml.server import Store, OPERATIONS
from imprint_ml.workspace import Workspace


def instance(role=None, supervision=True):
    provenance = {"source": "human_verified"}
    row = dict(instance_id=role or "test-center", presence={"state": "present"},
               center={"state": "confirmed", "xy": [12, 12], "provenance": provenance},
               outer={"state": "unknown", "provenance": {"source": "unresolved"}, "arcs": []},
               supervision={"center": supervision, "foreground": False, "boundary": False})
    if role:
        row.update(physical_role=role, classification_context={"bbox": [4, 4, 20, 20]},
                   physical_role_annotation={"label": role, "state": "confirmed",
                                             "supervision": True, "provenance": provenance})
    return row


class ReviewExportIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.job = self.root / "jobs" / "workspace-integration"
        self.job.mkdir(parents=True)
        self.source = self.root / "snapshot-original.test"
        self.source.write_bytes(b"synthetic scheduling fixture, never a model input")
        self.source_sha = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.document = {"instances": [instance()], "regions": [], "ignore_regions": []}
        self.snapshot = dict(manifest=str(self.root / "frozen-manifest.json"), base_model=None,
                             class_base_model=None, bindings=[dict(photo_id="test-photo",
                             image_path=str(self.source), image_file_sha256=self.source_sha)])
        self.workspace = Workspace.__new__(Workspace)
        self.workspace.store = SimpleNamespace(photos=lambda: [{"photo_id": "test-photo"}],
                                              annotation=lambda _: copy.deepcopy(self.document))
        self.workspace.freeze = lambda _: copy.deepcopy(self.snapshot)
        def schedule(payload, kind, build):
            context, steps = build(self.job)
            return dict(kind=kind, context=context, steps=steps)
        self.workspace._start = schedule

    def plan(self, **payload):
        return self.workspace.train(dict(request_id="integration-only", **payload))

    def test_default_training_exports_pinned_checkpoint_and_snapshot_image(self):
        result = self.plan()
        operations = [step["operation"] for step in result["steps"]]
        self.assertEqual(operations, ["prepare_dataset", "train", "evaluate", "export_onnx",
                                      "export_segmentation_review"])
        step = result["steps"][-1]
        args = dict(zip(step["args"][::2], step["args"][1::2]))
        self.assertEqual(args["--checkpoint"], str(self.job / "training" / "last.pt"))
        self.assertEqual(args["--image"], str(self.source))
        self.assertEqual(args["--expected-image-sha256"], self.source_sha)
        self.assertEqual(args["--output"], str(self.job / "segmentation_review"))
        self.assertTrue(set(args) <= OPERATIONS["export_segmentation_review"])
        self.assertNotIn("--boundary-definition", args)
        self.assertNotIn("--boundary-definition", OPERATIONS["export_segmentation_review"])
        package = result["context"]["segmentation_review_package"]
        self.assertEqual(Path(package["manifest"]).name, "segmentation-manifest.json")
        self.assertEqual(Path(package["weights"]).name, "model.onnx")
        self.assertTrue(result["context"]["registry_not_automatically_changed"])

    def test_explicit_no_export_and_window_memory_limits(self):
        disabled = self.plan(export_onnx=False)
        self.assertEqual([s["operation"] for s in disabled["steps"]],
                         ["prepare_dataset", "train", "evaluate"])
        self.assertIsNone(disabled["context"]["segmentation_review_package"])
        for training_size, review_size in ((32, 64), (256, 256), (1024, 512)):
            result = self.plan(patch_size=training_size, threads=32)
            package = result["context"]["segmentation_review_package"]
            self.assertEqual(package["tile_size"], review_size)
            self.assertEqual(package["training_patch_size"], training_size)
            self.assertFalse(package["source_pixels_resized"])
            args = result["steps"][-1]["args"]
            self.assertEqual(args[args.index("--threads") + 1], "16")

    def test_class_only_training_preserves_residual_architecture_and_no_segmentation_export(self):
        self.document["instances"] = [instance("Jet", False), instance("Drain", False)]
        architecture = "imprint-instance-rgb-res9-16-32-64-center-context-v1"
        result = self.plan(class_training=True, class_architecture=architecture)
        self.assertEqual([s["operation"] for s in result["steps"]],
                         ["prepare_classifier", "train_classifier", "export_classifier"])
        args = result["steps"][1]["args"]
        self.assertEqual(args[args.index("--architecture") + 1], architecture)
        self.assertIsNone(result["context"]["segmentation_review_package"])

    def test_cli_dispatch_reads_boundary_from_checkpoint_only(self):
        # Stub only the expensive exporter. The actual CLI parser/dispatch runs.
        report = dict(model_id="test-only", onnx_sha256="a" * 64,
                      training_policy="pseudo_diagnostic", boundary_definition="unverified_or_mixed")
        fake = SimpleNamespace(export_review=lambda *a, **k: report)
        with patch.dict("sys.modules", {"imprint_ml.export_segmentation_review": fake}):
            with patch.object(fake, "export_review", return_value=report) as export:
                with patch("sys.stdout", new=io.StringIO()):
                    actual = cli.main(["export_segmentation_review", "--checkpoint", "trained.pt",
                                       "--image", "original.jpg", "--output", "segmentation_review",
                                       "--expected-image-sha256", self.source_sha])
                self.assertEqual(actual, report)
                self.assertEqual(export.call_args.args, ("trained.pt", "original.jpg", "segmentation_review"))
                self.assertEqual(export.call_args.kwargs["expected_image_sha256"], self.source_sha)
                self.assertNotIn("boundary_definition", export.call_args.kwargs)

    def test_model_package_visible_and_downloadable_even_with_many_training_patches(self):
        (self.job / "job.json").write_text(json.dumps({"job_id": self.job.name}), encoding="utf-8")
        prepared = self.job / "prepared"
        prepared.mkdir()
        for i in range(505):
            (prepared / (str(i) + ".json")).write_text("{}", encoding="utf-8")
        package = self.job / "segmentation_review"
        package.mkdir()
        for name in ("segmentation-manifest.json", "model.onnx", "README.txt"):
            (package / name).write_bytes(b"integration artifact fixture, not a model")
        store = Store.__new__(Store)
        store.root = self.root
        artifacts = store.artifacts(self.job.name)
        self.assertEqual(len(artifacts), 500)
        self.assertEqual({a["name"] for a in artifacts[:3]},
                         {"segmentation-manifest.json", "model.onnx", "README.txt"})
        for artifact in artifacts[:3]:
            self.assertEqual(store.artifact_path(artifact["path"]).parent, package)


if __name__ == "__main__":
    unittest.main()
