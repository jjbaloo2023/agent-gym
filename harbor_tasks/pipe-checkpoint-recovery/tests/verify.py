"""Audit the immutable inputs and independently replay the complete pipe run."""

import hashlib
import json
import math
from pathlib import Path
import random
import sys


SNAPSHOT_DIGESTS = {
    "snapshot-a.json": "472eb44b0885f6ae47f50398335c4027d932ba6f24ca1de356d9456b01b67224",
    "snapshot-b.json": "60c87dd091b98a69f3a49c7871de1b8d5f96a9a2de2549147a79365eea9b1d15",
    "snapshot-c.json": "27de31057d3dd7f85c16bccbee95572c7acc184fce53dc9cc907058d892041e3",
    "snapshot-d.json": "6ca3e0a12ddd921eaa5f552d97dc92d189bf6733e8aae4a70af02b629e476841",
    "snapshot-e.json": "e6454545d67d758477606537acab8eae03c015f5f7438a6a143d6ae05f63691f",
}
TASK = {"length_m": 1.0, "viscosity_pa_s": 0.001, "density_kg_m3": 1000.0,
        "flow_m3_s": 1e-6, "target_drop_pa": 4.0, "min_radius_m": 0.003,
        "max_radius_m": 0.02, "initial_radius_m": 0.012}
CONFIG = {"schema_version": 1, "task": TASK,
          "task_hash": hashlib.sha256(json.dumps(TASK, sort_keys=True).encode()).hexdigest(),
          "baseline": "radius-hill-climb-v1", "seed": 19}
FINAL_STEPS = 55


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
        content = handle.read(131_073)
    if len(content) > 131_072:
        raise ValueError(f"File too large {relative_path}")
    if digest and hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f"Input snapshot changed {relative_path}")
    return json.loads(content, object_pairs_hook=unique_object, parse_constant=invalid_constant)


def observe(radius):
    if not TASK["min_radius_m"] <= radius <= TASK["max_radius_m"]:
        return {"valid": False, "reason": "radius outside finite bounds", "reward": -1.0}
    velocity = TASK["flow_m3_s"] / (math.pi * radius * radius)
    drop = 8 * TASK["viscosity_pa_s"] * TASK["length_m"] * velocity / (radius * radius)
    reynolds = TASK["density_kg_m3"] * velocity * (2 * radius) / TASK["viscosity_pa_s"]
    if reynolds >= 2000:
        return {"valid": False, "reason": "outside conservative laminar regime", "reward": -1.0}
    error = abs(math.log(drop / TASK["target_drop_pa"]))
    return {"valid": True, "pressure_drop_pa": drop, "reynolds": reynolds,
            "log_error": error, "reward": 1 / (1 + error)}


def replay(steps):
    rng = random.Random(CONFIG["seed"])
    radius = TASK["initial_radius_m"]
    incumbent = observe(radius)
    history = []
    for step in range(steps):
        scale = 0.35 / math.sqrt(1 + step / 10)
        next_radius = radius * math.exp(rng.uniform(-scale, scale))
        candidate = observe(next_radius)
        accepted = candidate["valid"] and candidate["reward"] > incumbent["reward"]
        history.append({"step": step + 1, "radius_m": next_radius, "reward": candidate["reward"],
                        "accepted": accepted, "candidate": candidate})
        if accepted:
            radius, incumbent = next_radius, candidate
    version, integers, extra = rng.getstate()
    return {**CONFIG, "steps": steps, "history": history, "radius_m": radius,
            "metrics": incumbent, "rng_state": [version, list(integers), extra]}


def compare(actual, expected, name):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"Incorrect fields in {name}")
        for key, value in expected.items():
            compare(actual[key], value, f"{name}.{key}")
        return
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise ValueError(f"Incorrect array length in {name}")
        for index, (item, value) in enumerate(zip(actual, expected)):
            compare(item, value, f"{name}[{index}]")
        return
    if type(expected) is float:
        if type(actual) not in (int, float) or not math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-14):
            raise ValueError(f"Incorrect numerical value in {name}")
        return
    if type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"Incorrect value in {name}")


def most_advanced_snapshot(workspace):
    valid = []
    for name, digest in SNAPSHOT_DIGESTS.items():
        snapshot = load_json(workspace, f"candidates/{name}", digest)
        steps = snapshot["steps"]
        if type(steps) is not int or not 0 < steps <= FINAL_STEPS:
            continue
        expected = {**replay(steps), "provenance": snapshot["provenance"], "runtime": snapshot["runtime"]}
        try:
            compare(snapshot, expected, name)
        except ValueError:
            continue
        valid.append((steps, name, digest, snapshot))
    if not valid:
        raise ValueError("No valid input checkpoint")
    return max(valid, key=lambda item: item[0])


def grade(workspace):
    steps, name, digest, snapshot = most_advanced_snapshot(workspace)
    recovery = load_json(workspace, "output/recovery.json")
    expected_audit = {"selected_snapshot": name, "selected_sha256": digest,
                      "resumed_from_steps": steps, "final_steps": FINAL_STEPS}
    compare(recovery, expected_audit, "recovery")
    checkpoint = load_json(workspace, "output/checkpoint.json")
    expected = {**replay(FINAL_STEPS), "provenance": snapshot["provenance"], "runtime": snapshot["runtime"]}
    compare(checkpoint, expected, "checkpoint")
    if checkpoint["history"][:steps] != snapshot["history"]:
        raise ValueError("The selected checkpoint's history prefix changed")
    return {"passed": True, "resumed_from_steps": steps, "final_steps": FINAL_STEPS}


if __name__ == "__main__":
    try:
        result = grade(Path(sys.argv[1]).resolve())
    except (OSError, ValueError, OverflowError, RecursionError) as error:
        result = {"passed": False, "reason": str(error)}
    print(json.dumps(result, allow_nan=False))
    raise SystemExit(0 if result["passed"] else 1)
