"""Grade a self-contained candidate against frozen synthetic cases."""

import argparse
import gzip
import json
import math
import os
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CANDIDATE_UID = 65534
MAX_SOURCE_BYTES = 131072
MAX_OUTPUT_BYTES = 1048576


def read_regular(path, limit):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if path.is_symlink():
        raise ValueError("Expected a regular file")
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Expected a regular file")
        contents = stream.read(limit + 1)
    if len(contents) > limit:
        raise ValueError("File exceeds the byte limit")
    return contents


def mismatch(actual, expected, location="$"):
    if type(expected) is float:
        try:
            close = type(actual) in (int, float) and math.isclose(
                actual, expected, rel_tol=1e-10, abs_tol=1e-12
            )
        except OverflowError:
            close = False
        return None if close else location
    if type(expected) is int:
        return None if type(actual) in (int, float) and actual == expected else location
    if type(actual) is not type(expected):
        return location
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            return location
        for key, value in expected.items():
            difference = mismatch(actual[key], value, f"{location}.{key}")
            if difference is not None:
                return difference
        return None
    if isinstance(expected, list):
        if len(actual) != len(expected):
            return location
        for index, value in enumerate(expected):
            difference = mismatch(actual[index], value, f"{location}[{index}]")
            if difference is not None:
                return difference
        return None
    return None if actual == expected else location


def grade_case(source, case, privileges):
    with TemporaryDirectory(prefix="gym-case-") as name:
        directory = Path(name)
        (directory / "solve.py").write_bytes(source)
        (directory / "input.json").write_text(
            json.dumps(case["input"], allow_nan=False), encoding="utf-8"
        )
        if privileges:
            os.chown(directory, CANDIDATE_UID, CANDIDATE_UID)
        result = subprocess.run(
            [sys.executable, "-I", "solve.py", "input.json", "output.json"],
            cwd=directory,
            env={key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
            **privileges,
        )
        if result.returncode:
            return f"Candidate exit code {result.returncode}"
        output = read_regular(directory / "output.json", MAX_OUTPUT_BYTES)
        difference = mismatch(json.loads(output), case["expected"])
        return f"Output differs at {difference}" if difference else None


def grade(candidate_dir, *, unsafe_local):
    with gzip.open(Path(__file__).with_name("cases.json.gz"), "rt", encoding="utf-8") as source:
        cases = json.load(source)["cases"]
    checks = {}
    privileges = {}
    if not unsafe_local:
        if not hasattr(os, "getuid") or os.getuid() != 0:
            raise SystemExit("Run the isolated verifier container or specify --unsafe-local for trusted code.")
        privileges = {"user": CANDIDATE_UID, "group": CANDIDATE_UID, "extra_groups": ()}
    try:
        source = read_regular(candidate_dir / "solve.py", MAX_SOURCE_BYTES)
    except (OSError, ValueError) as exc:
        return {"reward": 0, "passed_cases": 0, "total_cases": len(cases),
                "error": str(exc)}
    for case in cases:
        try:
            error = grade_case(source, case, privileges)
        except subprocess.TimeoutExpired:
            error = "Candidate exceeded the three-second case limit"
        except (OSError, ValueError, RecursionError) as exc:
            error = type(exc).__name__
        checks[case["name"]] = {"passed": error is None, "error": error}
    passed = sum(row["passed"] for row in checks.values())
    return {"reward": int(passed == len(cases)), "passed_cases": passed,
            "total_cases": len(cases), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_dir", type=Path)
    parser.add_argument("--unsafe-local", action="store_true",
                        help="Run trusted candidate code directly on the host.")
    parser.add_argument("--reward-dir", type=Path)
    args = parser.parse_args()
    report = grade(args.candidate_dir, unsafe_local=args.unsafe_local)
    encoded = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.reward_dir:
        (args.reward_dir / "result.json").write_text(encoded, encoding="utf-8")
        (args.reward_dir / "reward.txt").write_text(f"{report['reward']}\n", encoding="utf-8")
    print(encoded, end="")


if __name__ == "__main__":
    main()
