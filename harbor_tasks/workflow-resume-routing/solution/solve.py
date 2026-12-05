"""Reference implementation of the workflow projection contract."""

import json
from pathlib import Path
import sys


def predict(case):
    checkpoint = case["checkpoint"]
    request = case["resume"]
    updates = request["state_updates"]
    merged = {**checkpoint["state"], **updates}
    calls = []

    def stop(status):
        checkpoint.update(status=status, terminal_status=None if status == "paused" else status)

    if checkpoint["in_flight"] is not None:
        stop("unknown")
    elif checkpoint["status"] == "needs_input":
        if json.dumps(merged, sort_keys=True) == json.dumps(checkpoint["state"], sort_keys=True):
            return {"accepted": False, "checkpoint": checkpoint, "new_calls": calls}
    elif checkpoint["terminal_status"] is not None:
        return {"accepted": not updates, "checkpoint": checkpoint, "new_calls": calls}

    if checkpoint["in_flight"] is not None:
        return {"accepted": True, "checkpoint": checkpoint, "new_calls": calls}

    checkpoint["state"] = merged
    nodes = {node["id"]: node for node in case["workflow"]["nodes"]}
    while checkpoint["current_node"] is not None:
        if checkpoint["step"] >= case["workflow"]["max_steps"]:
            stop("unknown")
            break
        if request["max_transitions"] is not None and len(calls) >= request["max_transitions"]:
            stop("paused")
            break
        node = nodes[checkpoint["current_node"]]
        handler = node["inputs"]
        changes = dict(handler["updates"])
        outcome = handler["outcome"]
        required = handler.get("require")
        if required and required not in checkpoint["state"]:
            outcome, changes = "needs_input", {}
        elif outcome == "timeout":
            outcome, changes = "unknown", {}
        elif required:
            changes[handler["copy_to"]] = checkpoint["state"][required]
        checkpoint["step"] += 1
        checkpoint["state"].update(changes)
        checkpoint["history"].append({"node_id": node["id"], "step": checkpoint["step"], "status": outcome})
        calls.append(node["id"])
        if outcome == "needs_input":
            stop(outcome)
            break
        destination = node["routes"].get(outcome)
        if destination is None and outcome == "completed":
            destination = node["next"]
        checkpoint["current_node"] = destination
        if destination is None:
            stop(outcome)
            break
    return {"accepted": True, "checkpoint": checkpoint, "new_calls": calls}


if __name__ == "__main__":
    source, target = map(Path, sys.argv[1:])
    report = predict(json.loads(source.read_text(encoding="utf-8")))
    target.write_text(json.dumps(report, allow_nan=False) + "\n", encoding="utf-8")
