# Imprint FFT interface workflow

The V1.0 Beta detection formulas and scoring thresholds remain frozen at commit 51f54014e4786f807a65a45c2ca9e7f5e6f254dd. This folder contains four browser interface files and two Python files with the user-requested capacity-only bounds changes.

Open a photo, select the four corners clockwise from top left, optionally refine the existing cell-spacing calibration, and select **Confirm region & analyze**. The original analysis homography and scale calculation are preserved.

The image toolbar now has an explicit **Confirm region & analyze** button. Numbered corner labels remain visible in the order top left, top right, bottom right, bottom left, and four selected points are ordered clockwise to prevent crossed edges. An out-of-range analysis grid shows an actionable spacing-calibration guide; the confirm button is not silently disabled.

Full-resolution rectification is a separate presentation stage in ui.js, using the source-scale homography with a WebGL renderer and a CPU fallback. A 4K region stays 4K even when its calibrated analysis grid is smaller. The Python engine retains its original calibrated scale, with its pixel capacity expanded from 2.4 MP / 2400 pixels per side to **32 MP / 8192 pixels per side**. Detection markers and measured edges map back to the full-resolution color image. Full-resolution PNGs and optional private session metadata retain this image; legacy four-picture fft-1 sessions still load. No real photo or manual annotation belongs in this repository.

The entire capacity exception is three substitutions: the size guard in prepare.py, the axial index enumeration in review.py (-60..60 to -512..512), and its matching extent guard. The FFT, fitting, support tests, radial measurements, defect rules and numerical scoring thresholds are unchanged. Large-image analysis still requires correct cell-spacing calibration; enlarging the pixel budget does not change the physical analysis scale.

Outputs:
- FFT-filtered spatial waveform, with peak-response and rectified-image views.
- Defect/deformation overlay, measured edges, zoom/pan and per-site inspection.
- Reliability report: existing quality-gate counts, cumulative four-pass support, radial arc coverage and unresolved findings. These summarize evidence; they do not estimate validated accuracy. Missing flags use their separate original missing rule.

PNG, raw JetAudit CSV, self-contained report HTML (with result images), and the existing private fft-1 session format are saved only to the user's device. Old fft-1 sessions and calibration files remain supported. The reference of 2,672 Jets is project context, not an accuracy claim for an arbitrary photo or region.

The Worker runs the same six Python stages in the same order. Preparation and review differ only in the capacity bounds above; the other four Python files are byte-identical to the baseline. Intermediate rectified/FFT images are emitted earlier. A failed or cancelled inspection keeps completed FFT output and explicitly leaves the report incomplete.

Run `python scripts/package_fft_ui.py --preview ../imprint-fft-preview` to update the ZIP and deployment checksum. The packager reverses only the three exact capacity substitutions before checking all six original algorithm hashes. Any other Python change is rejected. All runtime bytes are preserved. Serve the preview folder over HTTP; Web Workers require HTTP. `scripts/test_fft_capacity.cjs` exercises large synthetic inputs; `scripts/test_fft_workflow.cjs` verifies raw CSV parity against the original frozen release.

Only interface source, the packaged ZIP, deployment checksum, documentation and synthetic regression evidence belong in the public commit. Never include real photos, manual annotations, private sessions or exported reports.

Synthetic capacity evidence: [capacity and unchanged-output report](../validation/imprint-fft-capacity.json). The 4270 x 4190 test completed all six stages; the 8000 x 4000 test completed preparation and FFT. These are capacity tests, not real-photo accuracy claims.
