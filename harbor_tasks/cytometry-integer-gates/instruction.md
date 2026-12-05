# Decode and gate synthetic integer flow cytometry

Write a self-contained Python 3 program at `/app/solve.py` using the standard library. It must execute as `python -I solve.py INPUT.fcs GATES.json OUTPUT.json`. The workspace includes `sample.fcs` and `gates.json`. Evaluation uses additional fixtures with different settings.

## Input formats

The fixture format is a bounded FCS 3.0 subset containing synthetic unsigned detector values. Parse HEADER, primary TEXT and DATA according to the following rules.

- HEADER is 58 bytes. Bytes 0–9 are `FCS3.0    `. The six following eight-byte fields are right-justified ASCII decimal offsets for TEXT start/end, DATA start/end and ANALYSIS start/end. Offsets are zero-based and inclusive. Require nonempty, ordered, disjoint TEXT and DATA after HEADER, both ANALYSIS offsets zero, space-filled gaps, and DATA end at the final byte. Limit source size to 1 MiB and TEXT to 64 KiB.
- The first TEXT byte is a printable ASCII field delimiter. It also separates alternating keys and values and terminates the segment. Require printable ASCII, nonempty fields, complete pairs and unique keys after uppercasing. Treat keys case-insensitively and values as written. Escaped delimiters are outside this subset. Reject `$UNICODE` and compensation or spillover keywords.
- Require `$MODE=L`, `$DATATYPE=I`, and `$BYTEORD` equal to `1,2,3,4` for little-endian or `4,3,2,1` for big-endian. Require `$BEGINANALYSIS`, `$ENDANALYSIS`, `$BEGINSTEXT`, `$ENDSTEXT`, and `$NEXTDATA` all zero. Require `$BEGINDATA` and `$ENDDATA` to match HEADER.
- Require `$TOT` from 1 through 4096 and `$PAR` from 1 through 16. Interpret unsigned decimal keyword fields as 1–10 ASCII digits. Each one-based parameter `n` needs `$PnB` of 8, 16 or 32, `$PnR` from 1 through 2 to the power of its bit width, `$PnE=0,0`, and a unique nonblank `$PnN` channel name of at most 128 characters.
- DATA is a sequence of rows and parameters in stored order, with no padding. Read each sample as unsigned with its declared whole-byte width and byte order. Each value must be lower than its channel’s declared range. Require exact DATA length.

`GATES.json` has exactly two keys, `scale` and `channel_mapping`. The required scale is `arbitrary_synthetic`. The mapping must contain `scatter`, `viability` and `expression`, each mapped to a distinct, case-sensitive stored channel name. Resolve the channel names independently for each input.

## Output

For a valid input, write one JSON object with exactly these fields. Exit with code zero.

| Field | Value |
| --- | --- |
| `status` | `"computation_completed"` |
| `source_sha256` | Lowercase SHA-256 digest of the exact FCS bytes |
| `byte_order` | The stored `$BYTEORD` string |
| `channels` | List of objects with `name`, integer `bits` and integer `range`, in stored order |
| `events` | Entire list of stored rows. All samples are JSON integers. |
| `channel_indices` | Object mapping the three role names to their zero-based column indices |
| `selections` | Object with arrays `cells`, `live` and `positive` of zero-based original row indices in ascending order |
| `counts` | Object with integer counts for `all`, `cells`, `live` and `positive` |
| `positive_fraction_of_live` | Positive count divided by live count, or JSON `null` if live count is zero |

Select cells with scatter ≥ 15. From those cells, select live rows with viability < 50. From live rows, select positive rows with expression ≥ 50. Preserve stored values and row order. Report the gate arithmetic in synthetic detector units.

For malformed or unsupported input, write exactly `{"status":"rejected"}` and exit with code zero. Rejected inputs have no decoded rows or gate selections. Keep both input files unchanged.
