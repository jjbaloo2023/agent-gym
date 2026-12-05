"""Grade a submission against one recorded run and generated controls."""

import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile


RECORDED = {
    "status": "completed",
    "restart_time": 50.0,
    "relative_l2": {"p": 1.10357343362047e-14, "U": 4.568823678240716e-15, "phi": 4.498171150174928e-15},
    "relative_flux_imbalance": 3.588879952769186e-09,
}


def write_json(path, value):
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_manifest(root):
    files = {}
    for path in sorted(root.iterdir()):
        if path.name != "manifest.json":
            data = path.read_bytes()
            files[path.name] = {"bytes": len(data), "sha256": digest(data)}
    write_json(root / "manifest.json", {"schema": 1, "files": files})


def fields(pressure, vector, flux):
    return {
        "p": f"internalField nonuniform List<scalar> 2 (\n3\n{pressure}\n);\n".encode(),
        "U": f"internalField nonuniform List<vector> 2 (\n(1 +2e0 2)\n{vector}\n);\n".encode(),
        "phi": f"internalField nonuniform List<scalar> 2 (-2.0e-4 {flux});\n".encode(),
    }


def archive_fields(path, folder, contents):
    with tarfile.open(path, "w:gz") as archive:
        for key, data in contents.items():
            member = tarfile.TarInfo(f"{folder}/{key}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))


def write_log(root, name, text):
    (root / f"{name}.log.gz").write_bytes(gzip.compress(text.encode(), mtime=0))


def write_control(root, mutation):
    root.mkdir()
    protocol = {
        "stall_limit_s": 1.5,
        "field_relative_l2_limit": 0.002,
        "flow_m3_s": 0.0002,
        "flux_relative_imbalance_limit": 0.002,
    }
    pressure = 4.0075 if mutation != "changed_field" else 4.015
    vector = "(0.003 0 0)" if mutation != "nonfinite_field" else "(1e999 0 0)"
    flux = 0.0002002 if mutation != "over_flow_limit" else 0.000201
    control = fields(4, "(0 0 0)", 0.0002)
    recovered = fields(pressure, vector, 0.0002)
    checkpoint_hashes = {key: digest(value) for key, value in control.items()}
    if mutation == "changed_checkpoint":
        checkpoint_hashes["p"] = digest(recovered["p"])
    trajectory = [
        {"elapsed_s": 1, "event": "interruption_injected", "signal": "SIGSTOP", "kernel_process_state": "T (stopped)"},
        {"elapsed_s": 2.5, "event": "stall_detected", "no_progress_s": 1.4 if mutation == "short_stall" else 1.5},
        {"elapsed_s": 3, "event": "failed_process_terminated", "signal": "SIGKILL", "returncode": -9},
        {"elapsed_s": 3.5, "event": "correction_selected", "checkpoint": "125", "checkpoint_hashes": checkpoint_hashes},
    ]
    if mutation == "duplicate_event":
        trajectory.insert(1, trajectory[0])
    (root / "trajectory.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in trajectory), encoding="utf-8",
    )
    write_json(root / "protocol.json", protocol)
    archive_fields(root / "checkpoint.tar.gz", "checkpoint", control)
    archive_fields(root / "control-final.tar.gz", "fields", control)
    archive_fields(root / "recovered-final.tar.gz", "fields", recovered)

    end = "SIMPLE solution converged in 400 iterations\n\nEnd\n"
    write_log(root, "uninterrupted", end)
    write_log(root, "interrupted", end if mutation == "interrupted_converged" else "Time = 135\n")
    loaded = 150 if mutation == "wrong_restart" else 125
    write_log(root, "restarted", (
        f"Create mesh for time = {loaded}\n"
        "sum(inlet) of phi = 12345\nsum(outlet) of phi = 12345\n"
        f"sum(inlet) of phi = -2e-4\nsum(outlet) of phi = {flux}\n{end}"
    ))
    write_manifest(root)
    if mutation == "manifest_mismatch":
        with (root / "trajectory.jsonl").open("ab") as stream:
            stream.write(b" ")
    if mutation is not None:
        return {"status": "failed"}
    return {
        "status": "completed",
        "restart_time": 125.0,
        "relative_l2": {"p": 0.0015, "U": 0.001, "phi": 0.0},
        "relative_flux_imbalance": 0.001,
    }


def same_value(observed, expected):
    if isinstance(expected, dict):
        return type(observed) is dict and set(observed) == set(expected) and all(
            same_value(observed[key], value) for key, value in expected.items()
        )
    if type(expected) is float:
        return type(observed) in (int, float) and math.isclose(observed, expected, rel_tol=1e-4, abs_tol=1e-17)
    return observed == expected


def grade_case(bundle, candidate, expected):
    before = {path.name: digest(path.read_bytes()) for path in bundle.iterdir()}
    identity = {}
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        identity = {"user": 65534, "group": 65534, "extra_groups": []}
    try:
        with tempfile.TemporaryFile() as stdout:
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(candidate), str(bundle)], cwd=candidate.parent,
                stdout=stdout, stderr=subprocess.DEVNULL, timeout=3.0, **identity,
            )
            stdout.seek(0)
            response = json.loads(stdout.read(4097))
        code = 0 if expected["status"] == "completed" else 1
        after = {path.name: digest(path.read_bytes()) for path in bundle.iterdir()}
        return result.returncode == code and before == after and same_value(response, expected)
    except (subprocess.TimeoutExpired, OSError, ValueError, OverflowError):
        return False


def grade(bundle, candidate):
    if candidate.is_symlink() or not candidate.is_file() or candidate.stat().st_size > 131_072:
        return {"submission": False}
    controls = (
        "manifest_mismatch", "short_stall", "duplicate_event", "changed_checkpoint", "wrong_restart",
        "interrupted_converged", "changed_field", "nonfinite_field", "over_flow_limit",
    )
    submission = candidate.read_bytes()
    checks = {}
    for name in ("recorded", "alternate", *controls):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            root.chmod(0o755)
            source = root / "audit.py"
            source.write_bytes(submission)
            source.chmod(0o444)
            case_bundle = root / "bundle"
            if name == "recorded":
                shutil.copytree(bundle, case_bundle)
                expected = RECORDED
            else:
                expected = write_control(case_bundle, None if name == "alternate" else name)
            checks[name] = grade_case(case_bundle, source, expected)
    return checks


if __name__ == "__main__":
    checks = grade(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps({"passed": all(checks.values()), "checks": checks}, indent=2))
    raise SystemExit(0 if all(checks.values()) else 1)
