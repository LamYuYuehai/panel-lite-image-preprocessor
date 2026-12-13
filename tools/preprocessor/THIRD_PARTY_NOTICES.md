# Third-party notices

This independent tool includes unmodified scientific runtime libraries and their license texts. Scientific wheel notices are reproduced under `licenses/`. The distributed wheel files retain their `.dist-info` notices and metadata.

- Pyodide 0.29.1: [source and license](https://github.com/pyodide/pyodide/tree/0.29.1). Includes CPython under its PSF license and bundled runtime components under their respective terms.
- NumPy 2.2.5: BSD-3-Clause; [source](https://github.com/numpy/numpy/tree/v2.2.5).
- SciPy 1.14.1: BSD-3-Clause; [source](https://github.com/scipy/scipy/tree/v1.14.1).
- OpenBLAS 0.3.26: BSD-3-Clause; [source](https://github.com/OpenMathLib/OpenBLAS/tree/v0.3.26).
- OpenCV 4.11.0 / opencv-python 4.11.0.86: Apache-2.0 and bundled third-party notices; [OpenCV source](https://github.com/opencv/opencv/tree/4.11.0), [Python packaging](https://github.com/opencv/opencv-python/tree/86).
- Shapely 2.0.7: BSD-3-Clause; [source](https://github.com/shapely/shapely/tree/2.0.7). GEOS uses LGPL-2.1-or-later; see the GEOS license in its wheel and [GEOS source](https://libgeos.org/usage/download/). Shapely source/build instructions and the replaceable WASM wheel are supplied through the listed upstream distribution.
- Pillow 11.3.0 (included development decoder comparison dependency): HPND; [source](https://github.com/python-pillow/Pillow/tree/11.3.0).
- @jsquash/jpeg 1.6.0: Apache-2.0, with Google/Squoosh and MozJPEG notices retained in `vendor/jpeg/LICENSE` and source headers; [source](https://github.com/jamsinclair/jSquash/tree/main/packages/jpeg).

No scientific-library code is represented as original application code. The runtime manifest records exact downloaded URLs and SHA256 digests. `python/PROVENANCE.json` records the mathematical modules copied from the user-supplied handoff. User photographs, accepted-model fixtures and private verification outputs are not included in the public program package.
