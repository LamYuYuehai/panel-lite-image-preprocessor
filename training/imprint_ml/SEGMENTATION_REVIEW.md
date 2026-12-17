# Browser segmentation candidate export

Local segmentation training now appends `export_segmentation_review` when the existing **ONNX export** option is enabled (the default). It uses that run's `training/last.pt` and a real source photo from the frozen training snapshot. The decoded image's encoded SHA-256 must still match that snapshot. The exporter reads the boundary definition from checkpoint metadata; absent or unsupported definitions remain `unverified_or_mixed`.

## Produced files

Under the local task's `jobs/<workspace-job-id>/segmentation_review/` directory:

- `segmentation-manifest.json`: architecture, provenance, heads, pixel normalization, hashes and actual Torch/ONNX numerical comparison.
- `model.onnx`: the trained three-head U-Net weights and computation graph.
- `README.txt`: English, Chinese and Japanese import instructions.

The existing task artifact list prioritizes these files even when hundreds of prepared training patches exist. Download the JSON and ONNX together. The model package does not contain photos, annotations, optimizer state, or executable checkpoint files. Export does not select the candidate as the default model or change Classic results.

## Browser use

1. Open `tools/preprocessor/seg-review.html` from the running website.
2. Use **1 · Import rectified RGB image** with a native-resolution color image after perspective correction. Do not use an overlay screenshot. Match the training ROI and pixel scale. The browser accepts at most 8,388,608 native pixels; for larger images use a smaller review crop without downscaling.
3. Use **2 · Import trained model** and select `segmentation-manifest.json` and `model.onnx` simultaneously.
4. Use **3 · Run neural candidate**. View center, foreground, boundary probabilities and separated candidate boundaries. Every labeled pixel has only one instance owner, which prevents raster overlaps but does not certify detection accuracy or physical area.
5. Download the candidate JSON or current PNG. Optional image-to-source homography adds source coordinates. Without it, coordinates refer to the exact selected image.

The page does not bundle newly trained segmentation weights. A trained local checkpoint is required. With only center or class labels, an outer contour cannot be certified. Unreviewed pixels must stay ignored during training. Independent annotated photos are needed to measure improvement.

## Existing checkpoints

From the training package environment:

```sh
python -m imprint_ml export_segmentation_review --checkpoint path/to/last.pt --image path/to/original.jpg --output segmentation_review --tile-size 256 --overlap 128 --threads 2
```

The output directory must be new or empty. The workflow includes `--expected-image-sha256` automatically; standalone use can provide it when binding to a known original. The server operation never overrides the checkpoint's boundary definition.

Training permits larger or smaller windows than the browser export. The automatic exporter limits its window to 64–512 pixels and threads to at most 16. This changes tiling only; it does not resize source pixels. Both the training window and browser window are retained in the job context.

## Verification scope

`tests/test_segmentation_review_integration.py` exercises the actual workflow builder and CLI dispatch with mocked expensive work, verifies classifier-only behavior and residual architecture forwarding, checks explicit export opt-out, and ensures the package remains downloadable after the artifact limit is reached. No optimizer updates are performed by this integration check. Numerical exporter and WASM parity checks are separate from model accuracy.
