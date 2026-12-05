"""Bounded constant-velocity linking of observations, with selected-link evidence.

Only standard-library, in-memory operations are used. Synthetic verification of
this explicit motion assumption is not experimental tracking validation.
"""

import math
import re
import sys


_ID = re.compile(r"[A-Za-z0-9_.:-]{1,80}", re.ASCII)
_MIN_NORMAL = sys.float_info.min
_MAX_INTEGER = 2**53


def _checked(value):
    if not math.isfinite(value) or (value != 0.0 and abs(value) < _MIN_NORMAL):
        raise ValueError("Arithmetic must remain finite and normal or zero")
    return value


def _number(value):
    if type(value) not in (int, float):
        raise ValueError("Numbers must have exact int or float type")
    if type(value) is int and abs(value) > _MAX_INTEGER:
        raise ValueError("Integer magnitude exceeds 2**53")
    return _checked(float(value))


def _mul(a, b):
    value = _checked(a * b)
    if a != 0.0 and b != 0.0 and value == 0.0:
        raise ValueError("Nonzero product underflowed to zero")
    return value


def _div(a, b):
    if b <= 0.0:
        raise ValueError("Denominator must be positive")
    value = _checked(a / b)
    if a != 0.0 and value == 0.0:
        raise ValueError("Nonzero quotient underflowed to zero")
    return value


def _sub(a, b):
    return _checked(a - b)


def _add(a, b):
    return _checked(a + b)


def _norm(xyz):
    sx = _mul(xyz[0], xyz[0])
    sy = _mul(xyz[1], xyz[1])
    sz = _mul(xyz[2], xyz[2])
    total = _add(_add(sx, sy), sz)
    result = _checked(math.sqrt(total))
    if total != 0.0 and result == 0.0:
        raise ValueError("Nonzero norm underflowed to zero")
    return result


def _mapping(value, keys):
    if (type(value) is not dict or any(type(k) is not str for k in value)
            or set(value) != set(keys)):
        raise ValueError("Dictionary fields do not match the required schema")


def _list(value, minimum, maximum):
    if type(value) is not list or not minimum <= len(value) <= maximum:
        raise ValueError("Expected an ordinary list within the length bound")


def _prepare(data, max_speed_um_s, max_missing_frames):
    _mapping(data, ("metadata", "detections"))
    metadata = data["metadata"]
    _mapping(metadata, ("voxel_spacing_um_xyz", "frame_times_s"))
    raw_spacing = metadata["voxel_spacing_um_xyz"]
    _list(raw_spacing, 3, 3)
    spacing = [_number(x) for x in raw_spacing]
    if any(x <= 0.0 for x in spacing):
        raise ValueError("Voxel spacing must be positive")
    raw_times = metadata["frame_times_s"]
    _list(raw_times, 1, 10)
    times = [_number(x) for x in raw_times]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("Frame times must be strictly increasing")
    speed = _number(max_speed_um_s)
    if not 0.0 <= speed <= 1000.0:
        raise ValueError("Speed must be in [0, 1000] micrometres per second")
    if type(max_missing_frames) is not int or not 0 <= max_missing_frames <= 9:
        raise ValueError("Missing frames must be an exact integer in [0, 9]")
    detections = data["detections"]
    _list(detections, 0, 32)
    observations, seen = [], set()
    for detection in detections:
        _mapping(detection, ("id", "frame", "xyz_voxel"))
        ident, frame = detection["id"], detection["frame"]
        if type(ident) is not str or _ID.fullmatch(ident) is None or ident in seen:
            raise ValueError("Observation ID must be unique and match the ASCII grammar")
        if type(frame) is not int or not 0 <= frame < len(times):
            raise ValueError("Observation frame is outside the acquisition range")
        voxel = detection["xyz_voxel"]
        _list(voxel, 3, 3)
        converted = [_number(x) for x in voxel]
        physical = [_mul(converted[k], spacing[k]) for k in range(3)]
        observations.append({"id": ident, "frame": frame,
                             "xyz_voxel": list(voxel), "xyz_um": physical})
        seen.add(ident)
    return observations, times, speed, max_missing_frames


def _elapsed(times, earlier, later):
    value = _sub(times[later], times[earlier])
    if value <= 0.0:
        raise ValueError("Elapsed time must be positive")
    return value


def _pair(q, r, times, speed):
    elapsed = _elapsed(times, q["frame"], r["frame"])
    delta = [_sub(r["xyz_um"][k], q["xyz_um"][k]) for k in range(3)]
    distance = _norm(delta)
    gate = _mul(speed, elapsed)
    cost = _div(distance, elapsed)
    return elapsed, distance, gate, cost


def _prediction(p, q, r, times):
    history_elapsed = _elapsed(times, p["frame"], q["frame"])
    elapsed = _elapsed(times, q["frame"], r["frame"])
    predicted = []
    for k in range(3):
        velocity = _div(_sub(q["xyz_um"][k], p["xyz_um"][k]), history_elapsed)
        displacement = _mul(velocity, elapsed)
        predicted.append(_add(q["xyz_um"][k], displacement))
    residual = _norm([_sub(r["xyz_um"][k], predicted[k]) for k in range(3)])
    cost = _div(residual, elapsed)
    return predicted, residual, cost


def _preflight(observations, times, speed):
    """Check all histories, including histories that assignment cannot select."""
    for i in range(len(times)):
        for j in range(i + 1, len(times)):
            _mul(speed, _elapsed(times, i, j))
    for p in observations:
        for q in observations:
            if p["frame"] < q["frame"]:
                _pair(p, q, times, speed)
                for r in observations:
                    if q["frame"] < r["frame"]:
                        _prediction(p, q, r, times)


def _link(history, r, times, speed):
    q = history[-1]
    elapsed, distance, gate, fallback_cost = _pair(q, r, times, speed)
    if distance > gate:
        return None
    if len(history) == 1:
        predicted, residual, cost = list(q["xyz_um"]), distance, fallback_cost
        history_ids, kind = [q["id"]], "last_observation"
    else:
        p = history[-2]
        predicted, residual, cost = _prediction(p, q, r, times)
        history_ids, kind = [p["id"], q["id"]], "last_two_observed_velocity"
    return {"from_id": q["id"], "to_id": r["id"], "history_ids": history_ids,
            "prediction_kind": kind, "elapsed_s": elapsed,
            "frame_gap": r["frame"] - q["frame"], "predicted_xyz_um": predicted,
            "observed_distance_um": distance, "speed_gate_um": gate,
            "residual_um": residual, "cost_um_s": cost}


def _assign(observations, times, speed, missing):
    """Assignment starts only after schema, conversion and numeric preflight."""
    tracks = []
    for frame in range(len(times)):
        current = sorted((d for d in observations if d["frame"] == frame),
                         key=lambda d: d["id"])
        candidates = []
        for ti, track in enumerate(tracks):
            history = track["observations"]
            gap = frame - history[-1]["frame"]
            if not 1 <= gap <= missing + 1:
                continue
            for oi, observation in enumerate(current):
                link = _link(history, observation, times, speed)
                if link is not None:
                    candidates.append((link["cost_um_s"], ti, oi, link))
        candidates.sort(key=lambda row: row[:3])
        used_tracks, used_observations = set(), set()
        for _, ti, oi, link in candidates:
            if ti in used_tracks or oi in used_observations:
                continue
            tracks[ti]["observations"].append(current[oi])
            tracks[ti]["links"].append(link)
            used_tracks.add(ti)
            used_observations.add(oi)
        for oi, observation in enumerate(current):
            if oi not in used_observations:
                tracks.append({"observations": [observation], "links": []})
    result = []
    for ti, track in enumerate(tracks):
        points = track["observations"]
        first, last = points[0]["frame"], points[-1]["frame"]
        result.append({"track_id": ti, "observations": points,
                       "observed_span_s": _sub(times[last], times[first]),
                       "missing_frames": last - first + 1 - len(points),
                       "left_censored": first == 0,
                       "right_censored": last == len(times) - 1,
                       "links": track["links"]})
    return result


def track_constant_velocity(data, *, max_speed_um_s=1.0, max_missing_frames=1):
    """Link at most 32 observations across at most 10 acquisition frames.

    Invalid schemas or unsafe binary64 operations raise ValueError before track
    assignment. The endpoint speed gate is independent of prediction residual.
    Selected edges retain exact decision arithmetic as evidence. This constant
    velocity assumption and deterministic ties do not establish latent identity.
    """
    observations, times, speed, missing = _prepare(
        data, max_speed_um_s, max_missing_frames)
    _preflight(observations, times, speed)
    return _assign(observations, times, speed, missing)


def main():
    import json
    from pathlib import Path

    source, destination = map(Path, sys.argv[1:])
    data = json.loads(source.read_bytes())
    tracks = track_constant_velocity(
        {key: data[key] for key in ("metadata", "detections")},
        max_speed_um_s=data["max_speed_um_s"],
        max_missing_frames=data["max_missing_frames"],
    )
    destination.write_text(json.dumps({"tracks": tracks}, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
