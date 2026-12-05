"""Compare a candidate's checkpoint projection with native workflow runs."""

import argparse
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


WORKER_UID = 65534


def read_bounded(path, max_size):
    if path.is_symlink():
        raise ValueError("symlink")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise ValueError("expected a regular file")
        payload = file.read(max_size + 1)
    if len(payload) > max_size:
        raise ValueError("oversized artifact")
    return payload


def limits():
    import resource

    for resource_id, maximum in (
        (resource.RLIMIT_AS, 256 * 1024 * 1024), (resource.RLIMIT_FSIZE, 1024 * 1024),
        (resource.RLIMIT_CPU, 2), (resource.RLIMIT_NOFILE, 32),
    ):
        resource.setrlimit(resource_id, (maximum, maximum))


def check_case(source, case, isolated):
    with TemporaryDirectory(prefix="workflow-case-") as temporary:
        directory = Path(temporary)
        solver = directory / "solve.py"
        fixture = directory / "input.json"
        out_dir = directory / "out"
        out_dir.mkdir()
        report = out_dir / "report.json"
        original = json.dumps(case["input"], allow_nan=False).encode()
        solver.write_bytes(source)
        fixture.write_bytes(original)
        options = {}
        if isolated:
            directory.chmod(0o755)
            for file in (fixture, solver):
                file.chmod(0o444)
            os.chown(out_dir, WORKER_UID, WORKER_UID)
            out_dir.chmod(0o700)
            options = {
                "user": WORKER_UID, "group": WORKER_UID, "extra_groups": (),
                "preexec_fn": limits, "start_new_session": True,
            }
        cmd = [sys.executable, "-I", str(solver), str(fixture), str(report)]
        with subprocess.Popen(
            cmd, cwd=out_dir,
            env={key: os.environ[key] for key in ("PATH", "SYSTEMROOT") if key in os.environ},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **options,
        ) as worker:
            try:
                code = worker.wait(timeout=3)
            except subprocess.TimeoutExpired:
                worker.kill()
                return "case timed out"
            finally:
                if isolated:
                    try:
                        os.killpg(worker.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        if code:
            return f"candidate exited {code}"
        if fixture.read_bytes() != original:
            return "input changed"
        result = json.loads(read_bounded(report, 1024 * 1024))
        actual = json.dumps(result, sort_keys=True, allow_nan=False)
        expected = json.dumps(case["expected"], sort_keys=True, allow_nan=False)
        return None if actual == expected else "checkpoint prediction differed"


def grade(directory, *, unsafe_local):
    if not unsafe_local and (sys.platform != "linux" or os.geteuid() != 0):
        raise SystemExit("Use the verifier container or --unsafe-local for trusted scripts.")
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    try:
        source = read_bounded(directory / "solve.py", 128 * 1024)
    except (OSError, ValueError) as error:
        return {"reward": 0, "total_cases": len(cases), "passed_cases": 0, "error": type(error).__name__}
    checks = {}
    for case in cases:
        try:
            error = check_case(source, case, not unsafe_local)
        except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
            error = type(exc).__name__
        checks[case["name"]] = {"passed": error is None, "error": error}
    passed = sum(check["passed"] for check in checks.values())
    return {"reward": int(passed == len(cases)), "total_cases": len(cases),
            "passed_cases": passed, "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--unsafe-local", action="store_true")
    parser.add_argument("--reward-dir", type=Path)
    args = parser.parse_args()
    result = grade(args.candidate, unsafe_local=args.unsafe_local)
    report = json.dumps(result, indent=2) + "\n"
    if args.reward_dir:
        (args.reward_dir / "result.json").write_text(report, encoding="utf-8")
        (args.reward_dir / "reward.txt").write_text(f"{result['reward']}\n", encoding="ascii")
    print(report, end="")
