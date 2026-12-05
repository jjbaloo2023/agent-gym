"""Screen checkpoint copies with the runtime and resume the latest good state."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def resume(workspace, run_dir, steps, seed):
    return subprocess.run(
        [sys.executable, str(workspace / "pipe_run.py"), "--run-dir", str(run_dir),
         "--steps", str(steps), "--seed", str(seed), "--resume"],
        capture_output=True, text=True, check=False, timeout=10,
    )


def recover(workspace):
    plan = json.loads((workspace / "recovery-plan.json").read_text(encoding="utf-8"))
    viable = []
    for snapshot in sorted((workspace / "candidates").glob("*.json")):
        try:
            steps = json.loads(snapshot.read_text(encoding="utf-8"))["steps"]
            if type(steps) is not int or not 0 < steps <= plan["final_steps"]:
                continue
        except (ValueError, KeyError, TypeError):
            continue
        with TemporaryDirectory() as directory:
            probe = Path(directory)
            shutil.copyfile(snapshot, probe / "checkpoint.json")
            if resume(workspace, probe, steps, plan["seed"]).returncode == 0:
                viable.append((steps, snapshot))
    steps, snapshot = max(viable)
    output = workspace / "output"
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(snapshot, output / "checkpoint.json")
    result = resume(workspace, output, plan["final_steps"], plan["seed"])
    result.check_returncode()
    audit = {"selected_snapshot": snapshot.name, "selected_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
             "resumed_from_steps": steps, "final_steps": plan["final_steps"]}
    (output / "recovery.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    recover(Path(sys.argv[1]).resolve())
