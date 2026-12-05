"""Construct ledgers and independently declared expected coverage."""

from dataclasses import replace, dataclass, asdict
from hashlib import sha256
import json
from pathlib import Path


TASK = Path(__file__).resolve().parents[1]
RUN, BUNDLE = "synthetic", "inputs-s0"


@dataclass(frozen=True)
class Segment:
    id: str
    start_fs: int
    checkpoint_end_fs: int | None
    reported_saved_fs: int | None
    parent_segment: str | None
    consumed_checkpoint: str | None
    produced_checkpoint: str | None
    run_id: str = RUN
    input_bundle_id: str = BUNDLE


def artifact(identity, *, kind="checkpoint", available=True, segment=None):
    digest = sha256(identity.encode()).hexdigest() if available else None
    return {"id": identity, "kind": kind, "run_id": RUN, "retained": available,
            "size_bytes": len(identity) if available else None,
            "expected_sha256": digest, "observed_sha256": digest,
            "segment_id": segment.id if segment is not None else None,
            "checkpoint_end_fs": segment.checkpoint_end_fs if segment is not None else None}


def case(name, segments, artifacts, values, *, run=RUN, bundle=BUNDLE, stop="end_of_chain"):
    saved, checkpoint, recorded, credited, identity, classification = values
    return {
        "name": name,
        "input": {"run_id": run, "input_bundle_id": bundle,
                  "segments": [asdict(item) for item in segments], "artifacts": artifacts},
        "expected": {
            "reported_saved_fs": saved, "reported_checkpoint_fs": checkpoint,
            "recorded_prefix_fs": recorded, "reconstructable_prefix_fs": credited,
            "last_verified_checkpoint_id": identity, "chain_stop": stop, "classification": classification,
        },
    }


def fixtures():
    cpu, cpu_inputs = "cpu-007", "cpu-007-inputs"
    # These are cumulative summary values. No binary is packaged in either historical record.
    cpu_sample = case(
        "public_cpu_summary",
        [Segment("cpu-summary", 0, 28400, 28000, None, None, "cpu-text-observation", cpu, cpu_inputs)],
        [], (28000, 28400, 28400, 0, None, "reported_only"), run=cpu, bundle=cpu_inputs,
    )
    cloud, cloud_inputs = "colab-010", "colab-010-inputs"
    cloud_sample = case(
        "public_colab_summary",
        [Segment("colab-summary", 0, None, 700000, None, None, None, cloud, cloud_inputs)],
        [], (700000, None, 0, 0, None, "reported_only"), run=cloud, bundle=cloud_inputs,
    )
    root = Segment("s1", 0, 4200, 4000, None, None, "c1")
    second = Segment("s2", 4200, 9100, 9000, "s1", "c1", "c2")
    third = Segment("s3", 9100, 10900, 10000, "s2", "c2", "c3")
    inputs = artifact(BUNDLE, kind="inputs")
    c1, c2, c3 = (artifact(segment.produced_checkpoint, segment=segment) for segment in (root, second, third))
    assets = [c3, inputs, c1, c2]
    chain = [third, root, second]
    return [
        cpu_sample, cloud_sample,
        case("full_unordered_chain", chain, assets, (10000, 10900, 10900, 10900, "c3", "reconstructable")),
        case("missing_middle_checkpoint", chain, [inputs, c1, c3],
             (10000, 10900, 10900, 4200, "c1", "partial")),
        case("no_retained_inputs", chain, [c1, c2, c3], (10000, 10900, 10900, 0, None, "reported_only")),
        case("hash_conflict", chain, [inputs, c1, {**c2, "observed_sha256": "0" * 64}, c3],
             (10000, 10900, 10900, 4200, "c1", "partial")),
        case("duplicate_inventory_id", chain, [*assets, c2], (10000, 10900, 10900, 4200, "c1", "partial")),
        case("foreign_inventory_run", chain, [inputs, c1, {**c2, "run_id": "foreign"}, c3],
             (10000, 10900, 10900, 4200, "c1", "partial")),
        case("unmatched_producing_segment", chain, [inputs, c1, {**c2, "segment_id": "s1"}, c3],
             (10000, 10900, 10900, 4200, "c1", "partial")),
        case("unmatched_artifact_time", chain, [inputs, c1, {**c2, "checkpoint_end_fs": 4200}, c3],
             (10000, 10900, 10900, 4200, "c1", "partial")),
        case("malformed_matching_hashes", chain, [inputs, {**c1, "observed_sha256": "x", "expected_sha256": "x"}],
             (10000, 10900, 10900, 0, None, "reported_only")),
        case("nonpositive_size", chain, [inputs, {**c1, "size_bytes": 0}, c2, c3],
             (10000, 10900, 10900, 0, None, "reported_only")),
        case("different_consumed_checkpoint", [root, replace(second, consumed_checkpoint="other"), third], assets,
             (10000, 10900, 4200, 4200, "c1", "partial")),
        case("gap", [root, replace(second, start_fs=4210), third], assets,
             (10000, 10900, 4200, 4200, "c1", "partial")),
        case("wrong_input_identity", [root, replace(second, input_bundle_id="other"), third], assets,
             (10000, 10900, 4200, 4200, "c1", "partial")),
        case("foreign_segment_claim", [root, replace(second, run_id="foreign")], assets,
             (4000, 4200, 4200, 4200, "c1", "reconstructable")),
        case("ambiguous_branch", [root, second, replace(second, id="s2-alt", produced_checkpoint="alt")], assets,
             (9000, 9100, 4200, 4200, "c1", "partial"), stop="ambiguous_branch"),
        case("duplicate_root_id", [root, *chain], assets, (10000, 10900, 0, 0, None, "reported_only")),
        case("empty_ledger", [], assets, (None, None, 0, 0, None, "no_evidence")),
    ]


if __name__ == "__main__":
    cases = fixtures()
    for path, payload in (
        (TASK / "environment/workspace/sample.json", cases[0]["input"]),
        (TASK / "tests/cases.json", cases),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
