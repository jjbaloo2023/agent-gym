"""Standalone oracle using the Agent Gym synthetic segmentation baseline."""

import json
import math
import sys
from pathlib import Path


def segment(volume, shape, spacing):
    if not volume or len(volume) != math.prod(shape):
        raise ValueError('empty or inconsistent volume')
    if len(spacing) != 3 or any(v <= 0 or not math.isfinite(v) for v in spacing):
        raise ValueError('spacing must contain three positive finite values')
    nx, ny, nz = shape
    labels = [0] * len(volume)
    components = []
    for seed, value in enumerate(volume):
        if value < 100 or labels[seed]:
            continue
        label = len(components) + 1
        labels[seed] = label
        queue = [seed]
        points = []
        while queue:
            index = queue.pop()
            z, rem = divmod(index, nx * ny)
            y, x = divmod(rem, nx)
            points.append((x, y, z))
            for xx, yy, zz in ((x-1,y,z),(x+1,y,z),(x,y-1,z),(x,y+1,z),(x,y,z-1),(x,y,z+1)):
                if 0 <= xx < nx and 0 <= yy < ny and 0 <= zz < nz:
                    neighbor = (zz * ny + yy) * nx + xx
                    if volume[neighbor] >= 100 and not labels[neighbor]:
                        labels[neighbor] = label
                        queue.append(neighbor)
        components.append({'label': label, 'voxel_count': len(points),
                           'volume_um3': len(points) * math.prod(spacing),
                           'centroid_um': [sum(p[a] + 0.5 for p in points) / len(points) * spacing[a] for a in range(3)]})
    return labels, components


def main():
    source, destination = map(Path, sys.argv[1:])
    data = json.loads(source.read_bytes())
    labels, measurements = segment(data["intensity_u8"], data["shape_xyz"], data["spacing_xyz_um"])
    result = {"labels": labels, "measurements": measurements}
    destination.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
