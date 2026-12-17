"""Integration check: real legacy extraction + V2.6 overlay + training ZIP."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
import hashlib
import importlib.util
import json
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "tools/preprocessor"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src"):
            self.assets.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet" and attrs.get("href"):
            self.assets.append(attrs["href"])


def main():
    release = json.loads((WEB / "neural_release_manifest.json").read_text())
    with tempfile.TemporaryDirectory(prefix="imprint-public-release-") as directory:
        target = Path(directory)
        old = load("legacy_deploy", WEB / "deploy_v22.py").install(WEB / "bundle_manifest.json", target)
        current = load("neural_deploy", WEB / "deploy_neural_upgrade.py").install(WEB / "neural_release_manifest.json", target)
        for name, expected in release["entries"].items():
            path = target / name
            assert path.stat().st_size == expected["bytes"] and sha(path) == expected["sha256"], name
        asset_count = 0
        for name in ("index.html", "calculation.html", "seg-review.html"):
            parser = References()
            parser.feed((target / name).read_text())
            for url in parser.assets:
                parts = urlsplit(url)
                if parts.scheme or parts.netloc or parts.path.startswith("/"):
                    continue
                assert (target / unquote(parts.path)).is_file(), f"{name}: missing {url}"
                asset_count += 1
        for model in ("jet-drain-manual2000", "jet-drain-res9-transfer"):
            folder = target / "models" / model
            manifest = json.loads((folder / "manifest.json").read_text())
            assert sha(folder / "weights.onnx") == manifest["onnx_sha256"], model
        with zipfile.ZipFile(target / "Panel_Lite_Training_V26.zip") as archive:
            assert archive.testzip() is None
            inventory = json.loads(archive.read("SOURCE_MANIFEST.json"))
            assert set(archive.namelist()) == set(inventory["entries"]) | {"SOURCE_MANIFEST.json"}
            for name, expected in inventory["entries"].items():
                data = archive.read(name)
                assert len(data) == expected["bytes"] and hashlib.sha256(data).hexdigest() == expected["sha256"], name
                assert not any(part in {"local_data", ".git", "__pycache__"} for part in Path(name).parts), name
                assert Path(name).suffix.lower() not in {".jpg", ".jpeg", ".png", ".npz", ".npy", ".plbackup", ".plreview"}, name
            assert "imprint_ml/export_segmentation_review.py" in archive.namelist()
            assert "imprint_ml/residual_classifier.py" in archive.namelist()
            assert b"export_segmentation_review" in archive.read("imprint_ml/workspace.py")
    print(json.dumps({"passed": True, "legacy_files": old["files"], "overlay_files": current["files"], "html_assets_resolved": asset_count, "training_zip_entries": len(inventory["entries"]) + 1, "real_photos_or_labels_in_release": False}, sort_keys=True))


if __name__ == "__main__":
    main()
