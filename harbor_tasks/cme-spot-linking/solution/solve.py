"""Adapt the synthetic CME observation linker to the Harbor file contract."""

import json
import math
import sys
from itertools import groupby
from pathlib import Path


def solve(document):
    rows = ordered(document["observations"])
    if len({row["observation_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate observation_id")

    tracks = []
    for frame, batch in groupby(rows, key=lambda row: row["frame"]):
        available = {index for index, track in enumerate(tracks) if track[-1]["frame"] == frame - 1}
        for row in batch:
            distance, index = min(
                ((distance_to(row, tracks[index][-1]), index) for index in available),
                default=(math.inf, -1),
            )
            if distance <= 2:
                tracks[index].append(row)
                available.remove(index)
            else:
                tracks.append([row])

    return {
        "tracks": [
            {
                "track_id": index,
                "observation_ids": [row["observation_id"] for row in track],
                "observed_span_s": (track[-1]["frame"] - track[0]["frame"]) * document["frame_interval_s"],
            }
            for index, track in enumerate(tracks)
        ],
        "observation_count": len(rows),
        "track_count": len(tracks),
        "pair_link_count": len(rows) - len(tracks),
    }


def ordered(rows):
    return sorted(rows, key=lambda row: (row["frame"], row["observation_id"]))


def distance_to(row, previous):
    return math.hypot(row["x"] - previous["x"], row["y"] - previous["y"])


def main():
    source, output = map(Path, sys.argv[1:])
    result = solve(json.loads(source.read_text(encoding="utf-8")))
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(json.dumps(result, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(output)


if __name__ == "__main__":
    main()
