# Workflow resume verification

The fixture builder invokes Agent Gym's native `WorkflowRunner` with synthetic handlers. It saves deterministic projections of the input checkpoint, resulting checkpoint and observed invocation sequence. Timestamps, elapsed durations and host paths are outside the projection. The task tests analysis of a saved checkpoint and its allowed resume behavior.

The separate verifier runs the submitted script without network access, with read-only input files and a case-specific temporary output directory. Model submissions cannot access the frozen references.

From the Agent Gym repository root, regenerate the fixtures and grade the trusted oracle.

```sh
uv run --no-project --python 3.13 python harbor_tasks/workflow-resume-routing/tests/build_cases.py
uv run --no-project --python 3.13 python harbor_tasks/workflow-resume-routing/tests/grade.py harbor_tasks/workflow-resume-routing/solution --unsafe-local
```
