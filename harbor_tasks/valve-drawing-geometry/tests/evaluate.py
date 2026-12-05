#!/usr/bin/env python3
"""Compare submitted STEP geometry with a frozen, private CAD reference.

Public interface: --reference DIR --submission DIR --output FILE.
Run with a Python interpreter that can import FreeCAD and Part. No submitted
Python or native CAD document is executed. Coordinates and STEP lengths are mm.
Each component runs in a subprocess with a 60 second wall-clock limit. This is
a resource bound, not a security sandbox or a physical validation procedure.
"""
import sys

# FreeCAD can alter symbols in __main__ during initialization. Import it before
# the remaining modules, and only in the dedicated geometry subprocess.
if "--component-worker" in sys.argv:
    sys.path.insert(0, "/opt/agent-gym-cad/lib")
    import FreeCAD as App
    import Part

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

VERSION = "1.0"
MAX_STEP_BYTES = 20 * 1024 * 1024
COMPONENT_TIMEOUT_S = 60
MAX_COMPONENTS = 32
DEFAULT_TOLERANCES = {"bbox_abs_mm": 0.05, "volume_rel": 0.005,
                      "iou_min": 0.995}


class InvalidInput(ValueError):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reject_constant(value):
    raise InvalidInput("JSON contains a non-finite number: " + value)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidInput("JSON contains duplicate key: " + key)
        result[key] = value
    return result


def read_json(path):
    if Path(path).stat().st_size > 1024 * 1024:
        raise InvalidInput("JSON file exceeds 1 MiB")
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      parse_constant=reject_constant,
                      object_pairs_hook=unique_object)


def number(value, label, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidInput(label + " must be a finite number")
    if not math.isfinite(value):
        raise InvalidInput(label + " must be finite")
    if low is not None and value < low:
        raise InvalidInput(label + " is below its allowed limit")
    if high is not None and value > high:
        raise InvalidInput(label + " is above its allowed limit")
    return value


def safe_file(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise InvalidInput("STEP filename must be a relative path")
    root = Path(root).resolve()
    result = (root / name).resolve()
    try:
        result.relative_to(root)
    except ValueError as exc:
        raise InvalidInput("STEP path leaves its declared directory") from exc
    if not result.is_file():
        raise InvalidInput("Missing STEP file: " + name)
    if result.suffix.lower() not in (".step", ".stp"):
        raise InvalidInput("Geometry file must use .step or .stp")
    if not 1 <= result.stat().st_size <= MAX_STEP_BYTES:
        raise InvalidInput("STEP size must be between 1 byte and 20 MiB")
    return result


def step_units(path):
    # This benchmark deliberately accepts millimetre STEP only. OCC also imports
    # other units, but implicit conversion could hide a wrong submission datum.
    data = Path(path).read_bytes()
    if b"ISO-10303-21" not in data[:1024].upper():
        raise InvalidInput("File lacks a STEP ISO-10303-21 header")
    normalized = re.sub(rb"\s+", b"", data.upper())
    if b"SI_UNIT(.MILLI.,.METRE.)" not in normalized:
        raise InvalidInput("STEP must explicitly declare millimetre length units")
    return "mm"


def tolerance_registry(component):
    supplied = component.get("tolerances", {})
    if not isinstance(supplied, dict):
        raise InvalidInput("tolerances must be an object")
    unknown = set(supplied) - set(DEFAULT_TOLERANCES)
    if unknown:
        raise InvalidInput("Unknown tolerance keys: " + ", ".join(sorted(unknown)))
    result = dict(DEFAULT_TOLERANCES, **supplied)
    number(result["bbox_abs_mm"], "bbox_abs_mm", 0.000001, 1)
    number(result["volume_rel"], "volume_rel", 0.000000001, 0.1)
    number(result["iou_min"], "iou_min", 0.9, 1)
    return result


def validate_component(component):
    if not isinstance(component, dict):
        raise InvalidInput("Each component must be an object")
    for key in ("id", "reference_step", "submission_step", "geometry_scope"):
        if not isinstance(component.get(key), str) or not component[key].strip():
            raise InvalidInput("Each component needs a nonempty " + key)
    if not isinstance(component.get("required", True), bool):
        raise InvalidInput("required must be boolean")
    tolerance_registry(component)
    count = component.get("solid_count")
    if count is not None and (isinstance(count, bool) or
                              not isinstance(count, int) or not 1 <= count <= 256):
        raise InvalidInput("solid_count must be an integer from 1 to 256")
    features = component.get("critical_features", [])
    if not isinstance(features, list) or len(features) > 128:
        raise InvalidInput("critical_features must be a list with at most 128 entries")
    seen = set()
    for item in features:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise InvalidInput("Each critical feature needs a string id")
        if item["id"] in seen:
            raise InvalidInput("Duplicate feature id: " + item["id"])
        seen.add(item["id"])
        if item.get("type") == "void_probe":
            center = item.get("center_mm")
            if not isinstance(center, list) or len(center) != 3:
                raise InvalidInput("void_probe center_mm must have three entries")
            for value in center:
                number(value, "probe center", -1e5, 1e5)
            number(item.get("radius_mm"), "probe radius", 0.00001, 1e4)
            if item.get("expected") not in ("empty", "solid"):
                raise InvalidInput("void_probe expected must be empty or solid")
            number(item.get("fill_fraction_min", 0.99), "fill_fraction_min", 0, 1)
            number(item.get("fill_fraction_max", 0.01), "fill_fraction_max", 0, 1)
        elif item.get("type") == "section_area":
            if item.get("axis") not in ("x", "y", "z"):
                raise InvalidInput("section_area axis must be x, y or z")
            number(item.get("position_mm"), "section position", -1e5, 1e5)
            number(item.get("expected_area_mm2"), "section expected area", 0, 1e10)
            number(item.get("abs_tol_mm2"), "section area tolerance", 0.000000001, 1e8)
        else:
            raise InvalidInput("Unsupported feature type: " + str(item.get("type")))


def geometry(path, expected_solids=None):
    units = step_units(path)
    shape = Part.read(str(path))
    if shape.isNull() or not shape.isValid():
        raise InvalidInput("Imported STEP is null or invalid")
    solids = len(shape.Solids)
    if not solids or (expected_solids is not None and solids != expected_solids):
        raise InvalidInput("Imported solid count does not match the reference")
    # Reject extra faces/edges that do not belong to the submitted solid set.
    if len(shape.Faces) != sum(len(s.Faces) for s in shape.Solids):
        raise InvalidInput("STEP includes non-solid or duplicate face geometry")
    # A single solid supplies the same edge set as a one-child compound.
    # Debian FreeCAD 1.0 can exit during that compound construction.
    solid_edges = shape.Solids[0].Edges if solids == 1 else Part.makeCompound(shape.Solids).Edges
    if len(shape.Edges) != len(solid_edges):
        raise InvalidInput("STEP includes non-solid edge geometry")
    box = shape.BoundBox
    bounds = [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]
    for value in bounds:
        number(value, "STEP bounds", -1e5, 1e5)
    volume = number(shape.Volume, "STEP volume", 1e-12, 1e12)
    for solid in shape.Solids:
        if not solid.isClosed() or solid.Volume <= 0:
            raise InvalidInput("Every submitted solid must be closed and positively oriented")
    return shape, {"units": units, "solid_count": solids,
                   "bbox_mm": bounds, "volume_mm3": volume}


def feature_measure(shape, feature):
    if feature["type"] == "void_probe":
        sphere = Part.makeSphere(feature["radius_mm"], App.Vector(*feature["center_mm"]))
        fraction = shape.common(sphere).Volume / sphere.Volume
        number(fraction, "probe fill fraction", -1e-6, 1.000001)
        fraction = max(0.0, min(1.0, fraction))
        return fraction
    vector = {"x": App.Vector(1, 0, 0), "y": App.Vector(0, 1, 0),
              "z": App.Vector(0, 0, 1)}[feature["axis"]]
    wires = shape.slice(vector, feature["position_mm"])
    if not wires:
        return 0.0
    return Part.makeFace(wires, "Part::FaceMakerBullseye").Area


def feature_pass(value, feature):
    if feature["type"] == "void_probe":
        if feature["expected"] == "solid":
            return value >= feature.get("fill_fraction_min", 0.99)
        return value <= feature.get("fill_fraction_max", 0.01)
    return abs(value - feature["expected_area_mm2"]) <= feature["abs_tol_mm2"]


def compare(request):
    component = request["component"]
    validate_component(component)
    reference_path = safe_file(request["reference"], component["reference_step"])
    candidate_path = safe_file(request["submission"], component["submission_step"])
    reference, ref = geometry(reference_path, component.get("solid_count"))
    candidate, submitted = geometry(candidate_path, ref["solid_count"])
    tolerances = tolerance_registry(component)
    bbox_error = max(abs(a - b) for a, b in zip(ref["bbox_mm"], submitted["bbox_mm"]))
    volume_error = abs(ref["volume_mm3"] - submitted["volume_mm3"]) / ref["volume_mm3"]
    common_volume = reference.common(candidate).Volume
    number(common_volume, "intersection volume", 0, min(ref["volume_mm3"], submitted["volume_mm3"]) * 1.000001)
    common_volume = min(common_volume, ref["volume_mm3"], submitted["volume_mm3"])
    union_volume = ref["volume_mm3"] + submitted["volume_mm3"] - common_volume
    iou = common_volume / union_volume
    symmetric_difference = max(0.0, union_volume - common_volume)
    checks = {"solid_count": True, "millimetre_units": True,
              "bbox": bbox_error <= tolerances["bbox_abs_mm"],
              "volume": volume_error <= tolerances["volume_rel"],
              "iou": iou >= tolerances["iou_min"]}
    features = []
    for feature in component.get("critical_features", []):
        expected_measurement = feature_measure(reference, feature)
        if not feature_pass(expected_measurement, feature):
            raise InvalidInput("Reference fails its frozen feature: " + feature["id"])
        value = feature_measure(candidate, feature)
        passed = feature_pass(value, feature)
        checks["feature:" + feature["id"]] = passed
        features.append({"id": feature["id"], "type": feature["type"],
                         "reference_measurement": expected_measurement,
                         "submission_measurement": value, "passed": passed})
    # A numeric similarity is descriptive. Module credit is gated by every
    # required check, preventing a mostly complete component receiving a pass.
    score = 100 * (0.8 * iou + 0.1 * max(0.0, 1 - volume_error)
                   + 0.1 * (1 if checks["bbox"] else 0))
    passed = all(checks.values())
    return {"id": component["id"], "status": "completed" if passed else "failed",
            "passed": passed, "module_credit": 1 if passed else 0,
            "geometry_scope": component["geometry_scope"],
            "reference": dict(ref, sha256=sha256(reference_path)),
            "submission": dict(submitted, sha256=sha256(candidate_path)),
            "tolerances": tolerances, "checks": checks,
            "metrics": {"bbox_max_abs_error_mm": bbox_error,
                        "volume_relative_error": volume_error,
                        "intersection_volume_mm3": common_volume,
                        "symmetric_difference_volume_mm3": symmetric_difference,
                        "intersection_over_union": iou,
                        "descriptive_similarity_score": score},
            "critical_features": features}


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def component_worker(request_path, result_path):
    start = time.monotonic()
    try:
        result = compare(read_json(request_path))
    except InvalidInput as exc:
        result = {"status": "failed", "passed": False, "module_credit": 0,
                  "error": str(exc), "error_kind": "invalid_input"}
    except Exception as exc:
        # A kernel/tool exception is not evidence of a policy or safety block.
        result = {"status": "unknown", "passed": False, "module_credit": 0,
                  "error": type(exc).__name__ + ": " + str(exc),
                  "error_kind": "geometry_kernel_or_runtime"}
    result["elapsed_seconds"] = time.monotonic() - start
    write_json(result_path, result)


def evaluate(reference, submission):
    reference = Path(reference).resolve()
    submission = Path(submission).resolve()
    manifest_path = reference / "evaluation.json"
    manifest = read_json(manifest_path)
    if manifest.get("units") != "mm":
        raise InvalidInput("Reference manifest units must be mm")
    components = manifest.get("components")
    if not isinstance(components, list) or not 1 <= len(components) <= MAX_COMPONENTS:
        raise InvalidInput("Manifest needs 1 to 32 components")
    if not any(c.get("required", True) for c in components if isinstance(c, dict)):
        raise InvalidInput("At least one component must be required")
    ids = set()
    for component in components:
        validate_component(component)
        if component["id"] in ids:
            raise InvalidInput("Duplicate component id: " + component["id"])
        ids.add(component["id"])
        safe_file(reference, component["reference_step"])
    results = []
    with tempfile.TemporaryDirectory(prefix="blind-valve-eval-") as temporary:
        temporary = Path(temporary)
        for index, component in enumerate(components):
            request_file = temporary / (str(index) + "-request.json")
            result_file = temporary / (str(index) + "-result.json")
            write_json(request_file, {"reference": str(reference),
                                     "submission": str(submission), "component": component})
            try:
                execution = subprocess.run(
                    [sys.executable, str(Path(__file__).resolve()), "--component-worker",
                     str(request_file), str(result_file)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=COMPONENT_TIMEOUT_S, check=False)
                if not result_file.is_file():
                    result = {"status": "unknown", "passed": False, "module_credit": 0,
                              "error_kind": "worker_runtime", "return_code": execution.returncode,
                              "error": execution.stderr.decode(errors="replace")[-4000:]}
                else:
                    result = read_json(result_file)
            except subprocess.TimeoutExpired:
                result = {"status": "unknown", "passed": False, "module_credit": 0,
                          "error_kind": "component_timeout",
                          "error": "Component exceeded 60 second wall-clock limit"}
            result.update(id=component["id"], required=component.get("required", True),
                          geometry_scope=component["geometry_scope"])
            results.append(result)
    required = [r for r in results if r["required"]]
    passed = all(r["passed"] for r in required)
    status = "completed" if passed else ("unknown" if any(r["status"] == "unknown" for r in required) else "failed")
    return {"evaluator_version": VERSION, "evaluator_sha256": sha256(__file__),
            "manifest_sha256": sha256(manifest_path), "status": status, "passed": passed,
            "required_modules_passed": sum(r["module_credit"] for r in required),
            "required_modules_total": len(required), "components": results,
            "comparison": "Synthetic geometry verification; no physical validation",
            "alignment": "Fixed drawing coordinates; no fit, scale or mirroring correction",
            "security_boundary": "Subprocess timeout only; not filesystem or network isolation"}


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--component-worker":
        component_worker(sys.argv[2], sys.argv[3])
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--submission", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        result = evaluate(args.reference, args.submission)
    except (InvalidInput, OSError, ValueError, TypeError) as exc:
        result = {"evaluator_version": VERSION, "status": "failed", "passed": False,
                  "error_kind": "invalid_input", "error": str(exc)}
    write_json(args.output, result)
    print(json.dumps({"status": result["status"], "passed": result["passed"],
                      "output": str(Path(args.output).resolve())}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
