"""Apply the versioned neural upgrade after the immutable V2.5 runtime bundle."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json

FORMAT = "panel-lite-neural-upgrade-v1"
FORBIDDEN = {".git", "__pycache__", ".venv", "local_data", "sample_images", "fixtures"}
PRIVATE_SUFFIXES = {".jpg", ".jpeg", ".png", ".npz", ".npy", ".f32", ".csv", ".pyc"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def install(manifest_path, destination):
    manifest_path = Path(manifest_path).resolve()
    source = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT:
        raise ValueError("Unknown neural release format")
    entries = manifest.get("entries")
    if not isinstance(entries, dict) or not 1 <= len(entries) <= 200:
        raise ValueError("Invalid neural release file list")
    root = Path(destination).resolve()
    if root == source:
        raise ValueError("Deployment destination must differ from repository sources")
    public_checkpoints = manifest.get("published_checkpoints", {})
    prepared = []
    for name, expected in entries.items():
        relative = PurePosixPath(name)
        if (not name or "\\" in name or ":" in name or relative.is_absolute()
                or ".." in relative.parts or any(x in FORBIDDEN for x in relative.parts)
                or relative.suffix.lower() in PRIVATE_SUFFIXES):
            raise ValueError("Non-public or unsafe release path: " + name)
        if relative.suffix.lower() == ".pt" and name not in public_checkpoints:
            raise ValueError("Unlisted public inference checkpoint")
        original = source / name
        target = root / name
        if original.is_symlink() or not original.resolve().is_relative_to(source):
            raise ValueError("Release source path escapes repository")
        if not target.resolve().is_relative_to(root) or target.resolve() == root:
            raise ValueError("Deployment path escapes destination")
        data = original.read_bytes()
        if len(data) != expected.get("bytes") or digest(data) != expected.get("sha256"):
            raise ValueError("Neural release byte verification failed: " + name)
        if name in public_checkpoints and digest(data) != public_checkpoints[name]:
            raise ValueError("Published inference checkpoint differs from manifest")
        prepared.append((target, data))
    # Validate the entire release before touching the staged website.
    for target, data in prepared:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for name in (manifest_path.name, Path(__file__).name):
        transport = root / name
        if transport.is_file() and not transport.is_symlink():
            transport.unlink()
    return {"ok": True, "release": manifest["release"], "files": len(prepared),
            "scope": "tools/preprocessor only", "private_images_included": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    print(json.dumps(install(args.manifest, args.destination), sort_keys=True))

    # V2.8 is an independent browser application sharing the frozen runtime.
    # Only stage on Pages. Never edit the V2.6 source or publish review data.
    site = Path(args.destination).resolve()
    if site.parts[-3:] == ("_site", "tools", "preprocessor"):
        import shutil
        import zipfile
        bundle = Path(__file__).with_name("beta28.zip")
        if digest(bundle.read_bytes()) != "878a0e74fd9d4968d931b8e2de11a079cc85e42078c975787efffb7c790bded3":
            raise ValueError("V2.8 bundle hash mismatch")
        beta = site.parent / "preprocessor-v28"
        beta.mkdir()
        with zipfile.ZipFile(bundle) as z:
            for member in z.infolist():
                name = member.filename
                target = beta / name
                if not target.resolve().is_relative_to(beta) or member.is_dir():
                    raise ValueError("Invalid V2.8 file")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(member))
        shutil.copytree(site / "vendor", beta / "vendor")
        (site / bundle.name).unlink(missing_ok=True)
        hub = site.parents[1] / "hub.js"
        page = site.parents[1] / "index.html"
        js = hub.read_text(encoding="utf-8")
        marker = "actions.append(online);"
        if "tools/preprocessor-v28/" not in js and js.count(marker) == 1:
            button = """if(tool.id==='preprocessor'){const beta=document.createElement('a');beta.href='tools/preprocessor-v28/';beta.className='button primary';beta.textContent='V2.8 Web Beta';actions.prepend(beta)}"""
            hub.write_text(js.replace(marker, marker + button), encoding="utf-8")
            page.write_text(page.read_text(encoding="utf-8").replace("hub.js?v=plug-optimizer-20261216-v1", "hub.js?v=v28-beta-1"), encoding="utf-8")
        print("V2.8 Web Beta staged at tools/preprocessor-v28/")
