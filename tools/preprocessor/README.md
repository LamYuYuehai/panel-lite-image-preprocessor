# V2.5 · CNN 计算说明与加密备份

[计算说明](calculation.html) · [本机训练工具](Panel_Lite_Training_V25.zip)

## V2.5 · CNN 计算说明与 GitHub 加密备份

[计算说明 / CNN Guide](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/calculation.html) · [本机训练工具 V2.5 ZIP](https://lamyuyuehai.github.io/panel-lite-image-preprocessor/tools/preprocessor/Panel_Lite_Training_V25.zip)

网页选中轮廓标 J / D → 右侧“GitHub 加密备份 / 取回” → 设置至少 12 位的备份密码 → 粘贴仅此仓库、Contents 读写的 fine-grained token → 加密并回传。原图、稳定编号、人工标注在 Worker 内压缩并 AES-256-GCM 加密，写入 `codex/imprint-data/review-backups`，每次新建备份；密码和 token 不持久保存。

在家打开同一网页 → 查看备份列表 → 输入备份密码并取回，或下载加密包 → 本机训练工具的图像页“导入网页 / GitHub 备份” → 人工核对并“仅确认类型” → 模型训练。取回公开仓库通常无需 token，但必须有解密密码。密码丢失无法恢复。导入不会自动确认、训练或发布模型。新机器训练 ZIP 需 Python 3.14 x64，先运行 setup_training.bat，再运行 run_imprint_learning.bat。

J/D 网络为 96×96 RGB → 16/32/64 通道的 3 层卷积和 ReLU → 全图与中心平均池化 → 128→2 全连接与 Softmax，共 24,610 参数。Classic 继续负责轮廓；本机 U-Net 边界学习为独立模型。详情、交互卷积演示、授权码步骤和验证方法见计算说明。

# Image Preprocessor V2.4 — CNN Visualization and One-click Analysis

V2.4 keeps the Classic workflow, the published J/D classifiers, V2.3 draft annotation and spatial review. It adds actual CNN intermediate feature maps and a one-click starting preset. English, Japanese and Chinese are available. Images stay on the device; no training or account synchronization service is added.

## One-click analysis

Click **One-click analysis** after importing an original photograph. Clicking it before import opens the image picker and starts analysis after the import. It preserves the existing four-corner ROI (full image by default), restores the established contour defaults, enables photographic auto scale, chooses bright/dark polarity from a bounded 256×256 original-ROI sample, and uses one refinement round. A dark preset requires strong discrete-object evidence; uncertain polarity retains the bright starting preset.

Large-image analysis is limited to at most 2 million rectified pixels, with source aspect preserved. Small inputs retain the original analysis dimensions. The label raster uses 2× for at most 0.5 million analysis pixels, otherwise 1×. This lowers memory requirements, but reduced analysis can miss very small features. Exports still refer to original source coordinates. The unchanged Classic pipeline remains responsible for fitting, audits and uncertain boundaries.

The button then explicitly runs the new **manual2000** J/D classifier. When complete, inspect the result and use the missing/anomaly review buttons as needed. These are automatic starting settings, not a guarantee of optimal parameters or scientifically confirmed defects. Manual controls remain available.

## Actual CNN visualization

1. Select a contour or a stable-ID table cell.
2. Open **Show feature maps**. The dedicated explanation Worker loads only now.
3. Inspect the original 96×96 RGB input, all three convolution outputs and their ReLU activations. Click a layer and page through its channels; only eight gallery maps are drawn at a time.
4. Inspect whole-crop and center-region pooling contributions, bias, actual logits, softmax scores and the existing 0.80 score / 0.20 margin gates. Unknown remains abstention. Per-map min/max scaling is displayed; activation brightness is not a defect-location attribution.
5. Export the source-bound CNN explanation JSON if needed.

Explanation graphs expose intermediate tensors from the exact published models. Operators and initializers are unchanged, and the normal classification graphs remain byte-identical to V2.3. Original-RGB crop arithmetic and source verification are shared with normal classification. The viewer does not use canvas overlays, draft geometry or class labels as model input, and does not modify Classic results or saved classes.

Selection is debounced; at most one crop/inference is active and later clicks are coalesced. Four source/model-bound explanation entries and four small crop tensors are cached. Panning and zooming do not trigger inference. Closing the panel terminates its dedicated Worker. Source/result/model changes reject stale responses. Heavy feature buffers and the ONNX runtime are never added to the pan/zoom drawing path.

The visualization interaction is inspired by [CNN Explainer](https://poloclub.github.io/cnn-explainer/). This implementation uses our own source-bound J/D model and inference graphs; it does not substitute the reference site's model or training data.

## Process and classify

1. Import an original photograph, set its four ROI corners and click **Process**. Every processing run starts from the original pixels.
2. Classic remains the default. Optional J/D models load only after you select one and explicitly click **Classify**.
3. **J/D manual corrections · 2,000 updates** uses the latest three manually corrected source photos. The 64-update comparison model remains available. The previous **Jet / Drain v3** model remains selectable for comparison. Turning classification Off stops its use for coloring and spatial prediction; previous suggestions remain visibly inactive.
4. Model suggestions never overwrite a draft class or modify Classic polygons, areas, accepted masks, instance labels or confirmed roles.

The older 64-update comparison model was initialized from the earlier 800-update classifier and trained for 64 further updates on 220 development crops, including retained explicit user class references and unconfirmed agent-reviewed candidates. It remains a **diagnostic candidate**: there is no independent classification-accuracy or cross-panel improvement claim. The new classifier is separate from the local segmentation/Hybrid fitting model.

## Review drafts

- Drag the image to pan; use the wheel to zoom. Choose **Edit draft outline** to drag a closed outline or its vertices. Geometry changes are separate source-coordinate drafts; the original Classic result and masks remain available.
- **Shift+click** toggles an object. **Shift+drag** adds objects whose centers lie in the source rectangle. Select/box mode also supports the rectangle gesture without a keyboard. Every batch is limited to 100; larger selections are refused atomically.
- The four main buttons are **J**, **D**, **Predict missing** and **Predict anomalies**. J/D keys label the entire selection. One Undo reverses the complete batch; Redo reapplies it.
- **Save locally** writes sparse edits to IndexedDB on this device. Reimport the same original and process with the same ROI, parameters and Classic source to restore a matching draft and undo history. Source, ROI, parameter or Classic-module changes prevent applying a mismatched draft.
- **Export drafts** downloads `imprint-browser-review-v1` JSON with source bindings, draft changes and history. Import accepts matching exports only. The original image is not embedded. Browser drafts are unconfirmed and do not automatically enter supervised training.

## Computational missing/anomaly model

The pinned `spatial_review.py` is the same pure calculation used by the local learning workspace. It runs in the existing Python/WebAssembly Worker with an independently verified original RGB hash. Jet and Drain use separate robust affine lattice fits. All known source positions, including unknown classes, block occupied slots. Anomaly proposals use same-class layout, spacing and candidate-geometry deviations.

Inputs use explicit J/D draft labels, retained known roles, and active model suggestions only when that model is enabled. At least 12 reliable same-class points are needed for a supported gap lattice. Sparse, nonperiodic or strongly projective layouts may return unknown or no candidates. Scores are not defect probabilities. A gap can also be a missed detection, occlusion or incomplete sampling. No candidate confirms absence, supplies a new outline or enables training supervision.

Local PyTorch training and the full local learning workspace continue to run on the user's computer. GitHub Pages provides processing, exported-model inference and draft review. It does not host the local Python API, train models, synchronize annotation libraries, or automatically install a model trained elsewhere. Browser draft JSON is a backup/review format and requires a local import adapter plus explicit review before use in supervised training.

## 日本語

Classicを残したV2.4です。診断用J/Dモデルを選択して明示的に分類できます。Shift＋クリック／範囲選択で複数輪郭を選び、J／Dで一括分類します。輪郭のドラッグ編集は独立した下書きで、元のClassic結果は保持されます。欠落・異常の計算候補は原画像で確認してください。下書きは端末に保存・JSONで書き出せます。学習はローカルPython環境で実行し、GitHub Pagesでは行いません。

## 简体中文

V2.4在Classic基础上增加学习分类和复核。选择诊断模型后明确点击分类；Shift多选后按J／D批量标注。轮廓拖动修改单独存为草稿，原Classic结果保持可用。预测缺失／异常使用同类点阵和几何偏离计算，只生成待复核位置，不自动确认真实缺失。草稿保存在当前浏览器，并可导出JSON备份。完整训练继续在本地Python环境运行；浏览器草稿需要本地导入适配和明确审核后才能用于监督训练。

## Publication and verification

Only public program files, pinned runtimes, licenses and cleaned ONNX inference graphs are included. Original photographs, annotation libraries, training tensors, optimizer checkpoints and validation screenshots are excluded. Model doc strings and metadata properties were removed recursively without changing inference graph initializers. Native inference matched the original export exactly on the tested prepared crops.

Actual ONNX Runtime Web 1.31.1 CPU WASM parity covers both published classifiers on 220 prepared development inputs each. Numerical parity is not independent accuracy. The twelve Classic modules are unchanged; the spatial module is SHA-pinned separately. The Pages workflow verifies archive parts, CRC, entry names, byte counts and asset SHAs before installation. The other tools retain their sources.

Release: `v25-manual-model-20261216-1`.

## 2026-12-16 · New manually corrected J/D model

One-click analysis now uses the **2,000-update manual model**, trained from scratch on the latest **three source photos**: **4,985 Jet + 641 Drain labels**. One unknown label and the earliest encrypted backup were excluded. Class-balanced batches use 16 Jet and 16 Drain examples. The original photos and annotations remain private. Previous models remain selectable. Independent-photo accuracy has not been measured.

[Model card](./models/jet-drain-manual2000/model-card.json) · [Download PyTorch checkpoint](./models/jet-drain-manual2000/inference.pt) · [CNN calculation guide](./calculation.html)
