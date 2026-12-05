# ENTH computational evidence audit

The task audits reported durations, checkpoint identity links and separately recorded artifact availability. It includes normalized public timing facts and synthetic ledgers. Binary scientific inputs, checkpoints and trajectories are outside the package.

The CPU fixture extracts the 28.0 ps saved duration and 28.4 ps cumulative checkpoint progress from the project report and text checkpoint inspection. The Colab fixture records the reported 700 ps and the absence of a recovered checkpoint. The CPU checkpoint inventory describes this packet's holdings. The public report describes additional binaries retained in the original WSL workspace at the time of the report. The normalized IDs are local labels. [Project report](https://github.com/jjbaloo2023/agent-gym/blob/c5e3c7d/benchmarks/enth/validation-results.md) · [Colab observation provenance](https://github.com/jjbaloo2023/agent-gym/blob/c5e3c7d/benchmarks/enth/evidence/colab-takeover-010/observation-source.json)

From the repository root, regenerate deterministic ledgers and grade the trusted oracle.

```sh
uv run --no-project --python 3.13 python harbor_tasks/enth-evidence-ledger/tests/build_cases.py
uv run --no-project --python 3.13 python harbor_tasks/enth-evidence-ledger/tests/grade.py harbor_tasks/enth-evidence-ledger/solution --unsafe-local
```
