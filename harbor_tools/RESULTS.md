# Agent Gym evaluation, December 5, 2026

Three Codex models completed 36 first-pass trials using Harbor 0.28.0 and Codex CLI 0.169.0. Each model attempted each of the [12 tasks](README.md) once at low reasoning effort. A separate Docker verifier graded the submitted artifacts. All 12 reference solutions earned a passing reward.

| Model | First-pass tasks passed | Tracking follow-up |
| --- | ---: | --- |
| `gpt-6-luna` | 10/12 | Pass |
| `gpt-6.2-sol` | 12/12 | Pass |
| `gpt-6.2-astra` | 12/12 | Pass |

All three models passed the native FreeCAD valve task. Luna missed the tracking and workflow resume tasks. Its tracking submission passed 11 of 13 cases. Its workflow resume submission passed 12 of 14.

The tracking instruction was clarified to specify which observation IDs belong in each prediction record. All three models passed a fresh tracking trial with the same cases and verifier. Four regrades of the CFD restart evidence reproduced their original rewards after the verifier began staging each case separately.

The [initial suite](https://github.com/jjbaloo2023/terminal-bench-2/commit/1791e574a4bbe28487df31019499e4039a56e420) and [tracking clarification](https://github.com/jjbaloo2023/terminal-bench-2/commit/fecad8a61e1a688508445f2fc69e59d02fa98270) record the task versions. The results measure benchmark completion under the stated protocol. Physical validation requires separate reference data.
