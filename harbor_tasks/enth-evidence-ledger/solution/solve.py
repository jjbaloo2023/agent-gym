"""Audit checkpoint chain continuity and independent artifact availability."""

from collections import Counter
import json
from pathlib import Path
import re
import sys


def audit(ledger):
    run_id = ledger["run_id"]
    bundle_id = ledger["input_bundle_id"]
    segment_counts = Counter(item["id"] for item in ledger["segments"])
    art_counts = Counter(item["id"] for item in ledger["artifacts"])
    segments = [
        item for item in ledger["segments"]
        if (item["run_id"], item["input_bundle_id"]) == (run_id, bundle_id)
    ]
    artifacts = {
        item["id"]: item for item in ledger["artifacts"]
        if art_counts[item["id"]] == 1 and item["run_id"] == run_id
    }

    def maximum(key):
        return max((item[key] for item in segments if item[key] is not None), default=None)

    def qualifies(identity, kind, segment_id=None, endpoint=None):
        item = artifacts.get(identity)
        if not item or item["kind"] != kind or item["retained"] is not True:
            return False
        size = item["size_bytes"]
        digest = item["observed_sha256"]
        return (
            type(size) is int and size > 0 and isinstance(digest, str)
            and re.fullmatch("[0-9a-f]{64}", digest) is not None
            and item["expected_sha256"] == digest
            and item["segment_id"] == segment_id
            and item["checkpoint_end_fs"] == endpoint
        )

    saved, checkpoint = maximum("reported_saved_fs"), maximum("checkpoint_end_fs")
    recorded_fs, credited_fs = 0, 0
    parent_id, checkpoint_id, verified_id = None, None, None
    credit_open = qualifies(bundle_id, "inputs")
    stop = "end_of_chain"
    while True:
        matches = [
            item for item in segments
            if segment_counts[item["id"]] == 1
            and (item["start_fs"], item["parent_segment"], item["consumed_checkpoint"])
            == (recorded_fs, parent_id, checkpoint_id)
            and item["produced_checkpoint"] is not None
            and item["checkpoint_end_fs"] is not None
            and item["checkpoint_end_fs"] > recorded_fs
        ]
        if not matches:
            break
        if len(matches) > 1:
            stop = "ambiguous_branch"
            break
        item = matches[0]
        recorded_fs = item["checkpoint_end_fs"]
        parent_id, checkpoint_id = item["id"], item["produced_checkpoint"]
        credit_open = credit_open and qualifies(checkpoint_id, "checkpoint", parent_id, recorded_fs)
        if credit_open:
            credited_fs, verified_id = recorded_fs, checkpoint_id

    if credited_fs and credited_fs >= max(recorded_fs, saved or 0, checkpoint or 0) and stop == "end_of_chain":
        classification = "reconstructable"
    elif credited_fs:
        classification = "partial"
    elif saved is not None or checkpoint is not None:
        classification = "reported_only"
    else:
        classification = "no_evidence"
    return {
        "reported_saved_fs": saved, "reported_checkpoint_fs": checkpoint,
        "recorded_prefix_fs": recorded_fs, "reconstructable_prefix_fs": credited_fs,
        "last_verified_checkpoint_id": verified_id, "chain_stop": stop, "classification": classification,
    }


if __name__ == "__main__":
    source, target = map(Path, sys.argv[1:])
    result = audit(json.loads(source.read_text(encoding="utf-8")))
    target.write_text(json.dumps(result, allow_nan=False) + "\n", encoding="utf-8")
