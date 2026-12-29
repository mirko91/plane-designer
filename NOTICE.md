# Plane Designer: notices

Plane Designer, © 2026 Mirko Malisan. Free software under the GNU General Public License, version 3; the full text is in [LICENSE](LICENSE).

**Attribution (additional term under section 7(b) of the GPL v3).** Copies and modified versions must keep the notice “Plane Designer, © 2026 Mirko Malisan” in the documentation and in the legal notices the program shows (“About Plane Designer”).

**Disclaimer (section 7(a)).** Results are theoretical and experimental and must be verified before building and flying. The user is responsible for how the model is built, tested and flown. To the extent permitted by law, the author is not liable for injury, damage or loss. The terms shown at the first start are in `planedesigner/licenza.py`, in Italian, English and German.

## Calculation methods

- Airfoil polars are calculated by **NeuralFoil**.
- Wing and tail are calculated with Plane Designer's own **vortex lattice method (VLM)**, modelled on XFLR5. Plane Designer contains no XFLR5 code.
- The curved wing planform (Bézier chord distribution with a reference line) follows the method of **PlanformCreator2** by jxjo, <https://github.com/jxjo/PlanformCreator2>. Plane Designer also reads and writes its `.pc2` files. The code was written independently; the PlanformCreator2 license is reproduced below with thanks to its author.
- Projects for **AI Foam Cut** are written in its file format; no AI Foam Cut code is included.

## Libraries

They are not included here: the start file downloads them from PyPI, each under its own license.

| Library | License | Used for |
|---|---|---|
| AeroSandbox | MIT | airfoil library (UIUC database) and geometry |
| NeuralFoil | MIT | airfoil polars |
| PySide6 Essentials (Qt) | LGPL 3.0 or GPL 3.0 | user interface |
| pyqtgraph | MIT | charts |
| NumPy, SciPy, pandas, Shapely, contourpy | BSD 3-Clause | numerical calculation |
| cadquery-ocp-novtk (Open CASCADE) | Apache 2.0; Open CASCADE LGPL 2.1 with exception | STEP files |
| CasADi | LGPL 3.0 | installed by AeroSandbox |
| Matplotlib | Matplotlib license (PSF-based) | installed by AeroSandbox |
| tqdm | MPL 2.0 and MIT | installed by AeroSandbox |

All product names belong to their owners and are mentioned only to describe compatibility.

## PlanformCreator2 license

```
MIT License

Copyright (c) 2026 jxjo

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
