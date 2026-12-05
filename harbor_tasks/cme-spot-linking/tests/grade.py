"""Evaluate output data and file replacement in a separate verifier."""

import argparse
import json
import math
import os
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cases import cases


CANDIDATE_UID = 65534
MAX_SOURCE_BYTES = 131072
MAX_OUTPUT_BYTES = 1048576
OLD_OUTPUT = b'{"prior": true}\n'
PARTIAL_OUTPUT = b'{"tracks": ['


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


def counts_match(output, tracks, observation_count):
    if not isinstance(output, dict) or set(output) != {
        "tracks", "observation_count", "track_count", "pair_link_count",
    }:
        return False
    counts = {
        "observation_count": observation_count,
        "track_count": len(tracks),
        "pair_link_count": observation_count - len(tracks),
    }
    return all(type(output[name]) is int and output[name] == expected for name, expected in counts.items())


def compare(output, case):
    frames = {row["observation_id"]: row["frame"] for row in case["input"]["observations"]}
    expected = case["tracks"]
    if not counts_match(output, expected, len(frames)):
        return "Fields or counts differ"
    if not isinstance(output["tracks"], list) or len(output["tracks"]) != len(expected):
        return "Unexpected number of track rows"
    for index, (actual, identities) in enumerate(zip(output["tracks"], expected, strict=True)):
        if not isinstance(actual, dict) or set(actual) != {"track_id", "observation_ids", "observed_span_s"}:
            return "Track fields differ"
        if type(actual["track_id"]) is not int or actual["track_id"] != index:
            return "Track ID or order differs"
        actual_ids = actual["observation_ids"]
        if not isinstance(actual_ids, list) or actual_ids != identities or any(type(value) is not int for value in actual_ids):
            return "Linked observations differ"
        expected_span = (frames[identities[-1]] - frames[identities[0]]) * case["input"]["frame_interval_s"]
        span = actual["observed_span_s"]
        if type(span) not in (int, float) or not math.isclose(span, expected_span, abs_tol=1e-12, rel_tol=1e-10):
            return "Observed span differs"
    return None


def unchanged(path, expected):
    if expected is None:
        return not path.exists() and not path.is_symlink()
    return read_regular(path, MAX_OUTPUT_BYTES) == expected


def grade_case(source, case, privileges):
    with TemporaryDirectory(prefix="gym-cme-") as name:
        directory = Path(name)
        (directory / "solve.py").write_bytes(source)
        (directory / "input.json").write_text(json.dumps(case["input"]), encoding="utf-8")
        output = directory / "output.json"
        temporary = directory / "output.json.tmp"
        previous_inode = None
        if case["stale"]:
            output.write_bytes(OLD_OUTPUT)
            temporary.write_bytes(PARTIAL_OUTPUT)
            previous_inode = output.stat().st_ino

        if privileges:
            os.chown(directory, CANDIDATE_UID, CANDIDATE_UID)
            for item in directory.iterdir():
                os.chown(item, CANDIDATE_UID, CANDIDATE_UID)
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
        if case["duplicate"]:
            prior = OLD_OUTPUT if case["stale"] else None
            partial = PARTIAL_OUTPUT if case["stale"] else None
            if result.returncode and unchanged(output, prior) and unchanged(temporary, partial):
                return None
            return "Duplicate input was accepted or changed retained files"
        if result.returncode:
            return f"Candidate exit code {result.returncode}"
        if temporary.exists() or temporary.is_symlink():
            return "Temporary output was not consumed"
        if previous_inode and output.stat().st_ino == previous_inode:
            return "Existing output was rewritten in place"
        return compare(json.loads(read_regular(output, MAX_OUTPUT_BYTES)), case)


def grade(candidate_dir, *, unsafe_local):
    suite = cases()
    privileges = {}
    if not unsafe_local:
        if not hasattr(os, "getuid") or os.getuid() != 0:
            raise SystemExit("Use the isolated verifier or specify --unsafe-local for trusted code.")
        privileges = {"user": CANDIDATE_UID, "group": CANDIDATE_UID, "extra_groups": ()}
    try:
        source = read_regular(candidate_dir / "solve.py", MAX_SOURCE_BYTES)
    except (OSError, ValueError) as exc:
        return {"reward": 0, "passed_cases": 0, "total_cases": len(suite), "error": str(exc)}

    checks = {}
    for case in suite:
        try:
            error = grade_case(source, case, privileges)
        except subprocess.TimeoutExpired:
            error = "Candidate exceeded the three-second case limit"
        except (OSError, ValueError, OverflowError, RecursionError) as exc:
            error = type(exc).__name__
        checks[case["name"]] = {"passed": error is None, "error": error}
    passed = sum(row["passed"] for row in checks.values())
    return {"reward": int(passed == len(suite)), "passed_cases": passed, "total_cases": len(suite), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_dir", type=Path)
    parser.add_argument("--unsafe-local", action="store_true", help="Run trusted candidate code on the host.")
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
