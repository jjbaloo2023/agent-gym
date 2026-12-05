# CFD restart evidence

This task adapts the public Agent Gym [interruption fixture](https://github.com/jjbaloo2023/agent-gym/tree/c5e3c7d/evidence/cfd-interruption-v1). The model receives the original OpenFOAM logs, checkpoint, final fields, protocol, and four recovery events. The bundle has a manifest for those selected inputs. The historical verification report and reproduction script are outside the task environment.

The grader checks the recorded run and independent generated controls. Controls cover a passing run with different values and failures in integrity, chronology, restart, field agreement, or flow conservation. Python 3.13 suffices. The result measures reconstruction and verification of recorded numerical evidence. Physical validation and a fresh OpenFOAM execution are outside this task's scope.

Run the trusted reference and grader locally from the repository root.

```sh
python harbor_tasks/cfd-restart-evidence/tests/grade.py harbor_tasks/cfd-restart-evidence/environment/workspace/bundle harbor_tasks/cfd-restart-evidence/solution/audit.py
```
