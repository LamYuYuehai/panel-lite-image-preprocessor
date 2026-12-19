# Imprint FFT interface workflow

The V1.0 Beta engine remains frozen at commit 51f54014e4786f807a65a45c2ca9e7f5e6f254dd. This folder contains only the four browser interface files that overlay the frozen application ZIP.

Open a photo, select the four corners clockwise from top left, optionally refine the existing cell-spacing calibration, and select **Confirm region & analyze**. The original analysis homography and scale calculation are preserved.

The image toolbar now has an explicit **Confirm region & analyze** button. Numbered corner labels remain visible in the order top left, top right, bottom right, bottom left, and four selected points are ordered clockwise to prevent crossed edges. An out-of-range analysis grid shows an actionable spacing-calibration guide; the confirm button is not silently disabled.

Full-resolution rectification is a separate presentation stage in ui.js, using the source-scale homography with a WebGL renderer and a CPU fallback. A 4K region stays 4K even when its calibrated analysis grid is smaller. The unchanged Python engine still runs at its original calibrated scale and pixel limits. Detection markers and measured edges map back to the full-resolution color image. Full-resolution PNGs and optional private session metadata retain this image; legacy four-picture fft-1 sessions still load. No real photo or manual annotation belongs in this repository.

Outputs:
- FFT-filtered spatial waveform, with peak-response and rectified-image views.
- Defect/deformation overlay, measured edges, zoom/pan and per-site inspection.
- Reliability report: existing quality-gate counts, cumulative four-pass support, radial arc coverage and unresolved findings. These summarize evidence; they do not estimate validated accuracy. Missing flags use their separate original missing rule.

PNG, raw JetAudit CSV, self-contained report HTML (with result images), and the existing private fft-1 session format are saved only to the user's device. Old fft-1 sessions and calibration files remain supported. The reference of 2,672 Jets is project context, not an accuracy claim for an arbitrary photo or region.

The Worker runs the same six Python sources, in the same order, with unchanged inputs and thresholds. Only intermediate rectified/FFT images are now emitted earlier. A failed or cancelled inspection keeps completed FFT output and explicitly leaves the report incomplete.

Run `python scripts/package_fft_ui.py --preview ../imprint-fft-preview` to update the ZIP and deployment checksum. The packager rejects any change to the six frozen algorithm hashes and preserves all other runtime bytes. Serve the preview folder over HTTP; Web Workers require HTTP.

Only interface source, the packaged ZIP, deployment checksum, documentation and synthetic regression evidence belong in the public commit. Never include real photos, manual annotations, private sessions or exported reports.
