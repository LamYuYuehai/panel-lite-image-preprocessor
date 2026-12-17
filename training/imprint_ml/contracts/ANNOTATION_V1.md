# Annotation and supervision contract v1

The validator is `imprint_ml.contracts.annotations.validate_annotation`. It uses
only the Python standard library. `AnnotationError` means a source, state or
geometry inconsistency. Extra UI metadata is permitted; extra client `validMask`,
`acceptedByUser` and authority flags never confer training or measurement rights.

An annotation document contains:

```json
{
  "schema_version": "imprint-annotation-v1",
  "photo_id": "photo1",
  "source_pixel_sha256": "64 lowercase hexadecimal characters",
  "coordinate_space": "source",
  "revision": 1,
  "annotation_status": "draft",
  "provenance": {"source": "unresolved", "actor": "local-user"},
  "instances": [], "regions": [], "ignore_regions": []
}
```

Geometry uses EXIF-upright original source pixel centers, before the rectification
transform. Pixel centers are `(0,0)` through `(width-1,height-1)`. Geometric polygon
vertices can lie on half-pixel image limits; a frame-truncated object remains
explicitly truncated. Coordinates must never be browser display coordinates.
The dataset records `H`, `H_inverse`, rectified size, crop offset and scale 1.

An instance retains its stable `instance_id`, a separate `visual_class` and an
unassumed `physical_role`. Its blocks are independently sourced:

```json
{
  "instance_id": "stable-local-id",
  "visual_class": "unresolved", "physical_role": "unknown",
  "presence": {"state": "present", "provenance": {"source": "algorithm_pseudo", "actor": "classic-version"}},
  "center": {"state": "candidate", "xy": [100.0, 80.0], "provenance": {"source": "algorithm_pseudo", "actor": "classic-version"}},
  "outer": {"state": "unknown", "polygon": null, "arcs": [], "provenance": {"source": "unresolved", "actor": "local-user"}},
  "supervision": {"center": true, "foreground": false, "boundary": false}
}
```

- Presence: `present`, `absent`, `unknown`, `unobservable`.
- Center: `confirmed`, `candidate`, `unknown`; a confirmed center requires a real
  human confirmation source.
- Outer: `complete`, `candidate_complete`, `partial`, `unknown`, `unobservable`,
  `truncated`. Only the first two carry a closed `polygon`. `complete` requires
  traceable human/user confirmation. `candidate_complete` can only be diagnostic
  pseudo supervision until confirmed. Invalid/self-touching full polygons are
  rejected, never replaced by a hull or generated circle.
- Partial boundary: `outer.arcs=[{points,provenance}]`; each arc stays open. A
  visible source footprint may be preserved separately as
  `observed_source_polygon`. It is not a confirmed complete outer silhouette.
- Optional `inner_body={state,polygon,provenance,review_ready}` retains an
  independent inner appearance. `candidate_complete` and `complete` require a
  finite simple polygon; `complete` requires the same traceable human action as
  other confirmed labels. `unknown` requires `polygon=null`. `review_ready` is
  UI metadata, not confirmation. Its source coordinates and boundary bounds
  follow outer geometry; the service independently checks image bounds. Inner
  confirmation never changes outer state, presence, physical role or per-head
  supervision. v1 targets do not substitute it for outer foreground/boundary.
- `truncated_by_capture=true` and per-patch truncation remain distinguishable.
  Cropping preserves usable pixel labels, but truncated full-instance evaluation
  and center counting are excluded by the documented rule.

Provenance source is exactly one of `human_verified`, `user_accepted`,
`agent_reviewed`, `algorithm_pseudo`, `unresolved`. A Codex visual check is
`agent_reviewed`, never human. A Classic `accepted` polygon is
`algorithm_pseudo`, never user acceptance. Human sources additionally require
`reviewer`, `confirmed_at` and `confirmation={kind:explicit_user_action,
action_id,audit_ref}`. The local server must bind that action to its own audit;
the structural validator cannot authenticate a fabricated imported reviewer.
Editing geometry invalidates the old confirmation for that block.

`candidate_missing_kind=true_missing` is only a draft intention. Actual
`missing_kind=true_missing` requires `presence.absent` and an independently
traceable human/user confirmation. `algorithm_miss` and `not_observable` remain
separate. An algorithm not detecting something never creates absence truth.

Regions have `region_id`, `polygon`, `heads`, `kind`, `provenance`:

- `negative`: only the explicitly reviewed pixels are negative for those heads.
- `complete_review`: all visible instances have been accounted for, with
  `all_visible_instances_annotated=true`; this permits background supervision in
  that region. Known unknown exteriors require explicit foreground/boundary
  ignore regions, not implicit background.
- `ignore` or `unobservable`: disables the selected head masks, even over a
  positive or complete-review label.

Head masks are independent. Center-only knowledge does not produce a filled
foreground target. A partial arc supervises only its measured arc neighborhood,
with no end-to-start segment. Pixels outside all supplied supervision are ignore.
Positive labels are valid only on their positive support unless an explicit
negative/complete-review region also exists. Conflicting positive/negative
labels fail instead of silently overwriting one another.

Canonical training policy is `verified_supervision` or `pseudo_diagnostic`.
`verified_only` is a backward-compatible prepare CLI alias for
`verified_supervision`; `preparation_policy` records that selector. The latter
policy can use explicitly enabled agent/pseudo blocks for diagnostic learning;
it never enables independent accuracy reporting.

The prepared NPZ contains `image` (float32 CHW RGB /255), `image_uint8` (HWC),
`center_target`, `foreground_target`, `boundary_target` (float32 HW),
`valid_center`, `valid_foreground`, `valid_boundary` (bool HW), and a non-pickle
`metadata_json`. `index.json` exposes `samples[{npz,photo_id,panel_id,split}]`.
No-supervision patches are omitted with an explicit skip record.

Probability bundle validation is in `contracts/predictions.py`. The three
`prob_*` maps are finite float32 HW `[0,1]`; their metadata must bind a real
trained checkpoint, positive update count, policy, original rectified RGB SHA,
shape and integer pixel-center convention. Valid provenance does not certify
physical identity or a complete exterior.
