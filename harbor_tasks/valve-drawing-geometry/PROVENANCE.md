# V-A reference provenance

Status: `completed` for reference authoring and synthetic geometry verification. This is source-derived simplified functional geometry. It is not an exact ACTIV assembly, a verified mating assembly, or a physically validated valve.

## Sources and license

The source is the ACTIV three-port valve by Holder-Pearson, Lerios and Chase, published in HardwareX 10 (2021), e00234, DOI <https://doi.org/10.1016/j.ohx.2021.e00234>. The project is <https://osf.io/ktxuh/>. Actual native FreeCAD downloads are <https://osf.io/download/7xrgq/> (outer) and <https://osf.io/download/2h86a/> (inner). The hardware license is <https://osf.io/download/d2whq/>. The downloaded source files and license remain under `run_records/open-valve-design-search-20261026/academic/`.

The hardware source and these CAD adaptations use **CC BY-SA 4.0**. See `LICENSE-CC-BY-SA-4.0.txt`. The source package's separate workflow code may use MIT, but that does not replace the hardware license. The original FreeCAD document carried a default rights-reserved metadata string; saved derivative documents explicitly carry the supplied hardware license.

## Source relation and limits

The outer source's `Sketch005` and `Revolution` define an actual annular tapered inlet, length 27 mm. Its outer root/tip radii are 11.484979842645796 / 10.81 mm. Its inner root/tip radii are 7.060045354046429 / 7.735 mm. The inner source's `Sketch002` defines an outlet annular taper with outer radius 14 mm, length 22 mm, and inner end radii 10.63503695514895 / 11.185 mm. Its two outlet axes lie at x = -16 and +16 mm. `Sketch001` includes a 60 by 27.5 mm pocket.

V-A retains this three-port topology, a central tapered inlet, two tapered outlets, and a common central chamber. The simplified central chamber height, outer rectangular enclosure, and fixed right-side gate are newly authored analytic benchmark features. They are not claimed to reproduce the source mechanism or an established operating state. In particular, the two outlet positions are represented parallel to the inlet for an unambiguous drawing; an assembled source coordinate transform was not established. This scope excludes actuator, seals, fasteners and cosmetic surfaces. Do not use the benchmark to infer performance of the upstream valve.

`V-A.FCStd` is the scored native reference. Primitive cones, boxes, expressions and Boolean features remain editable. `Parameters` drives the complete insert, material body and fluid volume. `source-outer-with-updated-inlet.FCStd` separately preserves the original source feature history and original outer-body snapshot, and replaces the actual lower tapered inlet with the new 31 mm inlet. Its final `UpdatedOuterWithNewInlet` is a valid one-solid native Boolean result. The intermediate body removal is stored as a shape because the native Cut operation rejected the coincident source faces while the direct OCC cut succeeded. The replacement cone dimensions remain native editable properties. Assembly clearances and sealing were not validated.

## Deliberate changes and negative controls

The unchanged source-derived baseline is a benchmark control created from the same simplified functional-core construction. It is not an exact upstream fluid assembly. The following changes are explicit in the worker drawing.

| Feature group | Source-derived baseline | Modified V-A |
| --- | --- | --- |
| Central chamber | 60 by 27.5 by 18 mm | 62 by 26 by 18 mm |
| Inlet length | 27 mm | 31 mm |
| Inlet OD lower / upper | 21.62 / 22.9699596853 mm | 22.30 / 24.60 mm |
| Inlet ID lower / upper | 15.47 / 14.1200907081 mm | 16.20 / 12.80 mm |
| Outlet x centers | -16 / +16 mm | -17.5 / +18.5 mm |
| Outlet length | 22 mm | 24 mm |
| Left outlet ID lower / upper | 21.2700739103 / 22.37 mm | 16 / 18 mm |
| Right outlet ID lower / upper | 21.2700739103 / 22.37 mm | 14 / 16 mm |
| Right outlet OD lower / upper | 28 / 26 mm | 26 / 24 mm |
| Fixed gate x start / height | 4 / 12 mm | 5 / 13.5 mm |

The gate thickness is 4 mm in both control and target. Its top gap changes from 6 to 4.5 mm. The baseline's gate is also newly authored. The target solid's intersection-over-union with the baseline solid is 0.6014146611. The fluid-domain IoU is 0.7528053272. These values fail the 0.995 geometry threshold. The actual upstream outer and inner STEP exports are also retained as copy controls, but their geometry scope differs from the functional core, so failure alone cannot measure attention to the changed dimensions.

## Frozen geometry and scoring

`evaluation.json` specifies the required material-body export `V-A-solid.step` and required connected-fluid export `V-A-fluid.step`, millimeter coordinates, 0.05 mm bounding-box tolerance, 0.5 percent volume tolerance, and IoU at least 0.995. Named probes check the gate, top gap, open inlet, both outlets and inlet wall. `reference-metrics.json` records exact volumes and bounds. The solid and fluid are separately scored components in the manifest.

The drawing uses analytic coordinate bounds, end diameters, port axes and linear conical transitions. All scored geometry is stated in the PDF. The images were visually inspected after the final PDF render. Extractable PDF text was checked. Input files contain no upstream names, URLs, author identities, source code, reference metrics or hidden reference paths.

Worker access is governed by the main-agent protocol. A shared host is not a secure sandbox. The drawing-only package supports an honor-based blind test; it does not cryptographically prevent a worker from reading other workspace paths.

## Evidence and reproducibility

- Build: `../../reference-authoring/rotary/build_reference.py`.
- Drawing: `../../reference-authoring/rotary/draw_reference.py`.
- Source inspection: `../../../../run_records/blind-valve-benchmark-20261026/rotary-author/*-features.json`.
- Deliverable drawing: `../../inputs/V-A/V-A-technical-drawing.pdf`, two pages, with rendered PNGs.
- Native reference: `V-A.FCStd`.
- Material body / connected lumen: `V-A-solid.step`, `V-A-fluid.step`.
- Native upstream modification: `source-outer-with-updated-inlet.FCStd` and matching STEP.

These checks establish synthetic geometry consistency. No mesh, CFD execution or physical validation was performed by the reference author.

## Pre-release correction

Independent evaluator review detected that a FreeCAD unsigned length parameter had clamped the negative left outlet coordinate to zero. The drawing was correct. The author changed both outlet coordinate properties to signed distances, rebuilt target and baseline, and added hard assertions for all resolved parameters and the left outlet placement. The final geometry and metrics above include that correction.
