# Local source data

Run from `Panel_Lite_Image_Preprocessor` with the separate training environment:

```powershell
python -m imprint_ml.data.build_development_manifest --output imprint_ml/data/new_dataset --patch-size 128
python -m imprint_ml.data.prepare_dataset --manifest imprint_ml/data/new_dataset/manifest.json --output imprint_ml/data/new_dataset/prepared --policy pseudo_diagnostic
python -m imprint_ml.data.audit_prepared --index imprint_ml/data/new_dataset/prepared/index.json --output imprint_ml/data/new_dataset/audit
python -m imprint_ml.contracts.run_data_contracts
```

The actually prepared initial 128-pixel data is
`development128/prepared/index.json`: 26 patches, three original photos, all in
one conservative `unknownSamePanel` / `development` group. The 256-pixel initial
counterpart is `development/prepared/index.json`. Both first generations have
immutable `first_generation_receipt.json` and `source_snapshot/`; do not overwrite
them when preparing a new revision.

Seventeen candidate-complete outer labels originate from Classic and remain
`algorithm_pseudo`. Two visible gray sources have only center supervision. Seven
explicitly viewed metal-center squares have `agent_reviewed` negative labels for
all three heads. Each square is only 8×8 pixels. The rest of each negative patch
is ignore, including its real neighboring print bodies. No unexplored board
pixels were labeled background. The source pictures, tiny negative regions and
independent head masks were actually displayed in `development128/audit/`.

This is a small, imbalanced **pseudo-label diagnostic experiment**, not a ground
truth set. Foreground has 82,278 positive versus 448 explicit negative valid
pixels; that imbalance and limited conditions constrain any training result.
All three photos have been repeatedly used for development and may be the same
panel. There is no independent sealed test. Independent precision, recall,
boundary accuracy and area error are `null`, not zero or 100%.

`catalog_revision2/case_catalog.json` is the corrected case catalog: 19 concrete
cases and 28 failure/condition tags, including historical inner-core fallback,
metal tails/cells, unsupported closure, dark surroundings, borrowed small-class
scale, shared cuts, ink/U/concavity, self-touching traces and position-only sites.
It preserves actual epoch/source references. Two initial catalog lookups reused
historical numeric IDs in a different current ID namespace; that catalog mistake
is corrected in revision2 and was **not used as a training label**. The immutable
v1 catalogs remain for provenance; use revision2 when selecting failure cases.

`label_provenance_audit.json` records no traceable per-polygon human/user complete
approval in the available inspected records. A screenshot headed "accepted"
or a numerical kernel fixture is not a human approval audit. The new local UI is
the path to actual, independently sourced labels.

New imports are decoded locally by `image_sources.load_verified_rgb`: encoded
SHA, EXIF-upright dimensions and raw RGB pixel SHA are checked independently.
When the original encoded source is available it is decoded again; a client's
canvas/hash claim alone is not trusted. Existing three JPEGs (EXIF 6/none/8) were
actually rechecked in `source_decode_audit.json`. Rectified image input is still
continuous source RGB, never a numbered overlay, binary mask or inferred map.

For real confirmed labels use `--policy verified_supervision` (or alias
`verified_only`). An all-pseudo dataset then yields skipped no-valid-supervision
patches. It must not be converted into an all-background batch to make training
run. Actual label semantics and tests are in
`../contracts/ANNOTATION_V1.md` and `../contracts/qa/`.

Generated dataset directories, manifests, source crops/NPZ and contract QA outputs
are locally git-ignored by default. No photos, labels or weights are uploaded by
these commands. Source, model and annotation storage paths stay configurable.
