"""Freeze analytically labeled synthetic volumes from the Agent Gym benchmark."""

import gzip
import hashlib
import json
import math
import random
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "benchmarks" / "microscopy-3d"
sys.path.insert(0, str(SOURCE))

from baseline import segment


def scenario(name, shape, spacing, groups, *, seed=1, boundary_values=False):
    shape = tuple(shape)
    nx, ny, nz = shape
    rng = random.Random(seed)
    count = math.prod(shape)
    intensity = [99 if boundary_values else rng.randint(10, 95) for _ in range(count)]
    labels = [0] * count

    def index(point):
        x, y, z = point
        if not (0 <= x < nx and 0 <= y < ny and 0 <= z < nz):
            raise ValueError(f"{name}: out-of-bounds component fixture")
        return (z * ny + y) * nx + x

    measurements = []
    for label, points in enumerate(sorted(groups, key=lambda group: min(map(index, group))), 1):
        for point in points:
            offset = index(point)
            if labels[offset]:
                raise ValueError(f"{name}: overlapping declared components")
            labels[offset] = label
            intensity[offset] = 100 if boundary_values else rng.randint(100, 255)
        measurements.append({
            "label": label,
            "voxel_count": len(points),
            "volume_um3": len(points) * math.prod(spacing),
            "centroid_um": [((sum(point[axis] for point in points) / len(points)) + 0.5) * step
                            for axis, step in enumerate(spacing)],
        })
    expected = {"labels": labels, "measurements": measurements}
    observed_labels, observed_measurements = segment(intensity, shape, spacing)
    numeric_agreement = all(
        actual["label"] == intended["label"]
        and actual["voxel_count"] == intended["voxel_count"]
        and math.isclose(actual["volume_um3"], intended["volume_um3"], rel_tol=1e-12)
        and all(math.isclose(a, b, rel_tol=1e-12)
                for a, b in zip(actual["centroid_um"], intended["centroid_um"]))
        for actual, intended in zip(observed_measurements, measurements)
    )
    if observed_labels != labels or len(observed_measurements) != len(measurements) or not numeric_agreement:
        raise ValueError(f"{name}: analytic fixture and Agent Gym baseline disagree")
    return {"name": name, "input": {
        "shape_xyz": shape, "spacing_xyz_um": spacing, "intensity_u8": intensity,
    }, "expected": expected}


def points_in_ellipsoid(shape, spacing, center, radii):
    return [(x, y, z)
            for z in range(shape[2]) for y in range(shape[1]) for x in range(shape[0])
            if sum((((position + 0.5) * step - midpoint) / radius) ** 2
                   for position, step, midpoint, radius
                   in zip((x, y, z), spacing, center, radii)) <= 1]


def freeze():
    fixtures = [
        scenario("inclusive_threshold", (3, 1, 1), (0.5, 1.5, 2.0),
                 [[(0, 0, 0), (1, 0, 0)]], boundary_values=True),
        scenario("empty_foreground", (3, 4, 2), (1.0, 0.5, 2.0), [], boundary_values=True),
        scenario("x_row_wrap", (4, 2, 1), (1.0, 0.5, 2.0),
                 [[(3, 0, 0)], [(0, 1, 0)]]),
        scenario("y_plane_wrap", (4, 2, 2), (1.0, 0.5, 2.0),
                 [[(0, 1, 0)], [(0, 0, 1)]]),
        scenario("edge_and_corner_contacts", (4, 4, 4), (1.0, 0.5, 2.0),
                 [[(0, 0, 0)], [(1, 1, 0)], [(2, 2, 1)], [(2, 3, 2)]]),
        scenario("faces_across_three_axes", (3, 4, 5), (0.2, 0.4, 1.5),
                 [[(0, 1, 0), (1, 1, 0), (1, 2, 0), (1, 2, 1),
                   (1, 2, 2), (1, 2, 3), (2, 2, 3)], [(2, 3, 4)]]),
        scenario("singleton_dimension", (1, 1, 6), (0.5, 3.0, 1.25),
                 [[(0, 0, 0), (0, 0, 1)], [(0, 0, 4), (0, 0, 5)]]),
        scenario("dense_foreground", (4, 3, 2), (0.25, 0.75, 1.5),
                 [[(x, y, z) for z in range(2) for y in range(3) for x in range(4)]]),
    ]
    shape = (40, 36, 24)
    spacing = (0.2, 0.2, 0.6)
    objects = [((1.8, 2.0, 4.5), (0.8, 0.7, 1.5)),
               ((5.2, 4.7, 9.0), (1.0, 0.9, 1.8)),
               ((5.8, 1.7, 3.3), (0.6, 0.7, 1.2))]
    groups = [points_in_ellipsoid(shape, spacing, center, radii) for center, radii in objects]
    fixtures.append(scenario("anisotropic_ellipsoids", shape, spacing, groups, seed=314159))
    sample = scenario(
        "public_sample", (4, 3, 3), (0.5, 1.0, 1.5),
        [[(1, 0, 0), (1, 1, 0), (1, 1, 1)], [(3, 2, 1), (3, 2, 2)]],
    )["input"]
    payload = {
        "scope": "synthetic_verification",
        "source_sha256": {"baseline.py": hashlib.sha256((SOURCE / "baseline.py").read_bytes()).hexdigest()},
        "cases": fixtures,
    }
    encoded = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
    (HERE / "cases.json.gz").write_bytes(gzip.compress(encoded, mtime=0))
    (HERE.parent / "environment" / "workspace" / "sample.json").write_bytes(
        (json.dumps(sample, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    freeze()
