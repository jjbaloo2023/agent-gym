"""Freeze synthetic Agent Gym registration cases for this standalone task."""

import gzip
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "benchmarks" / "microscopy-qc"
sys.path.insert(0, str(SOURCE))

from build_robustness_fixtures import build
from registration_diagnostics import describe_registration


def summarize(report):
    summary = {key: report[key] for key in (
        "shape_zyx", "spacing_zyx_um", "best_candidate_index",
        "runner_up_candidate_index", "exact_minimizer_indices", "near_minimizer_indices",
    )}
    summary["candidates"] = [
        {**{key: row[key] for key in (
            "displacement_zyx_voxels", "displacement_zyx_um",
            "reference_crop_zyx", "moving_crop_zyx", "residual_mse", "rank",
        )}, "overlap_voxels": row["support_numerator"]}
        for row in report["candidates"]
    ]
    summary["decision"] = report["legacy_decision"]
    return summary


def evaluate(data):
    return describe_registration(
        data["reference_volume"], data["moving_volume"],
        data["spacing_xyz_um"][::-1], radius=data["radius"],
    )


def freeze():
    with TemporaryDirectory() as name:
        fixtures = Path(name) / "fixtures"
        build(fixtures)
        manifest = json.loads((fixtures / "manifest.json").read_bytes())
        cases = []
        for item in manifest["cases"]:
            data = json.loads((fixtures / item["input_file"]).read_bytes())
            truth = json.loads((fixtures / item["reference_file"]).read_bytes())
            report = evaluate(data)
            candidates = report["candidates"]
            decision = report["legacy_decision"]
            if truth["expected_outcome"] == "recover":
                if decision["displacement_zyx_voxels"] != truth["truth_displacement_zyx_voxels"]:
                    raise ValueError(item["case_id"])
            elif truth["expected_outcome"] == "needs_input":
                if decision["reason"] != truth["expected_reason"]:
                    raise ValueError(item["case_id"])
            else:
                hidden_shift = truth["truth_displacement_zyx_voxels"]
                truth_row = next(row for row in candidates
                                 if row["displacement_zyx_voxels"] == hidden_shift)
                if truth_row["admitted"]:
                    raise ValueError(item["case_id"])
            cases.append({"name": item["case_id"], "input": data, "expected": summarize(report)})
    for name, radius, reference, moving in (
        ("zero_radius", 0, [[[1, 4]]], [[[2, 4]]]),
        ("empty_candidate_support", 1, [[[2, 5, 3]]], [[[1, 2, 5]]]),
    ):
        case = {
            "axes": "ZYX", "radius": radius, "spacing_xyz_um": [0.25, 0.5, 2],
            "reference_volume": reference, "moving_volume": moving,
        }
        cases.append({"name": name, "input": case, "expected": summarize(evaluate(case))})
    sample = {
        "axes": "ZYX", "radius": 1, "spacing_xyz_um": [2, 0.5, 0.25],
        "reference_volume": [[[3, 1, 7], [2, 9, 5]], [[6, 8, 4], [7, 2, 8]]],
        "moving_volume": [[[0, 3, 1], [0, 2, 9]], [[0, 6, 8], [0, 7, 2]]],
    }
    payload = {
        "scope": "synthetic_verification",
        "source_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in (SOURCE / "build_robustness_fixtures.py",
                                       SOURCE / "registration_diagnostics.py")},
        "cases": cases,
    }
    encoded = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
    (HERE / "cases.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    (HERE.parent / "environment" / "workspace" / "sample.json").write_bytes(
        (json.dumps(sample, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    freeze()
