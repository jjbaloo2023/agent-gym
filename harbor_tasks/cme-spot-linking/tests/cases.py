"""Deterministic held-out observations and independently specified tracks."""


def fixture(name, observations, tracks, *, interval=1, stale=False, duplicate=False):
    return {
        "name": name,
        "input": {
            "frame_interval_s": interval,
            "observations": [
                dict(observation_id=identity, frame=frame, x=x, y=y)
                for identity, frame, x, y in observations
            ],
        },
        "tracks": tracks,
        "stale": stale,
        "duplicate": duplicate,
    }


def original_acquisition():
    rows = []
    tracks = []
    for identity, start, end in ((0, 0, 23), (1, 3, 18), (2, 7, 21)):
        tracks.append(list(range(len(rows), len(rows) + end - start + 1)))
        for frame in range(start, end + 1):
            rows.append((len(rows), frame, 10 + identity * 30 + frame * 0.4,
                         10 + identity * 20 + frame * 0.2))
    return fixture("original_cme_baseline", rows[::-1], tracks)


def cases():
    return [
        original_acquisition(),
        fixture("empty", [], []),
        fixture("single_spot", [(90, 6, -8, 2)], [[90]], interval=0.75),
        fixture("horizontal_and_diagonal_gate", [
            (0, 4, 0, 0), (1, 4, 40, 40), (2, 4, 90, 90),
            (3, 5, 1.2, 1.6), (4, 5, 41.5, 41.5), (5, 5, 92.000001, 90),
        ], [[0, 3], [1], [2], [4], [5]], interval=0.25),
        fixture("frame_gap", [
            (4, 13, 7, 9), (1, 9, 7, 9), (8, 10, 7, 9), (5, 14, 7, 9),
        ], [[1, 8], [4, 5]], interval=2.5),
        fixture("one_spot_per_track_per_frame", [
            (3, 1, -1.7, 0), (1, 0, 3, 0), (2, 1, 1.4, 0), (0, 0, 0, 0),
        ], [[0, 2], [1], [3]]),
        fixture("ties_use_creation_order", [
            (40, 0, -1, 0), (31, 0, 1, 0), (9, 1, -1, 0), (2, 1, 0, 0),
        ], [[31, 2], [40, 9]]),
        fixture("previous_frame_endpoint", [
            (21, 0, 0, 0), (8, 2, 4, 0), (12, 1, 2, 0), (7, 3, 6, 0),
        ], [[21, 12, 8, 7]], interval=0.1),
        fixture("same_frame_new_tracks", [(4, 0, 0, 0), (3, 0, 0, 0)], [[3], [4]]),
        fixture("recover_abandoned_write", [(2, 1, 4, 7), (5, 2, 4, 7)], [[2, 5]], stale=True),
        fixture("duplicate_leaves_previous_output", [
            (2, 1, 4, 7), (2, 8, 4, 7),
        ], None, stale=True, duplicate=True),
        fixture("duplicate_without_previous_output", [
            (13, 1, 0, 0), (13, 1, 1, 1),
        ], None, duplicate=True),
    ]
