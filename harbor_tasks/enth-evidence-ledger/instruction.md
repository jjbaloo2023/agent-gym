# Audit a computational evidence ledger

Write a self-contained Python 3 program at `/app/solve.py`. The grader runs `python -I solve.py INPUT.json OUTPUT.json`. Use the standard library. `sample.json` contains computational records summarized from the public project. Other cases use synthetic evidence. Keep the source file unchanged.

Each input describes one run with `run_id`, `input_bundle_id`, `segments` and `artifacts`. Duration fields are integer femtoseconds on a common cumulative axis. The segment list and artifact list may be unordered. Each segment records:

- `id`, `run_id` and `input_bundle_id`.
- `start_fs` and `checkpoint_end_fs`. A null endpoint means the record supplies no checkpoint time.
- `reported_saved_fs`, a reported cumulative duration which may be null.
- `parent_segment`, `consumed_checkpoint` and `produced_checkpoint`. Root records have null parent and consumed checkpoint. A produced-checkpoint ID identifies a claimed endpoint even if the corresponding binary is unavailable.

Each artifact records `id`, `kind` (`inputs` or `checkpoint`), `run_id`, `retained`, `size_bytes`, `expected_sha256`, and `observed_sha256`. A retained artifact qualifies only when its ID occurs exactly once in the artifact list, its kind and run identity match, `retained` is true, its size is a positive integer, and both hash values match as 64-character lowercase hexadecimal strings. A checkpoint must also record the matching `segment_id` of the producer and `checkpoint_end_fs` of the endpoint. Input artifacts have null values for those two fields. The two hashes represent already recorded observations. The audit operates on the ledger.

## Audit steps

1. Use only segments whose run and input bundle IDs match the ledger's. Compute the most advanced non-null `reported_saved_fs` and `checkpoint_end_fs` from those records independently. Return null for an absent maximum. Duplicate segment IDs may still carry reported timings.
2. Trace the unique chain of recorded checkpoint endpoints starting at time zero, with null parent and consumed checkpoint. A candidate must have a globally unique segment ID, matching run and bundle IDs, an exact matching start time, parent ID and consumed checkpoint ID, a non-null produced checkpoint ID and an endpoint strictly greater than its start time. Advance to the candidate’s endpoint and match the next record against its segment ID and produced checkpoint ID. Stop at zero matching candidates or multiple matching candidates, even if one branch has better artifacts. Label the stop `end_of_chain` or `ambiguous_branch` respectively.
3. Credit reconstruction only along the same accepted chain. A qualifying `inputs` artifact with the ledger's input bundle ID is required for any credit. Then credit each endpoint while its produced checkpoint qualifies, stopping credit at the first missing or invalid checkpoint. A later artifact cannot repair earlier missing evidence. The recorded chain can still advance after reconstruction credit stops.
4. Classify the run as `reconstructable` if credited progress is positive and reaches the recorded chain endpoint, both reported maxima (when present), and an `end_of_chain` stop. Use `partial` for other positive credit, `reported_only` when credit is zero but at least one timing maximum is present, and `no_evidence` otherwise. These labels describe evidence coverage.

## Output

Write one JSON object with exactly the following keys.

| Key | Value |
| --- | --- |
| `reported_saved_fs` | Maximum reported saved duration or null |
| `reported_checkpoint_fs` | Maximum reported checkpoint time or null |
| `recorded_prefix_fs` | Last time on the unique recorded chain, or 0 |
| `reconstructable_prefix_fs` | Last credited checkpoint time, or 0 |
| `last_verified_checkpoint_id` | Last credited checkpoint ID or null |
| `chain_stop` | Chain stop label |
| `classification` | Coverage classification |
