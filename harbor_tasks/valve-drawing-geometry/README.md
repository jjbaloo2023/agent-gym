# Three-port valve drawing reconstruction

The task ports the frozen V-A drawing, accepted exchange files, reference geometry, and evaluator from the Agent Gym open valve drawing release of 26 October 2026. The drawing dimensions describe an analytic, fixed-gate insert derived from the ACTIV three-port valve by Holder-Pearson, Lerios and Chase. The drawings and CAD retain CC BY-SA 4.0. The evaluator retains its MIT license. Source details appear in [V-A provenance](PROVENANCE.md) and the [ACTIV HardwareX article](https://doi.org/10.1016/j.ohx.2021.e00234).

The agent image contains the drawing and FreeCAD. The separate verifier loads only the submitted STEP artifacts and its frozen reference. The accepted historical reconstruction is the oracle. The grader uses the original solid and fluid criteria, including the 16 local material and clearance probes.

Debian FreeCAD 1.0 can exit during one-child compound construction. The scoring port counts edges directly on the imported single solid, which has the same edge set as the one-child compound. The geometric tests and tolerances follow the original evaluator.

The task measures synthetic drawing-to-geometry agreement. The benchmark uses no mesh, flow solver, physical validation or editability judgment.
