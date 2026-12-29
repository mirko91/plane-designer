# Plane Designer
Manual · version 1.0.0
© 2026 Mirko Malisan · GNU GPL 3.0 license

Plane Designer takes a model aircraft from the idea to an optimized wing and tail, ready in STEP for CAD, CAM and molds. You start from a guided procedure, an example or a photo; the program calculates performance, stability, stall and loads, suggests improvements and lets you try the model in a flight simulator.

!pre
The main window: groups on the left, tabs at the top, key results always visible above the tab.

## Before you use it
**The data are theoretical and experimental.** Performance, stability, strength, servos, center of gravity and flight behaviour are estimates and may be wrong. Verify them by other means before building and flying.

**The user is responsible** for checking the results, for building, testing and flying the model, for the safety of people and property, and for complying with flying, insurance and registration rules. To the extent permitted by law, the author is not liable for damage arising from the program, its results or the exported files.

These terms are shown at the first start: the program does not open unless you accept them.

## Installing and starting
You need Python 3.11 to 3.14 (python.org) and, the first time only, an internet connection to download the libraries. After that the program works offline and sends no data.

| System | How to start |
|---|---|
| macOS | double-click avvia.command. If the system blocks it: open Terminal, type bash and a space, drag the file in and press Return |
| Windows (experimental) | double-click avvia.bat |
| Linux (experimental) | sh avvia.sh from the program folder |

The author has not tested the program on Windows and Linux; USB transmitter and sound work on macOS only.

At the first start choose the language and accept the terms. You can change the language later in the **Language** menu; it applies from the next start. Projects open in any language.

## Your first model
1. **File > New guided model:** choose the type of model, dimensions and airfoils. At the end the program optimizes wing, tail and control surfaces and shows the comparison with a typical model.
2. Read the **warnings** above the tabs. **Fix** tries to correct the problem and tells you what changed; if it cannot, the project stays as it was.
3. Adjust the dimensions on the left: the results update by themselves.
4. Try the model in the **Simulator** and in **Flight tests**.
5. Export the **STEP** file of wing and tail.

!guida
The guided model.

Model types: thermal, RES and fast slope gliders, motor gliders, aerobatic models, trainers, warbirds, EDF jets, swept flying wings and planks.

**File > New model from photo or drawing** derives the project from a top view and, if you have one, a side view. Mark two points a known distance apart, drag the nodes onto the outlines and choose whether to keep the shape or optimize it. For an existing model you get the recommended center of gravity and the ballast it needs.

## The tabs
| Group | Tabs |
|---|---|
| Model | 3D view, Comparison |
| Wing | Drawing, Airfoils, Optimize, Control surfaces |
| Body | Fuselage, Tail, Motor |
| Performance | Polars, Turn |
| Analysis | Stall, Wind tunnel, Stability, Inner flaps (tailless only) |
| Structure | Spar, Loads, Servos |
| Flight | Simulator, Flight tests, Radio, Calibration |

**Next**, at the top right, goes through them in order. ⌘1 … ⌘7 (Ctrl on Windows and Linux) open the groups. The button next to the project name shows or hides the dimensions.

## Wing
!dis
The wing drawing.

- **Drawing:** trapezoidal, curved or hand-drawn planform, also traced over an image. Reads and saves PlanformCreator2 files.
- **Airfoils:** over 2000 airfoils to compare, optimize and combine. **Change airfoil** suggests the best ones for the size of your model.
- **Optimize:** **Optimize everything** chooses planform, twist, tail and static margin together for the mission. Span and root airfoil stay yours. The new shape is drawn over the original one.

!ott
Optimizing the whole model.

### Control surfaces
Move the controls and look at the section at the hinge: the point where the moving part touches the fixed one is shown in red. **Optimize the control surfaces** looks for the depth, length and throw of ailerons, flaps, elevator, rudder and airbrakes, with the servo arms.

**Ailerons follow the flaps**, in the flap and aileron box, decides whether the whole trailing edge or only the flaps move in the flight phases. On landing only the flaps go down.

!mob
Control surfaces: controls, free travel and section at the hinge.

## Fuselage, tail and motor
The **fuselage** is an aerodynamic indication: typical shapes, internal components, center of gravity and ballast. In the motor box the landing gear can be fixed, retractable (drag only when extended) or absent.

The **tail** can be conventional, T or V, with trapezoidal, elliptical or spline outline; canards and flying wings are supported too. The tab gives building dimensions, incidence and neutral point.

The **motor** drives a propeller or a ducted fan. **Suggest a power system** looks for the lightest combination for the thrust you want.

## Analysis and structure
!sta
Where and when the stall begins.

- **Stall:** the wing is colored by how close it is to the stall, with starting point, angle of attack and speed.
- **Wind tunnel:** streamlines, forces, vortices and pressure on the airfoil.
- **Stability:** how the model responds by itself to a disturbance, and what to change. You can try a center of gravity without touching the project.
- **Inner flaps:** on tailless models, how long the flaps must be so that the nose does not move, and the butterfly settings.
- **Spar, Loads, Servos:** spar caps, joiner, flutter, allowed loads and minimum servo torque. Fuselage, tail and control surfaces are not checked.

!gal
The wind tunnel.

## Simulator
It is meant for judging performance, stability, stall and the effect of center of gravity and wing loading, with the same physics as the other tabs.

!sim
The simulator on the slope.

| Key | Effect |
|---|---|
| Space, R | fly or pause, restart |
| Arrows | ailerons and elevator (↓ pulls) |
| A D | rudder |
| W S | throttle |
| F | flaps |
| B | airbrakes or butterfly |
| G | retractable gear |
| T | release the line |
| Q E | center of gravity forward and back |
| C, + − 0 | view and zoom |

- **Assisted** helps you fly; **Direct** leaves the model as it is and is the right mode for judging it.
- **Throws:** normal, large or full (the whole mechanical travel).
- Start in flight, by hand, from the ground, by winch or bungee, over flat land or on a slope. A timed F3F course is included.
- Weight and center of gravity can be changed while you fly.
- **USB transmitter (macOS):** connect it in joystick mode, then open **Channels and calibration…**. You can also assign switches and a flap potentiometer.

**Flight tests** repeats the same inputs with three centers of gravity or three wing loadings and compares glide, stability, turn, stall and roll.

**Radio** gives throws, differential and flight phases on a PDF sheet. **Calibration** corrects the calculation with measured glides and weights.

!prv
Flight tests on three versions.

## Exporting
| Item | Purpose |
|---|---|
| Model in STEP | wing and tail as smooth solids, whole or with separate control surfaces |
| Molds in STEP | two negative mold halves for each surface, with flanges and pin holes |
| Plugs in STEP | two positive half models for laminating the molds, with through holes for the pins or without |
| STL and DXF | solid parts; sections and planform 1:1 |
| Airfoils .dat and polars CSV | for other programs, XFLR5 included |
| AI Foam Cut | project for hot-wire cutting |

!stampo
Exporting the molds.

Always check the dimensions in the file before cutting, printing or milling.

## How it calculates
Airfoil polars are calculated by **NeuralFoil**. Wing and tail are calculated with the program's **own vortex lattice method (VLM), modelled on XFLR5**; the program contains no XFLR5 code. Viscous drag is read from the polars at the Reynolds number of each wing strip.

The curved planform follows the method of **PlanformCreator2** by jxjo.

**Main limits:** beyond the stall the forces are estimates; the lattice does not see the fuselage or interference; butterfly, airbrakes and strongly lowered flaps are approximate; masses are typical values until you enter yours. Make the first flight with a cautious center of gravity and in easy conditions.

## License
Plane Designer is free software under the GNU GPL 3.0: you may use, study, modify and redistribute it. Anyone who redistributes it, modified or not, keeps the same license, the source code available and the author's name. The full text is in the LICENSE file; libraries and acknowledgements are in NOTICE.md.
