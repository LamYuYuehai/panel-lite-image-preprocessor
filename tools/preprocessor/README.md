# Image Preprocessor V2.2 — Jet / Drain v3

Image preprocessing and contour inspection run on your device in a Python/WebAssembly Worker. The optional **Jet / Drain v3** classifier also runs locally, using ONNX Runtime Web. Images and annotations are not uploaded for inference. This tool is independent of Studio.

English is the default interface language; Japanese and Simplified Chinese are available in the top-right selector. An explicit language preference is remembered.

## English

1. Import the original photograph and adjust the four ROI corners.
2. Click **Process**. Each run starts from the original import. Inspect the original, preprocessed, binary and contour views.
3. Classification is **Off / Classic** by default. To try the new model, select **Jet / Drain v3 — diagnostic** and explicitly click **Classify** after processing.
4. Jet is blue, Drain red and unknown gray. Text labels accompany the colors. Scores are uncalibrated model scores, not accuracy or proof that an object exists.
5. Compare suggestions against the original. Turning classification off restores Classic coloring; any retained result is explicitly a last diagnostic suggestion. Changing the source, ROI or processing parameters invalidates old suggestions.
6. Export the required current result or contour data. A class suggestion never changes a polygon, its area, the accepted mask, instance labels or a user-confirmed class.

The model was trained on 127 explicitly class-labeled references: 63 Jet and 64 Drain. These references come from one source panel/photo and are development data. **Independent validation accuracy is not established.** Unknown is an abstention, not background. This release does not claim complete Drain detection, automatic boundary confirmation, or recovery of invisible reflection/occlusion detail.

## 日本語

原画像を読み込み、四隅のROIを調整して処理を実行します。分類は初期状態では無効です。処理後に診断用のJet / Drain v3を選び、分類を明示的に実行してください。Jetは青、Drainは赤、未判定は灰色で、文字も併記します。スコアは正解率ではありません。分類候補は輪郭、面積、マスク、インスタンスラベルを変更しません。種類の確認と外縁の確認は別です。同一写真由来の127例で学習した診断候補であり、独立した正解率は未検証です。反射で見えない輪郭を補完しません。

## 简体中文

导入原图，调整四角ROI后点击Process。类别模型默认关闭；处理完成后选择Jet / Drain v3诊断候选，再明确点击分类按钮。Jet蓝色、Drain红色、未知灰色，并同时显示文字。得分不是准确率，也不能证明目标存在。分类建议不改变轮廓、面积、掩膜、实例标签或已确认类别。127个类别参考来自同一照片，尚无独立验证准确率；不承诺完整检出Drain，也不补画反光中不可见的边界。

## Pinned browser assets

- Classic mathematical modules: core `1.4.5`, native photograph body `1.4.3`, Joint tracer `1.0.0`.
- Model: `models/jet-drain-v3/manifest.json`; the model bytes are checked against its pinned SHA-256 before inference.
- Classifier input: EXIF-upright original RGB, source-coordinate context crop, white boundary padding, Pillow bilinear resize to 96 × 96, float32 NCHW / 255.
- Runtime: vendored Pyodide and ONNX Runtime Web `1.31.1`, single-threaded WASM. No CDN or remote model service is needed.
- Runtime/crop parity tests establish numerical portability, not independent detection accuracy. The current browser integration classifies available photographed candidates; it does not turn a class score into existence or boundary supervision.

## Deployment

The GitHub Pages workflow first preserves the existing public Tool Center and other tools, then installs this application into **`_site/tools/preprocessor` only**. `deploy_v22.py` verifies the ordered archive parts, archive SHA, CRC, exact entry list and each file SHA before writing application files. The transport parts contain public code, pinned runtimes, licenses and the cleaned model only. Private photos, annotation libraries, training tensors, native checkpoints and validation screenshots are excluded.

The local learning workspace remains the place for annotation correction and model training. This static page provides inference and contour inspection; it does not run a remote Python training server.
