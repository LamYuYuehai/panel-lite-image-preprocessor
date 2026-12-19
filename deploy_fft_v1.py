"""Verify the frozen FFT browser app, then stage it alongside all existing tools."""
from pathlib import Path
import hashlib
import json
import os
from zipfile import ZipFile

archive = Path(__file__).with_name("imprint-fft-v1.zip")
sha = "ae5e388567e7203b5fd2daa8e2b19e1309080a684f28e927c3824082b896428a"
if hashlib.sha256(archive.read_bytes()).hexdigest() != sha:
    raise ValueError("Imprint FFT: archive checksum mismatch")
site = Path("_site")
target = site / "imprint-fft-v1"
target.mkdir()
with ZipFile(archive) as z:
    for entry in z.infolist():
        path = target / entry.filename
        if not path.resolve().is_relative_to(target.resolve()) or entry.is_dir():
            raise ValueError("Invalid asset path")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(z.read(entry))
(target / "build.json").write_text(json.dumps({
    "version": "1.0-beta", "commit": os.environ.get("GITHUB_SHA", "local"),
    "archive_sha256": sha,
    "analysis_limits": {"max_side": 8192, "max_pixels": 32000000},
    "capacity_overrides": ["prepare_pixel_guard", "review_index_extent"],
    "diagnostic_views": ["response_heatmap", "photo_topology", "pure_topology", "local_3d"],
    "unconfirmed_grid": "red dashed; theoretical prediction, unconfirmed in photo"
}) + "\n", encoding="utf8")


def insert(path, marker, replacement):
    text = path.read_text(encoding="utf8")
    if text.count(marker) != 1:
        raise ValueError(f"Check FFT navigation anchor in {path}")
    path.write_text(text.replace(marker, replacement), encoding="utf8")


# Only the staged copy changes. Keep the existing primary action and legacy links.
anchor = "actions.append(online);"
insert(site / "hub.js", anchor, anchor + """
    if(tool.id==='preprocessor'){
      const fft=document.createElement('a');
      fft.className='button primary';
      fft.textContent='Imprint FFT · Beta';
      fft.href='imprint-fft-v1/';
      actions.append(fft);
    }
    """)
insert(site / "index.html", "hub.js?v=", "hub.js?v=fft1-" + sha[:10] + "-")
for version in ["preprocessor"]:
    marker = '<div class="header-actions">'
    insert(site / "tools" / version / "index.html", marker, marker +
           '<a style="color:#8fe4cb;white-space:nowrap" href="../../imprint-fft-v1/">FFT Beta</a>')
# V2.9.1 opens a modal over Classic. Place the shortcut in its actual header.
v291 = site / "tools" / "preprocessor-v291"
(v291 / "fft-entry.js").write_text("""(() => {
    const header = document.querySelector('#boardHost29')?.shadowRoot?.querySelector('#panel header');
    if (!header) return;
    const entry = document.createElement('a');
    entry.textContent = 'FFT Beta';
    entry.style.cssText = 'color:#8fe4cb;white-space:nowrap';
    entry.href = '../../imprint-fft-v1/';
    header.append(entry);
})();
""", encoding="utf8")
insert(v291 / "index.html", "</body>", '<script src="./fft-entry.js"></script></body>')
print("Verified Imprint FFT 1.0 Beta", sha)
