"""Create integer FCS fixtures with references derived from their original rows."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import struct


MAPPING = {"scatter": "FSC", "viability": "LIVE", "expression": "MARK"}
GATES = {"scale": "arbitrary_synthetic", "channel_mapping": MAPPING}
REJECTED = {"status": "rejected"}
LITTLE, BIG = "1,2,3,4", "4,3,2,1"


@dataclass(frozen=True)
class Channel:
    name: str
    bits: int
    range: int


CHANNELS = (
    Channel("FSC", 8, 250),
    Channel("LIVE", 16, 65536),
    Channel("MARK", 32, 4294967296),
)
BOUNDARIES = (
    (14, 0, 99),
    (15, 49, 50),
    (15, 50, 500),
    (16, 0, 49),
    (0, 0, 50),
    (249, 256, 4294967295),
    (100, 49, 2147483648),
    (15, 1, 49),
)


def encode(channels, rows, byte_order, *, start=91, gap=17, delimiter="|", edits=()):
    """Pack the supplied values with struct, independently of the oracle parser."""
    codes = {8: "B", 16: "H", 32: "I"}
    prefix = "<" if byte_order == LITTLE else ">"
    pack = struct.Struct(prefix + "".join(codes[channel.bits] for channel in channels))
    data = b"".join(pack.pack(*row) for row in rows)
    constants = [
        ("$MODE", "L"), ("$DATATYPE", "I"), ("$BYTEORD", byte_order),
        ("$TOT", str(len(rows))), ("$PAR", str(len(channels))),
        ("$BEGINANALYSIS", "0"), ("$ENDANALYSIS", "0"),
        ("$BEGINSTEXT", "0"), ("$ENDSTEXT", "0"), ("$NEXTDATA", "0"),
    ]
    for index, channel in enumerate(channels, 1):
        constants.extend([
            (f"$P{index}B", str(channel.bits)),
            (f"$P{index}R", str(channel.range)),
            (f"$P{index}E", "0,0"),
            (f"$P{index}N", channel.name),
        ])

    def text_segment(data_start, data_end):
        fields = dict(constants)
        fields.update({"$BEGINDATA": f"{data_start:08}", "$ENDDATA": f"{data_end:08}"})
        fields.update(edits)
        text = delimiter.join(str(token) for pair in fields.items() for token in pair)
        return f"{delimiter}{text}{delimiter}".encode("ascii")

    data_start = start + len(text_segment(0, 0)) + gap
    data_end = data_start + len(data) - 1
    text = text_segment(data_start, data_end)
    text_end = start + len(text) - 1
    offsets = (start, text_end, data_start, data_end, 0, 0)
    header = ("FCS3.0    " + "".join(f"{value:8d}" for value in offsets)).encode("ascii")
    return header.ljust(start) + text + b" " * gap + data


def valid(name, channels, rows, byte_order, **encoding):
    source = encode(channels, rows, byte_order, **encoding)
    names = [channel.name for channel in channels]
    indices = {role: names.index(label) for role, label in MAPPING.items()}
    scatter, viability, expression = (indices[role] for role in MAPPING)
    cells, live, positive = [], [], []
    for index, row in enumerate(rows):
        if row[scatter] < 15:
            continue
        cells.append(index)
        if row[viability] >= 50:
            continue
        live.append(index)
        if row[expression] >= 50:
            positive.append(index)
    selections = {"cells": cells, "live": live, "positive": positive}
    expected = {
        "status": "computation_completed",
        "source_sha256": sha256(source).hexdigest(),
        "channels": [vars(channel) for channel in channels],
        "byte_order": byte_order,
        "events": [list(row) for row in rows],
        "channel_indices": indices,
        "selections": selections,
        "counts": {"all": len(rows), **{key: len(value) for key, value in selections.items()}},
        "positive_fraction_of_live": len(positive) / len(live) if live else None,
    }
    return name, source, GATES, expected


def public_sample():
    return valid("sample", CHANNELS, BOUNDARIES[:4], LITTLE, start=58, gap=0)


def cases():
    little = valid("little_boundaries", CHANNELS, BOUNDARIES, LITTLE)
    big = valid("big_boundaries", CHANNELS, BOUNDARIES, BIG, delimiter="!")
    extra = (Channel("EXTRA", 16, 65536), CHANNELS[2], CHANNELS[0], CHANNELS[1])
    rng = Random(2804396)
    varied = [
        (rng.randrange(1, 65000), rng.randrange(40, 80), rng.randrange(7, 28), rng.randrange(44, 56))
        for _ in range(71)
    ]
    valid_cases = [
        public_sample(), little, big,
        valid("column_and_row_order", extra, varied, BIG, start=109, gap=0, delimiter=";"),
        valid("no_cells", CHANNELS, [(14, 49, 50), (0, 0, 0)], LITTLE),
        valid("no_live", CHANNELS, [(25, 50, 500), (16, 255, 4294967295)], BIG),
        valid("no_positive", CHANNELS, [(15, 49, 49), (30, 0, 20)], LITTLE),
    ]
    invalid = {
        "duplicate_keyword": encode(CHANNELS, BOUNDARIES, LITTLE, edits=[("$tot", str(len(BOUNDARIES)))]),
        "offset_mismatch": encode(CHANNELS, BOUNDARIES, LITTLE, edits=[("$ENDDATA", "00000100")]),
        "unsupported_bits": encode(CHANNELS, BOUNDARIES, BIG, edits=[("$P1B", "12")]),
        "nonlinear_amplification": encode(CHANNELS, BOUNDARIES, BIG, edits=[("$P2E", "4,1")]),
        "value_out_of_range": encode(CHANNELS, [(250, 0, 20)], LITTLE),
        "trailing_data": little[1] + b" ",
        "truncated_data": big[1][:-1],
        "nonblank_gap": little[1][:60] + b"x" + little[1][61:],
        "compensation_field": encode(CHANNELS, BOUNDARIES, LITTLE, edits=[("$SPILLOVER", "1,MARK,1")]),
    }
    invalid_gates = {
        "wrong_scale": {**GATES, "scale": "calibrated"},
        "missing_channel": {**GATES, "channel_mapping": {**MAPPING, "scatter": "fsc"}},
        "aliased_channel": {**GATES, "channel_mapping": {**MAPPING, "scatter": "MARK"}},
    }
    return [
        *valid_cases,
        *((name, payload, GATES, REJECTED) for name, payload in invalid.items()),
        *((name, little[1], gates, REJECTED) for name, gates in invalid_gates.items()),
    ]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    target = parser.parse_args().output
    target.mkdir(parents=True, exist_ok=True)
    _, source, gates, _ = public_sample()
    (target / "sample.fcs").write_bytes(source)
    (target / "gates.json").write_text(json.dumps(gates, indent=2) + "\n", encoding="utf-8", newline="\n")
