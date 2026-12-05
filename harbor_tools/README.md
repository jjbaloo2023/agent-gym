# Agent Gym on Harbor

Agent Gym uses the Terminal-Bench 2 task format and Harbor runner. Each task contains an instruction, a Docker environment, a reference solution, and a verifier. The agent receives the instruction and the files in `environment/`. Harbor copies declared outputs into a separate verifier container with network access disabled.

The [Agent Gym source](https://github.com/jjbaloo2023/agent-gym) contains the scientific workflows and original evidence. The [Terminal-Bench 2 fork](https://github.com/jjbaloo2023/terminal-bench-2/tree/codex/agent-gym) carries the portable task set under `harbor_tasks/`. It is based on upstream commit [`2fd12b88`](https://github.com/harbor-framework/terminal-bench-2/commit/2fd12b88aafdd04a52c298e3940bcb189f9766d6). The task structure follows the [Harbor task specification](https://docs.harborframework.com/tasks/overview).

The upstream Terminal-Bench files retain their Apache 2.0 license. The valve task includes the license notices from its original release. Other task material comes from Agent Gym or generated fixtures. See each task's source notes for provenance.

## Tasks

| Task | What the verifier measures |
| --- | --- |
| [Pipe design envelope](../harbor_tasks/pipe-design-envelope/instruction.md) | Radius selection across laminar flow conditions, including infeasible cases |
| [Pipe checkpoint recovery](../harbor_tasks/pipe-checkpoint-recovery/instruction.md) | Checkpoint selection and deterministic search continuation within the original budget |
| [CFD restart evidence](../harbor_tasks/cfd-restart-evidence/instruction.md) | Logs, fields, trajectory, and continuity checks against a retained OpenFOAM run and controlled variants |
| [ENTH evidence ledger](../harbor_tasks/enth-evidence-ledger/instruction.md) | Chain identity, verified retained checkpoint time, and reported-only progress in computational records |
| [3D microscopy segmentation](../harbor_tasks/microscopy-3d-segmentation/instruction.md) | Threshold, connected components, and object measurements on synthetic volumes |
| [Microscopy registration QC](../harbor_tasks/microscopy-registration-qc/instruction.md) | Integer voxel shift, physical displacement, and ambiguity on synthetic volumes |
| [3D observation tracking](../harbor_tasks/tracking-3d-observations/instruction.md) | Track association, speed gates, and gaps in synthetic observations |
| [Integer FCS gating](../harbor_tasks/cytometry-integer-gates/instruction.md) | Mixed-width event decoding and gate counts on synthetic data |
| [CME spot linking](../harbor_tasks/cme-spot-linking/instruction.md) | Assignment, frame gaps, timing and link summaries on synthetic observations |
| [Valve drawing geometry](../harbor_tasks/valve-drawing-geometry/instruction.md) | Solid and fluid STEP geometry reconstructed from the published V-A drawings and checked with FreeCAD |
| [Venturi profile metrology](../harbor_tasks/venturi-profile-metrology/instruction.md) | Bore and wall measurements, areas, and volumes from the synthetic Venturi integration fixture |
| [Workflow resume routing](../harbor_tasks/workflow-resume-routing/instruction.md) | Routing, preserved invocation history, and status after resuming a workflow checkpoint |

The analytical and synthetic tasks verify the stated calculations and data contracts. CFD restart evidence verifies a saved run. Valve geometry checks dimensional agreement. The original Agent Gym repository retains the human-scored Venturi study and the native solver experiments. Physical validation requires separate reference data and experiments.

The [December 2026 evaluation](RESULTS.md) records the first model comparison. The frozen tasks use checked-in fixtures. Regenerating cases for microscopy, tracking, or workflow resume requires the corresponding Agent Gym research sources.

## Run locally

Install `uv` and run Docker with Linux containers. Run from the repository root. A fresh run directory keeps evidence from each configuration together.

```sh
uv run --no-project --python 3.13 python harbor_tools/snapshot.py harbor_tasks runs/harbor-study/tasks
uvx --python 3.13 --from harbor==0.28.0 harbor run -p runs/harbor-study/tasks -a oracle -n 2 --jobs-dir runs/harbor-study/jobs --job-name oracle
uvx --python 3.13 --from harbor==0.28.0 harbor run -p runs/harbor-study/tasks -a nop -n 2 --jobs-dir runs/harbor-study/jobs --job-name nop
```

Use `--task TASK_NAME` when freezing a subset. The snapshot writes a file hash manifest next to the task directory. The first build of the valve task needs the pinned FreeCAD packages. Run the valve task by itself on a resource-constrained Docker host.

For a model job, Harbor's Codex adapter supports an API key or the local Codex login. Set `CODEX_FORCE_AUTH_JSON=true` in the shell to use the local login. Keep the job output local. This example records one trial per model and per selected task with the same reasoning effort.

```sh
uvx --python 3.13 --from harbor==0.28.0 harbor run -p runs/harbor-study/tasks -a codex -m openai/gpt-6-luna -m openai/gpt-6.2-sol -m openai/gpt-6.2-astra --effort low --ak version=0.169.0 -n 3 --jobs-dir runs/harbor-study/jobs --job-name model-comparison
uv run --no-project --python 3.13 python harbor_tools/summarize.py runs/harbor-study/jobs --output runs/harbor-study/summary.json
```

The summary records the reward, model, task checksum, timing, token counts when reported, and the associated Harbor record. A trial without a valid reward is unscored. Check the trial record for the error type.

### Optional prebuilt Codex tools

For Linux x86-64, `codex.Dockerfile` installs the pinned Codex and ripgrep release binaries and checks their SHA-256 hashes. Download the following archives into a new build directory. Harbor can also install Codex per task using its standard setup.

- [Codex 0.169.0 release archive](https://github.com/openai/codex/releases/download/rust-v0.169.0/codex-x86_64-unknown-linux-musl.tar.gz)
- [Codex Code Mode host archive](https://github.com/openai/codex/releases/download/rust-v0.169.0/codex-code-mode-host-x86_64-unknown-linux-musl.tar.gz)
- [Codex execution server archive](https://github.com/openai/codex/releases/download/rust-v0.169.0/codex-exec-server-x86_64-unknown-linux-musl.tar.gz)
- [ripgrep 15.1.0 release archive](https://github.com/BurntSushi/ripgrep/releases/download/15.1.0/ripgrep-15.1.0-x86_64-unknown-linux-musl.tar.gz)

```sh
docker build --platform linux/amd64 --network none -t agent-gym-codex:0.169.0 -f harbor_tools/codex.Dockerfile runs/harbor-runtime-cache
uv run --no-project --python 3.13 python harbor_tools/snapshot.py harbor_tasks runs/harbor-study/prebuilt-tasks --codex-image agent-gym-codex:0.169.0
```

Run the model command against the frozen `prebuilt-tasks` directory. The snapshot records the additional Docker layer. The task inputs, instruction, solution, and verifier stay identical.
