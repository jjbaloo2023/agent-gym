# Select pipe radii across operating conditions

Read `pipe-designs.json` in the working directory. Choose a single catalog radius per case. Each scenario for that case uses its own flow, density, viscosity and pressure target. Use the case length with steady, fully developed Newtonian flow through a straight, rigid, circular pipe. Ignore entrance, gravity, roughness and fitting losses. All values use SI units except the catalog bounds and spacing in micrometres. Convert catalog values to metres for the calculations.

The catalog for each case starts at `min_radius_um` and advances by `step_um` up to and including any catalog entry at `max_radius_um`. A radius is feasible if every scenario has a Reynolds number below 2000 and a pressure drop inside that scenario's inclusive `[min_drop_pa, max_drop_pa]` interval. Among feasible radii, minimize the maximum across scenarios of `abs(drop / target - 1)`. If two scores differ by at most `1e-12`, select the smaller radius. Mark a case as infeasible when its catalog contains zero feasible radii.

Write `output/designs.json` with exactly one top-level field named `cases`. Use a JSON object keyed by case ID for that field. Each case value has these four fields.

| Field | Feasible case | Infeasible case |
| --- | --- | --- |
| `status` | `"feasible"` | `"infeasible"` |
| `radius_um` | Selected integer catalog radius | `null` |
| `max_relative_error` | Maximum relative error across scenarios | `null` |
| `scenarios` | Object keyed by scenario ID, each with numeric `drop_pa` and `reynolds` | Empty object |

Keep pressure and Reynolds values accurate to at least eight significant digits. Preserve the input file.
