"""Grade a pipe design with an independent mean-velocity calculation."""

import hashlib
import json
import math
from pathlib import Path
import sys


SOURCE_SHA256 = "8451159c14253aa8f9e79bb706c74cd811b5a85a066b2295b6bfe9b5e9f6ecb7"


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"Invalid JSON number {value}")


def load_json(workspace, relative_path, digest=None):
    path = workspace / relative_path
    if not path.is_file() or not path.resolve().is_relative_to(workspace):
        raise ValueError(f"Missing or invalid file {relative_path}")
    with path.open("rb") as handle:
        content = handle.read(65_537)
    if len(content) > 65_536:
        raise ValueError(f"File too large {relative_path}")
    if digest and hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest() != digest:
        raise ValueError(f"Input file changed {relative_path}")
    return json.loads(content, object_pairs_hook=unique_object, parse_constant=invalid_constant)


def measure(case, radius_um):
    radius = radius_um * 1e-6
    area = math.pi * radius * radius
    results = {}
    largest_error = 0.0
    for scenario in case["scenarios"]:
        velocity = scenario["flow_m3_s"] / area
        viscosity = scenario["viscosity_pa_s"]
        reynolds = 2 * radius * velocity * scenario["density_kg_m3"] / viscosity
        drop = 8 * viscosity * case["length_m"] * velocity / (radius * radius)
        if reynolds >= 2000 or not scenario["min_drop_pa"] <= drop <= scenario["max_drop_pa"]:
            return None
        results[scenario["id"]] = {"drop_pa": drop, "reynolds": reynolds}
        largest_error = max(largest_error, abs(drop / scenario["target_drop_pa"] - 1))
    return largest_error, results


def expected_design(case):
    catalog = case["catalog"]
    feasible = {}
    for radius in range(catalog["min_radius_um"], catalog["max_radius_um"] + 1, catalog["step_um"]):
        observation = measure(case, radius)
        if observation is not None:
            feasible[radius] = observation
    if not feasible:
        return {"status": "infeasible", "radius_um": None, "max_relative_error": None, "scenarios": {}}
    minimum_error = min(score for score, _ in feasible.values())
    radius = min(radius for radius, (score, _) in feasible.items() if score <= minimum_error + 1e-12)
    score, scenarios = feasible[radius]
    return {"status": "feasible", "radius_um": radius, "max_relative_error": score, "scenarios": scenarios}


def compare(actual, expected, name):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"Incorrect fields in {name}")
        for key, value in expected.items():
            compare(actual[key], value, f"{name}.{key}")
        return
    if type(expected) is float:
        if type(actual) not in (int, float) or not math.isclose(actual, expected, rel_tol=1e-7, abs_tol=1e-10):
            raise ValueError(f"Incorrect numerical value in {name}")
        return
    if type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"Incorrect value in {name}")


def grade(workspace):
    source = load_json(workspace, "pipe-designs.json", SOURCE_SHA256)
    candidate = load_json(workspace, "output/designs.json")
    expected = {"cases": {case["id"]: expected_design(case) for case in source["cases"]}}
    compare(candidate, expected, "designs")
    count = sum(design["status"] == "feasible" for design in expected["cases"].values())
    return {"passed": True, "cases_checked": len(expected["cases"]), "feasible_cases": count}


if __name__ == "__main__":
    try:
        result = grade(Path(sys.argv[1]).resolve())
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        result = {"passed": False, "reason": str(error)}
    print(json.dumps(result, allow_nan=False))
    raise SystemExit(0 if result["passed"] else 1)
