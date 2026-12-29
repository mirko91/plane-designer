# Plane Designer

**English** · [Italiano](README.it.md) · [Deutsch](README.de.md)

Design and optimize the wings and tails of RC model aircraft, then try them in a flight simulator.

![Model and key results](manuale/immagini/en/pre.jpg)

Plane Designer is a desktop app that takes a model aircraft from the idea to an optimized wing and tail, exported as clean STEP files for CAD, CAM and molds. It is made first of all for gliders, and also handles motor gliders, aerobatic models, trainers, warbirds, EDF jets and flying wings. The interface is in English, Italian and German.

> [!WARNING]
> **Theoretical and experimental data.** All results are estimates and may be wrong: verify them before building and flying. The user is responsible for the use of the program and of the model. To the extent permitted by law, there is no warranty and the author is not liable for damage. You accept these terms at the first start.

## What it does

- **Guided start:** from a few dimensions, from an example, or by tracing a photo or a three-view drawing.
- **Optimization:** planform, twist, airfoils, tail and control surfaces together, for the mission you choose; over 2000 airfoils included.
- **Analysis:** polars, stall along the span, stability and natural modes, wind tunnel view, spar, loads and flutter, servos.
- **Flight simulator:** flat field, thermals or slope, winch and bungee, F3F course, USB transmitter (macOS). Its purpose is to judge performance, stability, center of gravity and wing loading.
- **Automatic flight tests** that compare three centers of gravity or wing loadings with identical inputs.
- **Export:** STEP (wing, tail, control surfaces, molds and plugs), STL, DXF, .dat airfoils, CSV polars, AI Foam Cut projects.

## Screenshots

| <img src="manuale/immagini/en/ott.jpg" alt="Optimization" width="420"><br><sub>Optimization</sub> | <img src="manuale/immagini/en/sta.jpg" alt="Stall analysis" width="420"><br><sub>Stall analysis</sub> |
|---|---|
| <img src="manuale/immagini/en/gal.jpg" alt="Wind tunnel" width="420"><br><sub>Wind tunnel</sub> | <img src="manuale/immagini/en/sim.jpg" alt="Simulator" width="420"><br><sub>Simulator</sub> |

![Molds in STEP](manuale/immagini/en/stampo.jpg)

## Getting started

You need [Python](https://www.python.org/downloads/) 3.11 to 3.14. Download this repository (**Code > Download ZIP**), unzip it and open the start file. The first start downloads the libraries and takes a few minutes; after that the app works offline and sends no data.

| System | Start |
|---|---|
| macOS | double-click `avvia.command` |
| Windows | double-click `avvia.bat` (experimental) |
| Linux | `sh avvia.sh` (experimental) |

If macOS blocks the file, open Terminal, type `bash` followed by a space, drag `avvia.command` into the window and press Return. The Windows and Linux start files have not been tested by the author; reports are welcome.

## Manual

[English (PDF)](manuale/Plane-Designer-en.pdf) · [Italiano (PDF)](manuale/Plane-Designer-it.pdf) · [Deutsch (PDF)](manuale/Plane-Designer-de.pdf). Technical notes on methods and limits, in Italian: [LEGGIMI.md](LEGGIMI.md).

## How it calculates

Airfoil polars are calculated by [NeuralFoil](https://github.com/peterdsharpe/NeuralFoil). Wing and tail are calculated with the program's own vortex lattice method (VLM), modelled on XFLR5; it contains no XFLR5 code. The curved planform follows the method of [PlanformCreator2](https://github.com/jxjo/PlanformCreator2) by jxjo.

## License and credits

© 2026 Mirko Malisan. Free software under the [GNU GPL 3.0](LICENSE): you may use, study, modify and share it. If you distribute it or a modified version, keep the same license, make the source code available and keep the author's name. Libraries and acknowledgements are in [NOTICE.md](NOTICE.md).
