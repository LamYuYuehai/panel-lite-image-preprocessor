# Panel Plug Layout Optimizer v1.1.0 — local release validation

Validated 2026-12-16 in Microsoft Edge on Windows, through a local HTTP site with the production Content Security Policy. Public URL and workflow are checked after publication.

## Results

- 18 computation/export test groups passed, including all 28 small exact-search comparisons, full blocking, 6×6 open areas, proven stock shortage, cuts/loss conservation, source reuse and independent physical-substrate collision rejection.
- Three localization unit groups verify complete translations and placeholder tokens, opaque runtime project text, engineering-number preservation, invalid-locale rejection and deep links with preference storage blocked.
- Twelve browser end-to-end checks passed: four Tool Center cards; all three localized actions; both modes covering 2497/2497 required holes with zero incorrect blocks; state and camera preservation; synchronized 2D zoom and dual 3D; template directions; three-language SVG/CSV/PDF; PNG and comparison PDF; project JSON, archives and reload validation; localized 62 mm conflict and cancellation; guide languages; served offline ZIP; direct file startup; no page exceptions or cross-origin requests.
- Independent PDF parsing found 11 pages per language and 23 pages in the comparison report. Each page contains an embedded image. A Japanese ledger image was visually inspected for CJK names, labels and cut/source data.
- Standalone ZIP integrity and presence of all application, catalog, guide and engine files were verified.

## Default provisional benchmark

| Metric | Minimum Cutting | Minimum Material |
|---|---:|---:|
| Total / open holes | 4116 / 1619 | 4116 / 1619 |
| Required / covered | 2497 / 2497 | 2497 / 2497 |
| Missing / incorrectly blocked | 0 / 0 | 0 / 0 |
| Consumed original strips | 36 | 25 |
| Cutting operations | 222 | 222 |
| Reusable / waste plugs | 1622 / 0 | 191 / 0 |
| Installation steps | 243 | 243 |
| Status | FEASIBLE | FEASIBLE |

These are modeled results with unconfirmed physical templates, not installation approval or a global optimality proof. See the [three-language guide](../tools/plug-optimizer/guide.html) for model limits.

## Reproduce

```
node tools/plug-optimizer/tests.cjs
node tools/plug-optimizer/extra-tests.cjs
node scripts/test-plug-i18n.cjs
node scripts/test-plug-optimizer.cjs
```

Browser regression requires Playwright and Edge for development only. Set `SITE_BASE` to the deployed Tool Center URL to run the same online regression. The product requires no Node/Python service, external CDN or remote solver.

Rebuild the self-contained browser ZIP with `powershell -File scripts/package-plug-optimizer.ps1`.
