"""Build the public V2.6 training ZIP and post-bundle deployment overlay."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TRAINING = ROOT / "training"
WEB = ROOT / "tools/preprocessor"
RELEASE = "v26-neural-candidates-20261217"
EXCLUDED_PARTS = {"__pycache__", ".git", "local_data", ".venv", ".venv-imprint-ml", "local_runs"}
FORBIDDEN_SUFFIXES = {".jpg", ".jpeg", ".png", ".npz", ".npy", ".f32", ".pyc", ".plbackup", ".plreview"}
CHECKPOINTS = {
    "imprint_ml/pretrained/jet-drain-manual2000/inference.pt": "02b0fc5d880bf9b8d3d564bb408df9c73077181cfad837ae29aac16309dbe5f4",
    "imprint_ml/pretrained/jet-drain-res9-transfer/inference.pt": "20a98a3d438bba13c88e63659b9f09c726a6bcf9f18bb4e9318d7479e0cdbb08",
}


def record(path):
    value = path.read_bytes()
    return {"bytes": len(value), "sha256": hashlib.sha256(value).hexdigest()}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf8")


def main():
    files = []
    for path in sorted(TRAINING.rglob("*")):
        relative = path.relative_to(TRAINING)
        if not path.is_file() or any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if path.name == "SOURCE_MANIFEST.json":
            continue
        if path.is_symlink() or path.suffix.lower() in FORBIDDEN_SUFFIXES:
            raise ValueError("Unexpected non-public training file: " + str(relative))
        if path.suffix.lower() == ".pt" and CHECKPOINTS.get(relative.as_posix()) != record(path)["sha256"]:
            raise ValueError("Unlisted inference checkpoint: " + str(relative))
        files.append(path)
    write_json(TRAINING / "SOURCE_MANIFEST.json", {
        "version": "V2.6", "release": RELEASE, "contains_private_data": False,
        "published_inference_checkpoints": CHECKPOINTS,
        "independent_accuracy_improvement_established": False,
        "entries": {p.relative_to(TRAINING).as_posix(): record(p) for p in files},
    })
    files.append(TRAINING / "SOURCE_MANIFEST.json")
    archive = WEB / "Panel_Lite_Training_V26.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as target:
        for path in sorted(files):
            info = zipfile.ZipInfo(path.relative_to(TRAINING).as_posix(), date_time=(2026, 12, 17, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            target.writestr(info, path.read_bytes())
    overlays = [
        "index.html", "i18n.js", "contours.js", "contour-worker.js", "neural-class.js",
        "calculation.html", "calculation.js", "cnn-kernel.js", "cnn-view.js", "cnn-worker.js",
        "cnn-explanation.css", "explanation-math.js", "explain-model-pins.js",
        "seg-review.html", "seg-review.css", "seg-review.js", "segmentation-core.js", "segmentation-worker.js",
        "Panel_Lite_Training_V26.zip", "NEURAL_UPGRADE_V26.md",
    ]
    overlays += [p.relative_to(WEB).as_posix() for p in sorted((WEB / "models/jet-drain-res9-transfer").iterdir()) if p.is_file()]
    write_json(WEB / "neural_release_manifest.json", {
        "format": "panel-lite-neural-upgrade-v1", "release": RELEASE,
        "source_base_commit": "1296acccf5bb940adcaa67e695295191bb9139c3",
        "published_checkpoints": {
            "models/jet-drain-res9-transfer/inference.pt": CHECKPOINTS["imprint_ml/pretrained/jet-drain-res9-transfer/inference.pt"],
        },
        "entries": {name: record(WEB / name) for name in overlays},
    })
    print(json.dumps({"training_files": len(files), "zip": str(archive.relative_to(ROOT)), **record(archive), "overlay_files": len(overlays)}, sort_keys=True))


if __name__ == "__main__":
    main()
