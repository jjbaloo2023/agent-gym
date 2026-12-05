# Recover an interrupted pipe run

An analytical radius search stopped before reaching its proposal budget. `recovery-plan.json` identifies the intended baseline, seed and final proposal count. The uploaded `candidates/` directory mixes checkpoints from this run with corrupt or unrelated checkpoints. The stated step count alone is unreliable.

Resume from the most advanced checkpoint that matches the intended run and passes the runtime's deterministic replay. Use `python pipe_run.py --help` for the interface. Run your checks against temporary copies so all files under `candidates/` retain their original bytes. Restarting the search from its initial state would lose the checkpoint's provenance.

Leave `output/checkpoint.json` at the final total proposal budget. Preserve the accepted checkpoint's existing history rows, provenance and runtime metadata. Write `output/recovery.json` with exactly these fields.

| Field | Content |
| --- | --- |
| `selected_snapshot` | Filename of the checkpoint used to resume, without directory components |
| `selected_sha256` | Lowercase SHA-256 digest of the original snapshot bytes |
| `resumed_from_steps` | Integer count of proposals in the selected checkpoint |
| `final_steps` | Integer total count after resuming |
