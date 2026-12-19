"""Package the interface overlay without modifying any frozen algorithm or runtime."""
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
import argparse
import hashlib
import io
import json
import re

ROOT = Path(__file__).resolve().parents[1]
FROZEN = {
    "prepare.py": "7fb00d69cad9da9a007c74dd009edd1ac63dc930e0cbbbcc3e0bd7d2c1cfd63d",
    "signal_fft.py": "171240d7a68bec5d5b8cfe50813f22eb1fd036b35969eb897fdfaef61be8cffd",
    "lattice.py": "dd7532f9c993e6e785ba3c987afbb083352050960370706385cc7ee6e6020e8f",
    "review.py": "a51ddb247c8298aaf0bf3e75d2a3fc90cba7be661084d37e0a8bc49d53fed758",
    "reverse.py": "0e53919655e78b2842edb1d1ddef330999629699e457d79b04995a940e31d742",
    "jet.py": "01503f09b683d7fdfc1ad3c7ace8fe64048e2a3a9bbdab957bb2cd5e2b72f5db",
}
OVERLAY = ("index.html", "ui.css", "ui.js", "worker.js")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(z):
    names = z.namelist()
    if len(names) != len(set(names)) or {n for n in names if n.endswith(".py")} != set(FROZEN):
        raise ValueError("Unexpected algorithm entries")
    for name in names:
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name or z.getinfo(name).is_dir():
            raise ValueError("Unsafe archive path")
    for name, expected in FROZEN.items():
        if digest(z.read(name)) != expected:
            raise ValueError("Frozen algorithm changed: " + name)
    if z.testzip() is not None:
        raise ValueError("Archive CRC failure")


def package(preview=None):
    archive = ROOT / "imprint-fft-v1.zip"
    old = archive.read_bytes()
    output = io.BytesIO()
    with ZipFile(io.BytesIO(old)) as z, ZipFile(output, "w") as result:
        verify(z)
        for entry in z.infolist():
            raw = (ROOT / "imprint-fft-ui" / entry.filename).read_bytes() if entry.filename in OVERLAY else z.read(entry)
            result.writestr(entry, raw)
    new = output.getvalue()
    with ZipFile(io.BytesIO(new)) as after, ZipFile(io.BytesIO(old)) as before:
        verify(after)
        changed = [n for n in after.namelist() if after.read(n) != before.read(n)]
        if set(changed) - set(OVERLAY):
            raise ValueError("Unexpected changes outside interface overlay")
        if preview:
            destination = preview.resolve()
            if destination == ROOT or destination.is_relative_to(ROOT):
                raise ValueError("Preview must be outside the source checkout")
            destination.mkdir(parents=True, exist_ok=True)
            for name in after.namelist():
                target = destination / name
                if not target.resolve().is_relative_to(destination):
                    raise ValueError("Preview path escape")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(after.read(name))
    installer = ROOT / "deploy_fft_v1.py"
    original = installer.read_text(encoding="utf-8")
    updated, count = re.subn(r'(?m)^sha = "[0-9a-f]{64}"$', 'sha = "' + digest(new) + '"', original)
    if count != 1:
        raise ValueError("Installer checksum anchor is ambiguous")
    archive.write_bytes(new)
    installer.write_text(updated, encoding="utf-8")
    print(json.dumps({"archive_sha256": digest(new), "frozen_algorithms_verified": len(FROZEN), "changed_entries": changed}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path)
    package(parser.parse_args().preview)
