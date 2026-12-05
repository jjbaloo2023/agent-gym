"""Solve the frozen pipe-design fixture by enumerating the available radii."""

import json
import math
from pathlib import Path
import sys


def solve(case):
    catalog = case["catalog"]
    feasible = []
    for radius_um in range(catalog["min_radius_um"], catalog["max_radius_um"] + 1, catalog["step_um"]):
        radius = radius_um / 1_000_000
        scenario_results = {}
        errors = []
        for scenario in case["scenarios"]:
            flow, viscosity = scenario["flow_m3_s"], scenario["viscosity_pa_s"]
            drop = 8 * viscosity * case["length_m"] * flow / (math.pi * radius**4)
            reynolds = 2 * scenario["density_kg_m3"] * flow / (math.pi * viscosity * radius)
            if reynolds >= 2000 or not scenario["min_drop_pa"] <= drop <= scenario["max_drop_pa"]:
                break
            scenario_results[scenario["id"]] = {"drop_pa": drop, "reynolds": reynolds}
            errors.append(abs(drop / scenario["target_drop_pa"] - 1))
        else:
            feasible.append((radius_um, max(errors), scenario_results))
    if not feasible:
        return {"status": "infeasible", "radius_um": None, "max_relative_error": None, "scenarios": {}}
    best_score = min(score for _, score, _ in feasible)
    radius, score, results = next(item for item in feasible if item[1] <= best_score + 1e-12)
    return {"status": "feasible", "radius_um": radius, "max_relative_error": score, "scenarios": results}


if __name__ == "__main__":
    workspace = Path(sys.argv[1])
    cases = json.loads((workspace / "pipe-designs.json").read_text(encoding="utf-8"))["cases"]
    output = workspace / "output" / "designs.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    designs = {"cases": {case["id"]: solve(case) for case in cases}}
    output.write_text(json.dumps(designs, indent=2, allow_nan=False) + "\n", encoding="utf-8")
