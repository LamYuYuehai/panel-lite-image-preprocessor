# Instance evaluation

```powershell
python -m imprint_ml.evaluate_instances --predictions predictions.json --annotation annotation.json --manifest imprint_ml/data/new_dataset/manifest.json --training-manifest actual_training/index.json --output instance_metrics.json
```

API: `evaluate_instances(predictions, annotation, reviewed_regions=None,
matching_rules=None, photo_manifest=None, evaluation_scope=None, training_manifest=None)`; the last three
arguments are keyword-only. Predictions may contain canonical `contours` and
`outerBoundaryReviews`, or `instances` with source-coordinate `center`, `polygon`,
`instance_id` and `visual_class`. Gzipped JSON is supported. Rectified predictions
require the source manifest's `H_inverse`; patch predictions require explicit
`patch_to_source`. A source pixel-hash mismatch fails.

Only traceable human/user labels qualify as truth. Detection TP/FP/FN uses
explicit complete-review/negative center regions; unreviewed pixels and unknown
identities are not implicit background or false negatives. Center-only labels
can evaluate localization without any area/IoU. Complete confirmed exteriors
can evaluate pixel-center raster Mask IoU, source-polygon area error and sampled
point-to-segment boundary distances. Partial confirmed arcs have one-way visible
arc recall/distance only; no invented closing segment or full area.

The matching rule is recorded. It uses a maximum-cardinality, minimum-cost
one-to-one assignment, configurable center distance/Mask-IoU and visual class
rules. Physical roles are not derived from color or size. Duplicate/split/merge
overlap diagnostics use only complete trusted exteriors. Counts, distributions,
per-class and known-condition subsets are reported with their eligible sample
numbers. Center error and boundary distance are source pixels, never physical
calibration accuracy.

Nonowning reviews cannot receive authoritative labels or full area. A review
only contributes a presence claim when explicitly declared; a position locator
is not automatically a completed detection. Unknown/unmeasured review counts and
accepted-outer coverage remain visible. Truncated objects and their corresponding
nearby predictions are excluded from full-instance/center counting by the recorded
rule. Invalid predicted polygons are counted as invalid geometry and have no
fabricated area score. Final geometry also reports crossings, point/line contact
and minimum-gap violations without using constructive buffers.

`reviewed_scope_metrics` can report real confirmed development-label results.
`formal_metrics` stays `null` unless an actual manifest binds the photo to an
independent new panel's sealed `test` split and declares labels independent of
predictions. It additionally reads the actual training manifest, binds its file
SHA-256 to the loaded model's `model_info.dataset_sha256` (or explicitly named
`training_dataset_sha256`/`training_manifest_sha256`), and checks all train and
development panels and original pixel/encoded hashes against the test photo.
Prepared-index records also require matching NPZ SHA and panel/split metadata.
Missing training provenance, unknown training panel identities, reused source
pixels under a renamed panel, or any mismatch withholds formal metrics and
records the reason in `training_test_independence`. This checks declared
acquisition grouping; it cannot authenticate a falsely renamed physical panel.
The same metadata may be at the native command's canonical
`nativeExecution.model_info`. If both canonical locations are present they must
be exactly consistent; disagreement fails closed. Arbitrary aliases or history
fields are not searched for a model binding. This compatibility change does not
change source/rectified/patch coordinates or final/review/position authority.
Merely passing command flags cannot turn a development manifest into such a
test. Historical v1 result files are retained as their actual earlier scope.
The current three-photo pseudo set has no eligible human truth,
so both its formal and trusted-scope accuracy metrics remain `null`.

In source mode, an explicitly present `sourcePartialOuterArcs` list has priority
over working-space `partialOuterArcs`, including when the source list is empty.
Source footprints are never substituted for open exterior arcs. Rectified and
patch wrappers still require their declared transforms and working-space paths;
source-named `finalOuterPolygon`/`contourPoints` cannot silently serve as working
coordinates. When final-path aliases coexist, their source coordinates must agree
within the recorded numerical tolerance (1e-8 pixels), otherwise evaluation fails
closed. A canonical source `coordinateSystem` cannot be redeclared rectified.
Working centers use explicit working-coordinate fields; source-center aliases
must agree after the declared projection and cannot be silently transformed twice.
Partial-only predictions retain localization/open-arc metrics without full area.

Fit-stage `accepted` lists must declare their exact coordinate space and
transform; the actual 384-pixel experiment's local paths are not silently treated
as whole-photo source coordinates. Probability-map-only `prediction.json` is
rejected as an instance result until explicit minimal postprocessing is supplied.
It is never interpreted as an empty detector to manufacture TP/FP/FN values.

The evaluator tests in `test_instance_evaluation.py` use explicit synthetic
exact geometry; their synthetic confirmation records are test fixtures, not a
claim of human annotation of the real photographs. They verify perfect/different
class matching, splits/merges, no-truth/unknown behavior, center-only/partial
exclusion, review authority, invalid geometry, truncation and coordinate mapping.
