# Pinned experimental Classic reference

These twelve Python files are byte-for-byte copies of the experimental
`image-preprocessor-v2-python-1.4.5` source, not modifications of the installed
Image Preprocessor page. `manifest.json` pins every SHA-256. The native command
loads this package-relative directory by default and checks the pins again
after processing; `--classic-source` explicitly selects another frozen source.

`imprint_ml/native_process.py` adds a separate invocation-local source-state and
numeric measurement authority from `source_state_adapter.py`. Classic and
Hybrid both pass this adapter. Its source-position reviews preserve IDs and
locations without granting a complete outer polygon, area or instance label.
The original reference kernels are unchanged. No independent physical accuracy
is implied by numerical execution or by a model's score.
