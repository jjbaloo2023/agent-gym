"""Freeze checkpoint projections and resume results using Agent Gym's native runtime."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


TASK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TASK.parents[1]))
from agent_gym.workflow import HandlerRegistry, NodeResult, NodeSpec, WorkflowRunner, WorkflowSpec


def node(name, outcome="completed", *, next=None, routes=None, updates=None, require=None):
    inputs = {"outcome": outcome, "updates": updates or {}}
    if require:
        inputs.update(require=require, copy_to="resolved")
    return NodeSpec(name, "fixture", inputs=inputs, next=next, routes=routes or {})


def project(record):
    return {
        **{key: record[key] for key in ("status", "terminal_status", "current_node", "step", "state")},
        "history": [
            {"node_id": event["node_id"], "step": event["step"], "status": event["result"]["status"]}
            for event in record["history"]
        ],
        "in_flight": {key: record["in_flight"][key] for key in ("node_id", "step")}
        if record["in_flight"] else None,
    }


def freeze(name, nodes, *, pause=None, max_steps=12, initial=None, updates=None, limit=None):
    called = []

    def fixture(context, inputs):
        called.append(context.node_id)
        outcome, changes = inputs["outcome"], inputs["updates"]
        key = inputs.get("require")
        if key and key not in context.state:
            return NodeResult(status="needs_input")
        if key:
            changes[inputs["copy_to"]] = context.state[key]
        if outcome == "interrupt":
            raise KeyboardInterrupt
        if outcome == "timeout":
            raise TimeoutError("Synthetic bounded handler")
        return NodeResult(status=outcome, updates=changes)

    registry = HandlerRegistry()
    registry.register("fixture", fixture)
    runner = WorkflowRunner(registry)
    spec = WorkflowSpec(name, "1", nodes[0].id, tuple(nodes), max_steps=max_steps)
    with TemporaryDirectory(prefix="workflow-fixture-") as temp:
        saved = Path(temp) / "run"
        checkpoint_path = saved / "checkpoint.json"
        try:
            runner.run(spec, saved, initial, max_transitions=pause)
        except KeyboardInterrupt:
            pass
        before = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        called.clear()
        accepted = True
        try:
            after = runner.run(spec, saved, updates, resume=True, max_transitions=limit)
        except ValueError as error:
            expected_error = ("needs_input resume requires", "Cannot update the state of a terminal run")
            if not str(error).startswith(expected_error):
                raise
            accepted = False
            after = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    return {
        "name": name,
        "input": {
            "workflow": spec.to_dict(),
            "checkpoint": project(before),
            "resume": {"state_updates": updates or {}, "max_transitions": limit},
        },
        "expected": {"accepted": accepted, "checkpoint": project(after), "new_calls": called},
    }


def build_cases():
    standard = (
        node("intake", next="measure", updates={"intake_used": True}),
        node("measure", "failed", next="publish", routes={"failed": "review"}, updates={"qc": "outlier"}),
        node("review", next="publish", updates={"reviewed": True}),
        node("publish", updates={"published": True}),
    )
    waiting = (
        node("import", next="interpret", updates={"origin": "synthetic"}),
        node("interpret", next="archive", require="spacing", updates={"calculation": "ready"}),
        node("archive", updates={"archived": True}),
    )
    timeout = (
        node("read", next="fit"),
        node("fit", "timeout", next="report", updates={"discard": True}),
        node("report", updates={"reported": True}),
    )
    interrupted = (
        node("prepare", next="save", updates={"prepared": True}),
        node("save", "interrupt", next="close", routes={"unknown": "close"}),
        node("close", updates={"closed": True}),
    )
    loop = (node("collect", next="collect", updates={"started": True}),)
    return [
        freeze("paused-failure-route", standard, pause=1, updates={"run_tag": "fresh"}),
        freeze("no-implicit-failure-edge", (timeout[0], node("fit", "failed", next="report"), timeout[2]), pause=1),
        freeze("terminal-failure-repeat", (node("stop", "failed", updates={"finished": True}),)),
        freeze("resume-changed-input", waiting, updates={"spacing": [2, 3, 4], "origin": "revised"}),
        freeze("reject-unchanged-input", waiting, updates={"origin": "synthetic"}),
        freeze("needs-input-twice", waiting, updates={"notes": {"override": 3}}),
        freeze("timeout-is-unknown", timeout, pause=1),
        freeze("explicit-unknown-route", (
            timeout[0], node("fit", "timeout", routes={"unknown": "report"}), timeout[2]
        ), pause=1),
        freeze("recover-in-flight", interrupted, updates={"discard_me": True}),
        freeze("terminal-update-rejected", (node("depart", updates={"finished": True}),), updates={"extra": 1}),
        freeze("resume-zero-transitions", standard, pause=1, updates={"calibration": "new"}, limit=0),
        freeze("resume-one-transition", standard, pause=1, limit=1),
        freeze("loop-cumulative-budget", loop, pause=1, max_steps=3, limit=2),
        freeze("completion-route-precedes-next", (
            node("read", next="select"),
            node("select", next="wrong", routes={"completed": "correct"}),
            node("wrong", "failed"),
            node("correct", updates={"choice": "explicit"}),
        ), pause=1),
    ]


if __name__ == "__main__":
    cases = build_cases()
    for path, payload in (
        (TASK / "environment/workspace/sample.json", cases[0]["input"]),
        (TASK / "tests/cases.json", cases),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
