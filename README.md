# Panel Lite Tools · Lam Panel

## Imprint FFT V1.0 Beta · four-corner inspection workflow

[Open Imprint FFT](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/imprint-fft-v1/) · [Interface source and maintenance](imprint-fft-ui/README.md)

Open a local photo, select the four corners clockwise from top left, refine the existing cell-spacing calibration if the photo scale differs, and generate all three outputs: **FFT waveform**, **defect/deformation map**, and **reliability report**. No separate preview confirmation is required. Each output can be saved locally; the report is a self-contained HTML file with result images. Existing calibration and private fft-1 session files remain supported.

FFT detection formulas and scoring thresholds remain frozen at commit `51f54014e4786f807a65a45c2ca9e7f5e6f254dd`. The user-requested capacity update expands analysis from 2.4 MP / 2400 pixels per side to 32 MP / 8192 pixels per side, changing only preparation/index capacity bounds. The packager verifies every other Python byte against the baseline, and runtime assets remain unchanged. Reliability statistics summarize existing evidence and review gates; they are not validated accuracy. The project reference is 2,672 Jets, and real-photo validation is still ongoing. A failed or cancelled inspection retains completed FFT output and does not issue a completed reliability conclusion. Photos, manual annotations and exported private reports are not published.

Synthetic browser regression verified exact parity of all four audit CSVs, geometry and edge samples, together with exports, legacy restore, three languages and a 390px layout. [Validation summary](validation/imprint-fft-workflow.json).

## Image Preprocessor V2.6 · Neural models and review

- The deployed 3-convolution classifier remains the comparison baseline. A **9-convolution, 121,602-parameter residual candidate** transfers its trained weights without changing initial predictions. It has **zero new supervised optimizer updates**; this release does not claim an accuracy improvement.
- Real class-contribution maps now explain Jet versus Drain decisions. Every stage summarizes all channels, with shared-scale channel inspection and explicit untrained-residual labels.
- A separate **Neural boundary lab** imports an actually trained U-Net ONNX package, runs overlapping RGB tiles, displays center/foreground/boundary probabilities, and exports mutually exclusive candidate instance labels. No random segmentation model is published.
- The V2.6 local training package supports residual model selection in the existing trilingual UI, preserves source/new-training lineage, and exports browser segmentation packages after training.
- [Open preprocessor](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/) · [Neural boundary lab](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/seg-review.html) · [Local training V2.6](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/Panel_Lite_Training_V26.zip)

The website deployment verifies the unchanged V2.5 runtime archive and then applies a separately hashed V2.6 overlay. Private photographs and annotations are not in the release. Training and validation on additional independent labeled panels are still required before promoting a new model.


[Open the Tool Center](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/) · [CNN 计算说明与跨电脑学习](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/calculation.html)

Browser-based tools for image preprocessing, panel analysis, and GDSII layout viewing. The online Image Preprocessor, GDS Viewer, Panel Plug Layout Optimizer, and Tool Center support Chinese, Japanese, and English.

The legacy three-tool offline release is **2026.12.08-rc2**. It does not include the new optimizer; download its [standalone V1.1.0 ZIP](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/PanelPlugLayoutOptimizer-v1.1.0.zip). Online interface updates are published separately from the offline packages.

## Online tools

| Tool | Open online | Features |
|---|---|---|
| Panel Plug Layout Optimizer V1.1.0 | [Launch](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/) | Stock-limited minimum-cutting / minimum-material comparison, 2D/3D placement, source-strip reuse, installation steps and local PDF/SVG/PNG/CSV/JSON export. [Three-language guide](tools/plug-optimizer/guide.html). |
| Image Preprocessor V2.6 | [Launch](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/) | One-click Classic analysis, learned J/D inference, real CNN feature maps and decision explanation, draft annotation, and computational missing/anomaly review. |
| Panel Lite Studio V5 InteractionFixed | [Launch](https://yuyuehai.github.io/panel-lite-image-preprocessor/tools/studio-v5/) | The existing analysis workspace, canvas interaction, and project import/export. Its original application HTML is preserved inside a separate navigation shell. |
| Lam Panel GDS Viewer | [Launch](https://yuyuehai.github.io/panel-lite-image-preprocessor/tools/gds-viewer/) | GDSII parsing with upstream gdstk in a browser worker, cell hierarchies, layers, 2D layouts and measurements, 3D layer stacks, and stack-configuration import/export. |

The online tools require no Python installation, GitHub sign-in, or local computation server. Application resources are hosted on the same site, without an external CDN, application telemetry, or a remote parsing service. V2.5 optionally uploads user-requested encrypted backups to the GitHub REST API. The GDS Viewer downloads its WebAssembly runtime on first use; layout bytes are processed in the browser worker.

### Language selection

Use the top-right selector to choose Chinese, Japanese, or English. The browser remembers the selected language.

- **Image Preprocessor:** switching language preserves the imported image, ROI, parameters, active view, and processed results. Each processing run starts from the original imported image.
- **GDS Viewer:** switching language preserves the loaded layout, selected cell, layer visibility/colors/opacity, measurement points, 2D view, 3D camera, and layer-stack settings.
- **Panel Plug Layout Optimizer:** switching language preserves all geometry, inventory, templates, solutions, selected installation step, 2D zoom and 3D camera. Project names and IDs retain their original text. The actual templates and target manufacturing dimensions must be verified before field use; default results remain PROVISIONAL.
- **Tool Center:** tool descriptions, navigation, and online/offline instructions change with the selected language.

File names, cell names, and GDS label text retain their original content.

## Panel Plug Layout Optimizer · v1.1.0

[English guide](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/guide.html?lang=en) · [日本語ガイド](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/guide.html?lang=ja) · [中文说明](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/plug-optimizer/guide.html?lang=zh) · [Source / validation](tools/plug-optimizer/README.md)

The new tool is independent of the image analysis tools. Calculation and export stay in the browser, without uploading project data. Its standalone offline ZIP opens directly in Edge, without Python. Default material geometry is provisional, 62 mm conflicts with the supplied margin/gap chain, and large-panel FEASIBLE solutions do not prove global optimality. Multilingual PDF pages embed images; use SVG/CSV/JSON for vector and machine-readable data.

## V2.5 · CNN 计算说明与 GitHub 加密备份

[计算说明 / CNN Guide](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/calculation.html) · [本机训练工具 V2.5 ZIP](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/Panel_Lite_Training_V25.zip)

网页选中轮廓标 J / D → 右侧“GitHub 加密备份 / 取回” → 设置至少 12 位的备份密码 → 粘贴仅此仓库、Contents 读写的 fine-grained token → 加密并回传。原图、稳定编号、人工标注在 Worker 内压缩并 AES-256-GCM 加密，写入 `codex/imprint-data/review-backups`，每次新建备份；密码和 token 不持久保存。

在家打开同一网页 → 查看备份列表 → 输入备份密码并取回，或下载加密包 → 本机训练工具的图像页“导入网页 / GitHub 备份” → 人工核对并“仅确认类型” → 模型训练。取回公开仓库通常无需 token，但必须有解密密码。密码丢失无法恢复。导入不会自动确认、训练或发布模型。新机器训练 ZIP 需 Python 3.14 x64，先运行 setup_training.bat，再运行 run_imprint_learning.bat。

J/D 网络为 96×96 RGB → 16/32/64 通道的 3 层卷积和 ReLU → 全图与中心平均池化 → 128→2 全连接与 Softmax，共 24,610 参数。Classic 继续负责轮廓；本机 U-Net 边界学习为独立模型。详情、交互卷积演示、授权码步骤和验证方法见计算说明。

## V2.4 CNN visualization and one-click analysis

V2.4 adds one-click automatic starting settings and source-bound CNN feature maps for the selected contour. The one-click button preserves the ROI, chooses polarity/photographic scale, bounds large-image analysis size and explicitly runs the published J/D model. CNN maps show actual convolution/ReLU outputs, pooling contributions, logits and threshold decisions, with no pan/zoom inference. Training and automatic record synchronization remain local-only or unimplemented.

The online upgrade keeps Classic as the default and adds the latest manual2000 J/D classifier, the 64-update comparison model and the earlier J/D v3 model. They are diagnostic candidates with no independent accuracy claim. Shift+click or Shift+drag selects up to100 contours for J/D draft labels; Undo reverses the whole batch. Source-coordinate draft geometry and local IndexedDB/JSON backups remain separate from the Classic result. Missing/anomaly calculations propose review locations, never physical confirmations. Full model training remains in the local Python learning workspace. See [V2.4 instructions](tools/preprocessor/README.md).

The historical offline downloads below remain rc2; they are not the V2.4 browser upgrade.

## Downloads and local startup

Download the [2026.12.08-rc2 release](https://github.com/yuyuehai/panel-lite-image-preprocessor/releases/tag/v2026.12.08-rc2):

- [Image Preprocessor ZIP](https://github.com/yuyuehai/panel-lite-image-preprocessor/releases/download/v2026.12.08-rc2/Panel_Lite_Image_Preprocessor.zip)
- [Panel Lite Studio V5 ZIP](https://github.com/yuyuehai/panel-lite-image-preprocessor/releases/download/v2026.12.08-rc2/Panel_Lite_Studio_V5.zip)
- [Lam Panel GDS Viewer ZIP](https://github.com/yuyuehai/panel-lite-image-preprocessor/releases/download/v2026.12.08-rc2/Lam_Panel_GDS_Viewer.zip)
- [All tools: offline bundle](https://github.com/yuyuehai/panel-lite-image-preprocessor/releases/download/v2026.12.08-rc2/Panel_Lite_Tools_Offline.zip)

Extract the ZIP to a writable folder before starting it. Do not run the tools from inside the ZIP. Paths containing Unicode characters, spaces, and parentheses are supported.

- **Standalone Preprocessor / Studio packages:** install Python, then run `START.bat`. The Preprocessor's worker requires HTTP; opening `index.html` directly is not supported.
- **GDS / combined bundle, native local mode:** use Windows x64 with Python 3.14 x64. Run `SETUP_GDS.bat`, then `START.bat`. The included Windows wheels support offline installation with `--no-index`. Python itself is not bundled.
- **GDS / combined bundle, browser mode:** run `START_BROWSER.bat`. Python's standard library serves static files, while the browser's WebAssembly worker handles GDS parsing. This mode does not require installing GDS Python dependencies, but Python is still needed to start the static server.
- The local service binds to `127.0.0.1:8765` and serves the extracted folder. Stop it with **Ctrl+C**. If the port is occupied, use `python server.py 8766`; set `PANEL_BROWSER_ONLY=1` first when using browser mode.
- Native Python mode stores successfully imported layouts in `runtime/gds-viewer/storage`. These files can be removed after stopping the service. Browser mode keeps the current layout in memory; refreshing the page clears it.
- Standalone packages show only their included tool; the combined bundle contains all three. Packages do not recursively include the downloads folder. Local package validation was performed on Windows x64 with Chrome.

The offline ZIPs remain the rc2 release and may differ from the latest online interface and parser limits.

## GDS support and limits

The viewer retains GDSII unit conversion, layer/datatype and label/texttype grouping, cell hierarchies, SREF/AREF references, reflection/rotation/scaling, paths, polygons and holes, zoom/pan/measurement, and 3D layer-stack configuration.

### Current online viewer

- Maximum file size: **25 MB**.
- Maximum expanded elements: **100,000**.
- Maximum expanded vertices: **10,000,000**.
- Maximum reference depth: **64**.
- Parsing time limit: **20 seconds**, excluding initial runtime loading.
- Large layouts use shared contours and placement coordinates. Very small contours use overview markers; zooming restores the original outlines and holes.
- Union area for large layouts is explicitly marked **not computed**; the sum of shape areas is retained.
- The 3D preview has a separate budget of **2,000,000 estimated contour vertices**. Exceeding it returns to 2D; select a smaller cell or configure fewer stack layers.

The original rc2 offline viewer used a **1,000,000-vertex** limit. Later online updates include large-layout support and the multilingual interface.

Cyclic or missing references, invalid records, and absolute angle/magnification STRANS flags are rejected explicitly. NODE/BOX and other incompletely supported records retain parser warnings. OASIS support is not claimed. GDS labels and layer-stack illustrations are not physical simulations.

## Runtime and validation

The browser runtime uses CPython 3.13.2, gdstk 1.0.2, NumPy 2.2.5, Shapely 2.0.7 / GEOS 3.12.1, and the Pyodide 2025_0 ABI. Assets originate from the Pyodide 0.28.2 distribution; its lock file reports `0.28.0.dev0`, as recorded in the build manifest. The original gdstk wrapper and C++ sources come from upstream v1.0.2 and were built with Emscripten 4.0.9.

The rc2 native comparison environment used CPython 3.14.5, gdstk 1.0.2, NumPy 2.5.5, and Shapely 2.2.0 / GEOS 3.14.1. Its 23 synthetic parity cases covered units, hierarchies, arrays, transforms, paths, holes, unions, topology repair, and invalid input, with numerical differences no greater than `1e-12`. Those results describe the tested release and inputs, rather than a guarantee for every layout.

Later online updates were checked with actual browser parsing, multilingual state preservation, 2D measurement, 3D rendering, and large-layout compatibility. Image preprocessing remains limited to preprocessing; the existing Studio calculation modules are preserved.

- [GDS WebAssembly build notes](docs/GDS_WASM_BUILD.md)
- [Browser runtime build manifest](tools/gds-viewer/BUILD-MANIFEST.json)
- [rc2 validation report](validation/REPORT_RC2.md)
- [GDS Viewer instructions in three languages](tools/gds-viewer/README.md)

Third-party licenses remain with the vendored files and runtime archives.

## Maintenance and deployment

1. Add tools under `tools/<id>/`, register their entries in `tools-config.js`, and provide navigation back to `../../`.
2. The offline-release workspace uses `scripts/package.py` to create the four ZIP packages and SHA-256 checksums. Packaging excludes stored user files, caches, credentials, validation data, and nested downloads.
3. Its `scripts/site.py` stages public application files under `dist/site`. Legacy large ZIPs and Windows dependency wheels are distributed through GitHub Releases; the small standalone Plug Optimizer ZIP is hosted with its static tool.
4. Upload release assets and commit the intended public application files. Keep older releases available for rollback.
5. Publish through **Actions → Deploy Panel Lite Tools → Run workflow → main**. GitHub Pages uses the existing GitHub Actions workflow and a public-file whitelist.
6. Verify the deployment result, live files, tool workflows, and release downloads after publishing.

Documentation-only changes to this README appear on the repository page immediately after commit and do not require redeploying the application website.


## 2026-12-16 · New manually corrected J/D model

One-click analysis now uses the **2,000-update manual model**, trained from scratch on the latest **three source photos**: **4,985 Jet + 641 Drain labels**. One unknown label and the earliest encrypted backup were excluded. Class-balanced batches use 16 Jet and 16 Drain examples. The original photos and annotations remain private. Previous models remain selectable. Independent-photo accuracy has not been measured.

[Model card](tools/preprocessor/models/jet-drain-manual2000/model-card.json) · [Download PyTorch checkpoint](tools/preprocessor/models/jet-drain-manual2000/inference.pt) · [CNN calculation guide](tools/preprocessor/calculation.html)
