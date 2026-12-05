"""Freeze synthetic Agent Gym tracking cases for this standalone task."""

import gzip
import hashlib
import json
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "benchmarks" / "tracking-3d"
sys.path.insert(0, str(SOURCE))

from build_robustness_fixtures import definitions
from constant_velocity import track_constant_velocity


def fixture(spec):
    ids = [f"obs-{i:03d}" for i in range(len(spec["rows"]))]
    case = {
        "metadata": {"voxel_spacing_um_xyz": spec["spacing"], "frame_times_s": spec["times"]},
        "detections": [
            {"id": ident, "frame": frame, "xyz_voxel": xyz}
            for ident, (frame, xyz) in zip(ids, spec["rows"])
        ],
        "max_speed_um_s": spec["speed"],
        "max_missing_frames": spec["missing"],
    }
    groups = {frozenset(ids[i] for i in group) for group in spec["groups"]}
    return case, groups


def evaluate(data):
    tracks = track_constant_velocity(
        {key: data[key] for key in ("metadata", "detections")},
        max_speed_um_s=data["max_speed_um_s"],
        max_missing_frames=data["max_missing_frames"],
    )
    return {"tracks": tracks}


def freeze():
    cases = []
    for spec in definitions():
        if spec["case_id"] == "crossing_identity_switch":
            # The first crossing occurs before two observations establish a velocity.
            continue
        data, groups = fixture(spec)
        result = evaluate(data)
        actual = {frozenset(row["id"] for row in track["observations"])
                  for track in result["tracks"]}
        if spec.get("assessment") != "known_limitation" and actual != groups:
            raise ValueError(spec["case_id"])
        cases.append({"name": spec["case_id"], "input": data, "expected": result})

    # The first two positions establish velocity before the tracks cross.
    crossing = {
        "metadata": {"voxel_spacing_um_xyz": [1, 0.5, 2], "frame_times_s": [0, 1, 2, 4]},
        "max_speed_um_s": 2,
        "max_missing_frames": 1,
        "detections": [
            {"id": ident, "frame": frame, "xyz_voxel": [x, 3, 1]}
            for frame, rows in enumerate((
                (("a0", 1), ("b0", 7)),
                (("a1", 3), ("b1", 5)),
                (("b2", 3), ("a2", 5)),
                (("a3", 9), ("b3", -1)),
            )) for ident, x in rows
        ],
    }
    expected = evaluate(crossing)
    partitions = [[item["id"] for item in track["observations"]] for track in expected["tracks"]]
    if partitions != [["a0", "a1", "a2", "a3"], ["b0", "b1", "b2", "b3"]]:
        raise ValueError("The two declared velocities must preserve identity through the crossing")
    for name, rows in (("continued_crossing", crossing["detections"]),
                       ("reordered_crossing", crossing["detections"][::-1])):
        cases.append({"name": name, "input": {**crossing, "detections": rows}, "expected": expected})

    sample, _ = fixture({
        "spacing": [1, 0.5, 2], "times": [0, 1, 4, 6], "speed": 2, "missing": 1,
        "rows": [(2, [6, 1, 1]), (0, [0, 1, 1]), (1, [1, 1, 1]), (3, [8, 1, 1]),
                 (3, [-2, 0, 0]), (0, [-2, 0, 0]), (1, [-2, 0, 0])],
        "groups": [[1, 2, 0, 3], [5, 6], [4]],
    })
    payload = {
        "scope": "synthetic_verification",
        "source_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in (SOURCE / "build_robustness_fixtures.py",
                                       SOURCE / "constant_velocity.py")},
        "cases": cases,
    }
    encoded = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
    (HERE / "cases.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    (HERE.parent / "environment" / "workspace" / "sample.json").write_bytes(
        (json.dumps(sample, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    freeze()
