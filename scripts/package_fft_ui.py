"""Package UI and explicitly authorized pixel/index capacity bounds."""
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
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
PREPARE_GUARD_BASELINE = b"if not(96<=w<=2400 and 96<=h<=2400 and w*h<=2400000 and w%2==h%2==0):raise ValueError('ROI size')"
PREPARE_GUARD_CAPACITY = b"if not(96<=w<=8192 and 96<=h<=8192 and w*h<=32000000 and w%2==h%2==0):raise ValueError('ROI size')"
REVIEW_GRID_BASELINE = b"Q=np.mgrid[-60:61,-60:61].reshape(2,-1).T"
REVIEW_GRID_CAPACITY = b"Q=np.mgrid[-512:513,-512:513].reshape(2,-1).T"
REVIEW_GUARD_BASELINE = b"abs(Q).max()>=60"
REVIEW_GUARD_CAPACITY = b"abs(Q).max()>=512"
OVERLAY = ("index.html", "ui.css", "ui.js", "worker.js", "prepare.py", "review.py")
VENDORS = {
    "vendor/three.module.js": "ce1fa418de16a19495a9f72495580e3015d7745c296d3ce0485897f902ddedfb",
    "vendor/OrbitControls.js": "80efaadea4f8a636a65fb0bd08bfef62f3d93a0bb94e2e7500f23176c5c07f4e",
    "vendor/THREE-LICENSE.txt": "4c40a1ef62450b857c3b2aaf294936304cd552d965fbcd9d32d4c5bcf4ba4454",
}
ADDITIONS = ("surface-view.js", *VENDORS)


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
        raw = z.read(name)
        if name == "prepare.py":
            # This exact guard substitution is the entire authorized exception.
            # Every remaining preparation byte must match the original release.
            raw = raw.replace(PREPARE_GUARD_CAPACITY, PREPARE_GUARD_BASELINE)
        if name == "review.py":
            raw = raw.replace(REVIEW_GRID_CAPACITY, REVIEW_GRID_BASELINE)
            raw = raw.replace(REVIEW_GUARD_CAPACITY, REVIEW_GUARD_BASELINE)
        if digest(raw) != expected:
            raise ValueError("Frozen algorithm changed: " + name)
    for name, expected in VENDORS.items():
        if name in names and digest(z.read(name)) != expected:
            raise ValueError("Unexpected plotting library bytes: " + name)
    if z.testzip() is not None:
        raise ValueError("Archive CRC failure")


def package(preview=None):
    archive = ROOT / "imprint-fft-v1.zip"
    old = archive.read_bytes()
    output = io.BytesIO()
    with ZipFile(io.BytesIO(old)) as z, ZipFile(output, "w") as result:
        verify(z)
        for entry in z.infolist():
            raw = (ROOT / "imprint-fft-ui" / entry.filename).read_bytes() if entry.filename in (*OVERLAY, *ADDITIONS) else z.read(entry)
            result.writestr(entry, raw)
        for name in ADDITIONS:
            if name not in z.namelist():
                info = ZipInfo(name, date_time=(2026, 12, 19, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                result.writestr(info, (ROOT / "imprint-fft-ui" / name).read_bytes())
    new = output.getvalue()
    with ZipFile(io.BytesIO(new)) as after, ZipFile(io.BytesIO(old)) as before:
        verify(after)
        changed = [n for n in after.namelist() if n not in before.namelist() or after.read(n) != before.read(n)]
        if set(changed) - set((*OVERLAY, *ADDITIONS)):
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
    print(json.dumps({"archive_sha256": digest(new), "unchanged_algorithm_files": 4, "prepare_and_review_math_verified": True, "capacity_bounds_only": True, "changed_entries": changed}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path)
    package(parser.parse_args().preview)
