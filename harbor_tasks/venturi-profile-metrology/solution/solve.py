"""Closed-form section measurements for an axisymmetric Venturi."""

import json
import math
import sys
from pathlib import Path


def frustum_volume(start, end, length):
    return math.pi * length * (start * start + start * end + end * end) / 3


def measure(dimensions, stations):
    inlet = dimensions["inlet_diameter_mm"] / 2
    throat = dimensions["throat_diameter_mm"] / 2
    thickness = dimensions["wall_thickness_mm"]
    sections = []
    x = 0
    for name, start, end in (
        ("inlet", inlet, inlet), ("convergent", inlet, throat), ("throat", throat, throat),
        ("diffuser", throat, inlet), ("outlet", inlet, inlet),
    ):
        length = dimensions[f"{name}_length_mm"]
        if length == 0:
            continue
        fluid = frustum_volume(start, end, length)
        outer_start = start + thickness
        outer_end = end + thickness
        sections.append({
            "name": name, "x0_mm": x, "x1_mm": x + length,
            "inner_r0_mm": start, "inner_r1_mm": end,
            "outer_r0_mm": outer_start, "outer_r1_mm": outer_end,
            "fluid_volume_mm3": fluid,
            "wall_volume_mm3": frustum_volume(outer_start, outer_end, length) - fluid,
            "wetted_area_mm2": math.pi * (start + end) * math.hypot(length, end - start),
        })
        x += length

    totals = {"length_mm": x}
    for key in ("fluid_volume_mm3", "wall_volume_mm3", "wetted_area_mm2"):
        totals[key] = math.fsum(section[key] for section in sections)

    measurements = []
    for station in stations:
        section = next((item for item in sections if station <= item["x1_mm"]), sections[-1])
        fraction = (station - section["x0_mm"]) / (section["x1_mm"] - section["x0_mm"])
        radius = section["inner_r0_mm"] + fraction * (section["inner_r1_mm"] - section["inner_r0_mm"])
        outer = radius + thickness
        measurements.append({
            "x_mm": station, "inner_radius_mm": radius, "outer_radius_mm": outer,
            "bore_area_mm2": math.pi * radius ** 2,
            "wall_area_mm2": math.pi * (outer ** 2 - radius ** 2),
        })
    return {"sections": sections, "totals": totals, "stations": measurements}


def main():
    input_file, output_file = map(Path, sys.argv[1:])
    document = json.loads(input_file.read_text(encoding="utf-8"))
    result = measure(document["dimensions"], document["stations_mm"])
    output_file.write_text(json.dumps(result, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
