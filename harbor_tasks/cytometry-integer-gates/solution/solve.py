"""Bounded lossless subset reader for synthetic FCS 3.0 integer fixtures.

This is a strict project subset, not a fully conformant FCS reader.  It does
not apply compensation, transforms, gains, gates, or calibrated units.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


MAX_FILE_BYTES = 1024 * 1024
MAX_READ_BYTES = MAX_FILE_BYTES + 1
MAX_TEXT_BYTES = 65536
MAX_EVENTS = 4096
MAX_PARAMETERS = 16


class FCSIntegerImportError(ValueError):
    """Malformed, inaccessible, or unsupported input in the project subset."""


def _source_snapshot(path):
    try:
        name = os.fspath(path)
    except Exception as exc:
        raise FCSIntegerImportError("path must be a string or path-like value") from exc
    if not isinstance(name, str):
        raise FCSIntegerImportError("path must resolve to a string")
    try:
        with Path(name).open("rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise FCSIntegerImportError("source must be a regular file")
            if before.st_size > MAX_FILE_BYTES:
                raise FCSIntegerImportError("source exceeds 1 MiB limit")
            raw = handle.read(MAX_READ_BYTES)
            after = os.fstat(handle.fileno())
    except FCSIntegerImportError:
        raise
    except (OSError, ValueError) as exc:
        raise FCSIntegerImportError("cannot read source") from exc
    if not stat.S_ISREG(after.st_mode):
        raise FCSIntegerImportError("source must remain a regular file")
    if after.st_size > MAX_FILE_BYTES or len(raw) > MAX_FILE_BYTES:
        raise FCSIntegerImportError("source exceeds 1 MiB limit")
    if before.st_size != after.st_size or len(raw) != after.st_size:
        raise FCSIntegerImportError("source size changed during bounded snapshot")
    return raw


def _header_uint(raw, start):
    field = raw[start:start + 8]
    try:
        token = field.decode("ascii")
    except UnicodeDecodeError as exc:
        raise FCSIntegerImportError("HEADER offset is not ASCII") from exc
    digits = token.lstrip(" ")
    if not digits or not re.fullmatch(r"[0-9]+", digits) or token != digits.rjust(8):
        raise FCSIntegerImportError("HEADER offsets require right-justified decimal digits")
    return int(digits)


def _text(raw):
    if not raw or not 32 <= raw[0] <= 126:
        raise FCSIntegerImportError("TEXT requires one printable ASCII delimiter")
    delim = raw[0]
    if raw[-1] != delim or bytes((delim, delim)) in raw:
        raise FCSIntegerImportError("TEXT boundaries, empty fields, or escapes are unsupported")
    if any(byte < 32 or byte > 126 for byte in raw):
        raise FCSIntegerImportError("TEXT must contain printable ASCII only")
    fields = raw[1:-1].split(bytes((delim,)))
    if not fields or len(fields) % 2:
        raise FCSIntegerImportError("TEXT must contain complete keyword/value pairs")
    original = {}
    lookup = {}
    for key_bytes, value_bytes in zip(fields[::2], fields[1::2]):
        if not key_bytes or not value_bytes:
            raise FCSIntegerImportError("TEXT keywords and values must be nonempty")
        key = key_bytes.decode("ascii")
        value = value_bytes.decode("ascii")
        normalized = key.upper()
        if normalized in lookup:
            raise FCSIntegerImportError("duplicate TEXT keyword")
        compact = re.sub(r"[^A-Z0-9]", "", normalized)
        if ("SPILL" in compact or "COMPENS" in compact or compact in {"COMP", "COMPMATRIX"}
                or re.fullmatch(r"COMP[0-9]+", compact)):
            raise FCSIntegerImportError("compensation metadata is unsupported")
        original[key] = value
        lookup[normalized] = value
    if "$UNICODE" in lookup:
        raise FCSIntegerImportError("Unicode TEXT is unsupported")
    return original, lookup


def _uint(value, label):
    if not re.fullmatch(r"[0-9]{1,10}", value):
        raise FCSIntegerImportError(label + " must be 1..10 ASCII decimal digits")
    return int(value)


def load_fcs_integer(path):
    """Return ``(events, metadata)`` from one bounded source snapshot.

    Supports only the explicitly restricted FCS3.0 unsigned whole-byte subset
    documented by the project contract. All event values remain Python ints.
    """
    raw = _source_snapshot(path)
    if len(raw) < 58 or raw[:6] != b"FCS3.0":
        raise FCSIntegerImportError("complete FCS3.0 HEADER required")
    if raw[6:10] != b"    ":
        raise FCSIntegerImportError("reserved HEADER bytes must be spaces")
    text_start, text_end, data_start, data_end, analysis_start, analysis_end = (
        _header_uint(raw, start) for start in range(10, 58, 8)
    )
    if analysis_start != 0 or analysis_end != 0:
        raise FCSIntegerImportError("ANALYSIS segments are unsupported")
    if not (58 <= text_start <= text_end < data_start <= data_end < len(raw)):
        raise FCSIntegerImportError("HEADER segment offsets are invalid")
    if data_end != len(raw) - 1:
        raise FCSIntegerImportError("DATA must end exactly at EOF")
    if text_end - text_start + 1 > MAX_TEXT_BYTES:
        raise FCSIntegerImportError("TEXT exceeds 64 KiB limit")
    if any(byte != 32 for byte in raw[58:text_start]):
        raise FCSIntegerImportError("unused pre-TEXT gap must contain spaces")
    if any(byte != 32 for byte in raw[text_end + 1:data_start]):
        raise FCSIntegerImportError("unused TEXT/DATA gap must contain spaces")
    text, fields = _text(raw[text_start:text_end + 1])

    required = ("$BEGINANALYSIS", "$ENDANALYSIS", "$BEGINSTEXT", "$ENDSTEXT",
                "$NEXTDATA", "$BEGINDATA", "$ENDDATA", "$MODE", "$DATATYPE",
                "$BYTEORD", "$TOT", "$PAR")
    if any(key not in fields for key in required):
        raise FCSIntegerImportError("required global TEXT keyword is missing")
    for key in ("$BEGINANALYSIS", "$ENDANALYSIS", "$BEGINSTEXT", "$ENDSTEXT", "$NEXTDATA"):
        if _uint(fields[key], key) != 0:
            raise FCSIntegerImportError("analysis, supplemental TEXT, or next dataset unsupported")
    if (_uint(fields["$BEGINDATA"], "$BEGINDATA") != data_start
            or _uint(fields["$ENDDATA"], "$ENDDATA") != data_end):
        raise FCSIntegerImportError("TEXT and HEADER DATA offsets disagree")
    if fields["$MODE"] != "L" or fields["$DATATYPE"] != "I":
        raise FCSIntegerImportError("only list-mode integer FCS3.0 is supported")
    byte_order = fields["$BYTEORD"]
    if byte_order not in ("1,2,3,4", "4,3,2,1"):
        raise FCSIntegerImportError("unsupported byte order")
    endian = "little" if byte_order == "1,2,3,4" else "big"
    event_count = _uint(fields["$TOT"], "$TOT")
    channel_count = _uint(fields["$PAR"], "$PAR")
    if not 1 <= event_count <= MAX_EVENTS or not 1 <= channel_count <= MAX_PARAMETERS:
        raise FCSIntegerImportError("event or parameter count outside project bounds")

    for key in fields:
        match = re.fullmatch(r"\$P([0-9]+)[A-Z]+", key)
        if match:
            token = match.group(1)
            if len(token) > len(str(channel_count)):
                raise FCSIntegerImportError("parameter keyword index is out of range")
            index = int(token)
            if token != str(index) or not 1 <= index <= channel_count:
                raise FCSIntegerImportError("parameter keyword index is noncanonical or out of range")

    channels = []
    names = set()
    widths = []
    ranges = []
    for index in range(1, channel_count + 1):
        prefix = "$P" + str(index)
        required_parameter = (prefix + "B", prefix + "R", prefix + "E", prefix + "N")
        if any(key not in fields for key in required_parameter):
            raise FCSIntegerImportError("required parameter metadata is missing")
        bits = _uint(fields[prefix + "B"], prefix + "B")
        if bits not in (8, 16, 32):
            raise FCSIntegerImportError("only 8, 16, and 32-bit whole-byte parameters are supported")
        value_range = _uint(fields[prefix + "R"], prefix + "R")
        if not 1 <= value_range <= (1 << bits):
            raise FCSIntegerImportError("parameter range is invalid for stored width")
        if fields[prefix + "E"] != "0,0":
            raise FCSIntegerImportError("nonlinear or undefined amplification unsupported")
        name = fields[prefix + "N"]
        if not 1 <= len(name) <= 128 or not name.strip(" ") or name in names:
            raise FCSIntegerImportError("parameter names must be nonblank, bounded, and unique")
        names.add(name)
        widths.append(bits)
        ranges.append(value_range)
        channels.append({
            "index": index,
            "name": name,
            "marker": fields.get(prefix + "S"),
            "unit": None,
            "range": value_range,
            "bits": bits,
            "amplification": "0,0",
        })

    expected_data_bytes = event_count * sum(bits // 8 for bits in widths)
    if data_end - data_start + 1 != expected_data_bytes:
        raise FCSIntegerImportError("DATA length does not match event and parameter sizes")
    events = []
    position = data_start
    for _ in range(event_count):
        row = []
        for bits, value_range in zip(widths, ranges):
            byte_count = bits // 8
            value = int.from_bytes(raw[position:position + byte_count], endian, signed=False)
            position += byte_count
            if value >= value_range:
                raise FCSIntegerImportError("stored value exceeds declared parameter range")
            row.append(value)
        events.append(row)
    if position != data_end + 1:
        raise FCSIntegerImportError("DATA decoding did not consume exact segment")

    metadata = {
        "schema_version": 1,
        "import_subset": "FCS3.0_unsigned_byte_aligned_strict_v1",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_bytes": len(raw),
        "version": "FCS3.0",
        "event_count": event_count,
        "channel_count": channel_count,
        "datatype": "I",
        "byte_order": byte_order,
        "channels": channels,
        "text": text,
        "offsets": {"text_start": text_start, "text_end": text_end,
                    "data_start": data_start, "data_end": data_end},
        "units_status": "unknown; no calibrated units established",
        "transformations": [],
        "compensation": "not_applied",
        "scientific_validation": "not_run",
    }
    return events, metadata


def gate_report(events, metadata, config):
    roles = ("scatter", "viability", "expression")
    if not isinstance(config, dict) or set(config) != {"scale", "channel_mapping"}:
        raise ValueError("expected scale and channel_mapping")
    if config["scale"] != "arbitrary_synthetic":
        raise ValueError("synthetic scale required")
    mapping = config["channel_mapping"]
    if not isinstance(mapping, dict) or set(mapping) != set(roles):
        raise ValueError("invalid channel role mapping")
    labels = [mapping[role] for role in roles]
    if any(not isinstance(label, str) for label in labels) or len(set(labels)) != len(roles):
        raise ValueError("channel names must be distinct")
    by_name = {channel["name"]: i for i, channel in enumerate(metadata["channels"])}
    indices = {role: by_name[mapping[role]] for role in roles}
    cells = [i for i, row in enumerate(events) if row[indices["scatter"]] >= 15]
    live = [i for i in cells if events[i][indices["viability"]] < 50]
    positive = [i for i in live if events[i][indices["expression"]] >= 50]
    selections = {"cells": cells, "live": live, "positive": positive}
    return {
        "status": "computation_completed",
        "source_sha256": metadata["source_sha256"],
        "byte_order": metadata["byte_order"],
        "channels": [
            {key: channel[key] for key in ("name", "bits", "range")}
            for channel in metadata["channels"]
        ],
        "events": events,
        "channel_indices": indices,
        "selections": selections,
        "counts": {"all": len(events), **{name: len(ids) for name, ids in selections.items()}},
        "positive_fraction_of_live": len(positive) / len(live) if live else None,
    }


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


if __name__ == "__main__":
    source, gates, destination = map(Path, sys.argv[1:])
    try:
        events, metadata = load_fcs_integer(source)
        config = json.loads(gates.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        report = gate_report(events, metadata, config)
    except (KeyError, OSError, ValueError):
        report = {"status": "rejected"}
    destination.write_text(json.dumps(report, allow_nan=False) + "\n", encoding="utf-8")
