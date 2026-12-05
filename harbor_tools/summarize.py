"""Summarize completed and unscored Harbor trials from local job directories."""

import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def duration(timing: dict) -> float | None:
    start, finish = timing.get("started_at"), timing.get("finished_at")
    if start and finish:
        return round((datetime.fromisoformat(finish) - datetime.fromisoformat(start)).total_seconds(), 2)
    return None


def result_row(path: Path, jobs: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    agent = result["agent_info"]
    usage = result.get("agent_result") or {}
    exception = result.get("exception_info") or {}
    error_type = exception.get("exception_type")
    rewards = (result.get("verifier_result") or {}).get("rewards") or {}
    reward = rewards.get("reward") if result.get("reward_valid", not exception) else None
    status = "unknown"
    if reward == 1:
        status = "completed"
    elif reward == 0:
        status = "failed"
    return {
        "job": path.parent.parent.name,
        "task": result["task_name"],
        "task_checksum": result["task_checksum"],
        "trial": result["trial_name"],
        "agent": agent["name"],
        "agent_version": agent["version"],
        "model": (agent.get("model_info") or {}).get("name"),
        "status": status,
        "reward": reward,
        "harbor_exception": error_type,
        "verifier_environment_mode": result.get("verifier_environment_mode"),
        "agent_seconds": duration(result.get("agent_execution") or {}),
        "n_input_tokens": usage.get("n_input_tokens"),
        "n_cache_tokens": usage.get("n_cache_tokens"),
        "n_output_tokens": usage.get("n_output_tokens"),
        "record": path.relative_to(jobs).as_posix(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", type=Path)
    parser.add_argument("--job", action="append", help="Job directory name. Repeat to select jobs.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.jobs.is_dir():
        parser.error(f"jobs directory not found: {args.jobs}")

    rows = []
    jobs = []
    for job in sorted(args.jobs.iterdir()):
        job_result = job / "result.json"
        if not job_result.is_file() or (args.job and job.name not in args.job):
            continue
        state = json.loads(job_result.read_text(encoding="utf-8"))
        jobs.append({"job": job.name, "planned": state["n_total_trials"], "finished": state["finished_at"] is not None})
        rows.extend(result_row(path, args.jobs) for path in sorted(job.glob("*/result.json")))

    groups = defaultdict(list)
    for row in rows:
        groups[row["model"] or row["agent"]].append(row)
    totals = {}
    for key, trials in sorted(groups.items()):
        counts = {
            "passed": sum(row["status"] == "completed" for row in trials),
            "failed": sum(row["status"] == "failed" for row in trials),
            "unscored": sum(row["status"] == "unknown" for row in trials),
        }
        for field in ("n_input_tokens", "n_cache_tokens", "n_output_tokens"):
            values = [row[field] for row in trials if row[field] is not None]
            counts[field] = sum(values) if values else None
        totals[key] = counts
    report = json.dumps({"jobs": jobs, "totals": totals, "trials": rows}, indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8", newline="\n")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
