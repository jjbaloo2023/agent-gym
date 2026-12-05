# Synthetic integer FCS gating

This task combines Agent Gym's restricted FCS 3.0 integer importer in `benchmarks/flow-cytometry/fcs_integer_import.py` and the fixed thresholds in `benchmarks/flow-cytometry/gate_fcs.py`. The oracle reuses the integer parser and applies those thresholds to unsigned rows. The gates use arbitrary synthetic values. Every fixture is generated for software verification.

`environment/workspace/` supplies one generated FCS file and gate mapping. `tests/build_cases.py` packs integer rows with `struct`. It derives expected output directly from those rows and constructs malformed inputs with predetermined rejections. Controls cover mixed widths, both byte orders, a shuffled channel layout, threshold equality, null fractions and invalid file or mapping contracts.

From the repository root, grade the trusted oracle or a missing submission.

```sh
uv run --no-project --python 3.13 python harbor_tasks/cytometry-integer-gates/tests/grade.py harbor_tasks/cytometry-integer-gates/solution --unsafe-local
uv run --no-project --python 3.13 python harbor_tasks/cytometry-integer-gates/tests/grade.py harbor_tasks/cytometry-integer-gates/environment/workspace --unsafe-local
```

Use Harbor's separate no-network verifier for a model's submission. It runs the submitted script as an unprivileged user with case-specific read-only inputs. Only `solve.py` crosses from the agent environment to grading.
