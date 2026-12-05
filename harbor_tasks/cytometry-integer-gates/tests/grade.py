"""Grade a submitted script against independent synthetic source rows."""

import argparse
import json
import math
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

from build_cases import cases


CANDIDATE_UID = 65534
MAX_SOURCE_BYTES = 128 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024


def read_regular(path, limit):
    if path.is_symlink():
        raise ValueError("symlink")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("expected a regular file")
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise ValueError("file exceeds limit")
    return content


def limit_resources():
    from resource import RLIMIT_AS, RLIMIT_CPU, RLIMIT_FSIZE, RLIMIT_NOFILE, setrlimit

    setrlimit(RLIMIT_CPU, (2, 2))
    setrlimit(RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    setrlimit(RLIMIT_FSIZE, (MAX_OUTPUT_BYTES, MAX_OUTPUT_BYTES))
    setrlimit(RLIMIT_NOFILE, (32, 32))


def strict_object(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate JSON key")
    return result


def matches(actual, expected):
    if type(expected) is float:
        try:
            return type(actual) in (int, float) and math.isclose(actual, expected, abs_tol=1e-12)
        except OverflowError:
            return False
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            matches(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            matches(value, item) for value, item in zip(actual, expected)
        )
    return actual == expected


def run_case(source, payload, gates, expected, *, isolated):
    with TemporaryDirectory(prefix="gym-cytometry-") as temp:
        directory = Path(temp)
        solver = directory / "solve.py"
        fcs_path = directory / "input.fcs"
        gates_path = directory / "gates.json"
        work = directory / "work"
        work.mkdir()
        output = work / "report.json"
        gate_bytes = json.dumps(gates, allow_nan=False).encode()
        solver.write_bytes(source)
        fcs_path.write_bytes(payload)
        gates_path.write_bytes(gate_bytes)
        options = {}
        if isolated:
            directory.chmod(0o755)
            for path in (solver, fcs_path, gates_path):
                path.chmod(0o444)
            os.chown(work, CANDIDATE_UID, CANDIDATE_UID)
            work.chmod(0o700)
            options = {
                "user": CANDIDATE_UID, "group": CANDIDATE_UID, "extra_groups": (),
                "preexec_fn": limit_resources, "start_new_session": True,
            }
        command = [sys.executable, "-I", str(solver), str(fcs_path), str(gates_path), str(output)]
        with subprocess.Popen(
            command, cwd=work,
            env={key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **options,
        ) as process:
            try:
                exit_code = process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                return "case timed out"
            finally:
                if isolated:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        if exit_code:
            return f"candidate exited {exit_code}"
        if fcs_path.read_bytes() != payload or gates_path.read_bytes() != gate_bytes:
            return "input changed"
        actual = json.loads(read_regular(output, MAX_OUTPUT_BYTES), object_pairs_hook=strict_object)
        return None if matches(actual, expected) else "report differed"


def grade(candidate_dir, *, unsafe_local):
    if not unsafe_local and (sys.platform != "linux" or os.geteuid() != 0):
        raise SystemExit("Use the separate verifier container or --unsafe-local for trusted code.")
    fixtures = cases()
    try:
        source = read_regular(candidate_dir / "solve.py", MAX_SOURCE_BYTES)
    except (OSError, ValueError) as exc:
        return {"reward": 0, "passed_cases": 0, "total_cases": len(fixtures), "error": type(exc).__name__}
    checks = {}
    for name, payload, gates, expected in fixtures:
        try:
            error = run_case(source, payload, gates, expected, isolated=not unsafe_local)
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
            error = type(exc).__name__
        checks[name] = {"passed": error is None, "error": error}
    passed = sum(case["passed"] for case in checks.values())
    return {"reward": int(passed == len(fixtures)), "passed_cases": passed,
            "total_cases": len(fixtures), "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate_dir", type=Path)
    parser.add_argument("--unsafe-local", action="store_true",
                        help="Only for known, trusted implementations.")
    parser.add_argument("--reward-dir", type=Path)
    args = parser.parse_args()
    result = grade(args.candidate_dir, unsafe_local=args.unsafe_local)
    encoded = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.reward_dir:
        (args.reward_dir / "result.json").write_text(encoded, encoding="utf-8")
        (args.reward_dir / "reward.txt").write_text(f"{result['reward']}\n", encoding="ascii")
    print(encoded, end="")


if __name__ == "__main__":
    main()
