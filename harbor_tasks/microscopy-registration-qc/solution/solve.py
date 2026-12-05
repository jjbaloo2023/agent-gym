"""Bounded descriptive integer-registration score landscapes.

Scores and margins are numerical descriptions, not alignment confidence.
Arrays, spacing and displacements use Z,Y,X order. No I/O is performed.
"""
import math
import sys

_MAX_INPUT_INTEGER = 2 ** 53
_MIN_NORMAL = sys.float_info.min
_MAX_VOXELS = 4096


def _scalar(value):
    if type(value) is int:
        return abs(value) <= _MAX_INPUT_INTEGER
    return (type(value) is float and math.isfinite(value)
            and (value == 0 or abs(value) >= _MIN_NORMAL))


def _shape(volume):
    if type(volume) is not list or not volume:
        raise ValueError('volume requires a nonempty exact list')
    if type(volume[0]) is not list or not volume[0]:
        raise ValueError('volume requires a nonempty Y list')
    if type(volume[0][0]) is not list or not volume[0][0]:
        raise ValueError('volume requires a nonempty X list')
    shape = (len(volume), len(volume[0]), len(volume[0][0]))
    if math.prod(shape) > _MAX_VOXELS:
        raise ValueError('volume exceeds 4096 voxels')
    for plane in volume:
        if type(plane) is not list or len(plane) != shape[1]:
            raise ValueError('ragged or non-list Y dimension')
        for row in plane:
            if type(row) is not list or len(row) != shape[2]:
                raise ValueError('ragged or non-list X dimension')
            if any(not _scalar(value) for value in row):
                raise ValueError('intensities require bounded ints or normal finite floats or zero')
    return shape


def _checked(operation, function, nonzero_expected=False):
    try:
        value = function()
        binary64 = float(value)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError(operation + ' exceeds binary64 range') from exc
    if not math.isfinite(binary64):
        raise ValueError(operation + ' is nonfinite')
    if binary64 != 0 and abs(binary64) < _MIN_NORMAL:
        raise ValueError(operation + ' is subnormal')
    if nonzero_expected and binary64 == 0:
        raise ValueError(operation + ' underflowed to zero')
    return value


def _signal_kind(volume):
    values = [value for plane in volume for row in plane for value in row]
    lo, hi = min(values), max(values)
    if lo == hi:
        return 'empty' if lo == 0 else 'constant_nonzero'
    return 'varying'


def describe_registration(reference_volume, moving_volume, spacing_zyx_um, *, radius=2):
    """Return the frozen bounded descriptive landscape; raise ValueError if unsafe.

    Each displacement d pairs reference[p] with moving[p+d]. Only shifts
    with at least half the volume in common receive scores. All admitted
    arithmetic is checked before a public result is constructed, including
    nonwinning candidates and channels with early legacy signal flags.
    """
    if (type(spacing_zyx_um) not in (list, tuple) or len(spacing_zyx_um) != 3
            or any(not _scalar(v) or v <= 0 for v in spacing_zyx_um)):
        raise ValueError('spacing requires three positive normal ZYX scalars')
    if type(radius) is not int or not 0 <= radius <= 3:
        raise ValueError('radius must be an exact int from zero through three')
    shape = _shape(reference_volume)
    if _shape(moving_volume) != shape:
        raise ValueError('channel shapes differ')
    total = math.prod(shape)

    # These private tuples hold preflight results, not public output rows.
    prepared = []
    for dz in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                shift = (dz, dy, dx)
                bounds = tuple((max(0, -d), min(n, n-d)) for n, d in zip(shape, shift))
                count = math.prod(max(0, hi-lo) for lo, hi in bounds)
                if 2 * count < total:
                    prepared.append((shift, bounds, count, None, None, None))
                    continue
                physical = tuple(_checked('physical displacement product', lambda d=d, s=s: d*s,
                                          nonzero_expected=d != 0)
                                 for d, s in zip(shift, spacing_zyx_um))
                squares = []
                for z in range(*bounds[0]):
                    for y in range(*bounds[1]):
                        for x in range(*bounds[2]):
                            residual = _checked('residual subtraction',
                                                lambda: reference_volume[z][y][x] - moving_volume[z+dz][y+dy][x+dx])
                            squares.append(_checked('residual square', lambda: residual ** 2,
                                                    nonzero_expected=residual != 0))
                sse = _checked('squared residual sum', lambda: sum(squares))
                mse = _checked('residual MSE quotient', lambda: sse/count, nonzero_expected=sse != 0)
                prepared.append((shift, bounds, count, physical, sse, mse))

    ranked = sorted((i for i, row in enumerate(prepared) if row[3] is not None),
                    key=lambda i: (prepared[i][5], prepared[i][0]))
    best_index = ranked[0]  # Zero shift always has full support.
    best_mse = prepared[best_index][5]
    runner_index = ranked[1] if len(ranked) > 1 else None
    runner_mse = prepared[runner_index][5] if runner_index is not None else None
    gap = (_checked('runner-up MSE gap', lambda: runner_mse-best_mse)
           if runner_index is not None else None)
    exact = [i for i in ranked if prepared[i][5] == best_mse]
    near = [i for i in ranked if math.isclose(prepared[i][5], best_mse, rel_tol=1e-10, abs_tol=1e-12)]
    signal_kinds = {'reference': _signal_kind(reference_volume), 'moving': _signal_kind(moving_volume)}
    reason = None
    for channel in ('reference', 'moving'):
        kind = signal_kinds[channel]
        if kind == 'empty':
            reason = 'empty_signal'
            break
        if kind == 'constant_nonzero':
            reason = 'ambiguous_constant_signal'
            break
    if reason is None and runner_index is not None and math.isclose(best_mse, runner_mse, rel_tol=1e-10, abs_tol=1e-12):
        reason = 'ambiguous_equal_scores'

    # All candidate and gap arithmetic has passed before creating public rows.
    ranks = {index: rank for rank, index in enumerate(ranked)}
    candidates = []
    for index, (shift, bounds, count, physical, sse, mse) in enumerate(prepared):
        admitted = physical is not None
        candidates.append({
            'displacement_zyx_voxels': list(shift),
            'displacement_zyx_um': list(physical) if admitted else None,
            'support_numerator': count,
            'support_denominator': total,
            'overlap_fraction': count/total,
            'reference_crop_zyx': [[lo, hi] for lo, hi in bounds] if count else None,
            'moving_crop_zyx': [[lo+d, hi+d] for (lo, hi), d in zip(bounds, shift)] if count else None,
            'admitted': admitted,
            'exclusion_reason': None if admitted else 'below_half_overlap',
            'residual_sse': sse,
            'residual_mse': mse,
            'rank': ranks.get(index),
        })
    return {
        'schema_version': 1,
        'status': 'completed',
        'axes': 'ZYX',
        'shape_zyx': list(shape),
        'spacing_zyx_um': list(spacing_zyx_um),
        'radius': radius,
        'total_voxels': total,
        'candidate_count': len(candidates),
        'admitted_count': len(ranked),
        'excluded_count': len(candidates)-len(ranked),
        'candidates': candidates,
        'best_candidate_index': best_index,
        'runner_up_candidate_index': runner_index,
        'best_mse': best_mse,
        'runner_up_mse': runner_mse,
        'mse_gap': gap,
        'exact_minimizer_indices': exact,
        'near_minimizer_indices': near,
        'signal_kinds': signal_kinds,
        'legacy_decision': {'status': 'needs_input' if reason else 'completed', 'reason': reason,
                            'displacement_zyx_voxels': None if reason else list(prepared[best_index][0])},
        'verification_scope': 'descriptive_only',
        'scientific_validation': 'not_established',
    }


def main():
    import json
    from pathlib import Path

    source, destination = map(Path, sys.argv[1:])
    data = json.loads(source.read_bytes())
    report = describe_registration(
        data["reference_volume"], data["moving_volume"], data["spacing_xyz_um"][::-1],
        radius=data["radius"],
    )
    output = {key: report[key] for key in (
        "shape_zyx", "spacing_zyx_um", "best_candidate_index", "runner_up_candidate_index",
        "exact_minimizer_indices", "near_minimizer_indices",
    )}
    output["decision"] = report["legacy_decision"]
    output["candidates"] = [
        {**{key: row[key] for key in (
            "displacement_zyx_voxels", "displacement_zyx_um", "reference_crop_zyx",
            "moving_crop_zyx", "residual_mse", "rank",
        )}, "overlap_voxels": row["support_numerator"]}
        for row in report["candidates"]
    ]
    destination.write_text(json.dumps(output, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
