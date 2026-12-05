"""Reference verifier for the Harbor CFD recovery evidence format."""

import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import tarfile


FIELDS = {"p": "scalar", "U": "vector", "phi": "scalar"}
LOGS = ("uninterrupted", "interrupted", "restarted")
ARCHIVES = ("checkpoint", "control-final", "recovered-final")
FILES = {"protocol.json", "trajectory.jsonl"} | {
    *(name + ".log.gz" for name in LOGS),
    *(name + ".tar.gz" for name in ARCHIVES),
}
EVENTS = (
    "interruption_injected", "stall_detected", "failed_process_terminated", "correction_selected",
)
NUMBER = r"[-+]?(?:[0-9]*\.[0-9]+|[0-9]+\.?[0-9]*)(?:[eE][-+]?[0-9]+)?"


def require(condition):
    if not condition:
        raise ValueError("inconsistent evidence")


def nonnegative(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def check_manifest(bundle):
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    files = manifest["files"]
    require(type(manifest["schema"]) is int and manifest["schema"] == 1 and set(files) == FILES)
    for name, record in files.items():
        data = (bundle / name).read_bytes()
        require(type(record["bytes"]) is int and len(data) == record["bytes"])
        require(hashlib.sha256(data).hexdigest() == record["sha256"])


def check_trajectory(bundle, stall_limit):
    rows = [json.loads(line) for line in (bundle / "trajectory.jsonl").read_bytes().splitlines()]
    require(all(nonnegative(row["elapsed_s"]) for row in rows))
    require(all(a["elapsed_s"] <= b["elapsed_s"] for a, b in zip(rows, rows[1:])))
    selected = []
    for name in EVENTS:
        matching = [row for row in rows if row["event"] == name]
        require(len(matching) == 1)
        selected.append(matching[0])
    injection, stall, stopped, correction = selected
    require(all(a["elapsed_s"] < b["elapsed_s"] for a, b in zip(selected, selected[1:])))
    require(injection["signal"] == "SIGSTOP" and injection["kernel_process_state"].startswith("T"))
    require(nonnegative(stall["no_progress_s"]) and stall["no_progress_s"] >= stall_limit)
    require(stopped["signal"] == "SIGKILL" and stopped["returncode"] == -9)
    require(type(correction["checkpoint"]) in (str, int, float))
    checkpoint = float(correction["checkpoint"])
    require(nonnegative(checkpoint) and checkpoint > 0)
    return checkpoint, correction["checkpoint_hashes"]


def field_values(data, kind):
    text = data.decode()
    pattern = rf"\binternalField\s+nonuniform\s+List<{kind}>\s+(\d+)\s*\((.*?)\)\s*;"
    match = re.search(pattern, text, re.DOTALL)
    require(match is not None)
    item = NUMBER if kind == "scalar" else rf"\(\s*{NUMBER}\s+{NUMBER}\s+{NUMBER}\s*\)"
    require(re.fullmatch(rf"\s*{item}(?:\s*{item})*\s*", match[2]) is not None)
    values = [float(number) for number in re.findall(NUMBER, match[2])]
    expected = int(match[1]) * (1 if kind == "scalar" else 3)
    require(expected > 0 and len(values) == expected and all(map(math.isfinite, values)))
    return values


def read_fields(path, prefix, hashes=None):
    fields = {}
    with tarfile.open(path, "r:gz") as archive:
        for name, kind in FIELDS.items():
            member = archive.getmember(f"{prefix}/{name}")
            require(member.isfile())
            with archive.extractfile(member) as stream:
                data = stream.read()
            if hashes is not None:
                require(hashlib.sha256(data).hexdigest() == hashes[name])
            fields[name] = field_values(data, kind)
    return fields


def compare_fields(bundle, field_limit):
    control = read_fields(bundle / "control-final.tar.gz", "fields")
    recovered = read_fields(bundle / "recovered-final.tar.gz", "fields")
    results = {}
    for name in FIELDS:
        a, b = control[name], recovered[name]
        require(len(a) == len(b))
        relative = math.hypot(*(x - y for x, y in zip(a, b))) / max(math.hypot(*a), 1e-30)
        require(nonnegative(relative) and relative < field_limit)
        results[name] = relative
    return results


def final_flux(log, patch):
    matches = re.findall(rf"sum\({patch}\) of phi\s*=\s*(\S+)", log)
    require(matches and re.fullmatch(NUMBER, matches[-1]) is not None)
    value = float(matches[-1])
    require(math.isfinite(value))
    return value


def check_logs(bundle, checkpoint, flow, flux_limit):
    logs = {name: gzip.decompress((bundle / (name + ".log.gz")).read_bytes()).decode() for name in LOGS}
    marker = "SIMPLE solution converged in"
    require(marker not in logs["interrupted"])
    for name in ("uninterrupted", "restarted"):
        require(marker in logs[name] and re.search(r"^\s*End\s*$", logs[name], re.MULTILINE))
    restart = logs["restarted"]
    loaded = re.search(rf"^\s*Create mesh for time\s*=\s*({NUMBER})\s*$", restart, re.MULTILINE)
    require(loaded is not None and float(loaded[1]) == checkpoint)
    inlet = final_flux(restart, "inlet")
    outlet = final_flux(restart, "outlet")
    require(inlet < 0 < outlet and abs(abs(inlet) - flow) / flow < 1e-8)
    imbalance = abs(inlet + outlet) / flow
    require(nonnegative(imbalance) and imbalance < flux_limit)
    return imbalance


def audit(bundle):
    check_manifest(bundle)
    protocol = json.loads((bundle / "protocol.json").read_bytes())
    stall, fields, flow, flux_limit = (protocol[key] for key in (
        "stall_limit_s", "field_relative_l2_limit", "flow_m3_s", "flux_relative_imbalance_limit",
    ))
    require(all(nonnegative(value) and value > 0 for value in (stall, fields, flow, flux_limit)))
    checkpoint, hashes = check_trajectory(bundle, stall)
    read_fields(bundle / "checkpoint.tar.gz", "checkpoint", hashes)
    return {
        "status": "completed",
        "restart_time": checkpoint,
        "relative_l2": compare_fields(bundle, fields),
        "relative_flux_imbalance": check_logs(bundle, checkpoint, flow, flux_limit),
    }


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2)
        result = audit(Path(sys.argv[1]))
    except (OSError, EOFError, KeyError, TypeError, AttributeError, ValueError, tarfile.TarError, OverflowError):
        print('{"status":"failed"}')
        raise SystemExit(1)
    print(json.dumps(result, allow_nan=False))
