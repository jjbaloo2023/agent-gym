"""Independent geometry measurement using cross-section quadrature."""

from bisect import bisect_left
from itertools import accumulate
from math import pi, sqrt


NAMES = ("inlet", "convergent", "throat", "diffuser", "outlet")
BASELINE = {
    "inlet_diameter_mm": 30, "throat_diameter_mm": 15, "wall_thickness_mm": 2,
    "inlet_length_mm": 20, "convergent_length_mm": 30, "throat_length_mm": 15,
    "diffuser_length_mm": 60, "outlet_length_mm": 20,
}


def areas(radius, thickness):
    disk = pi * radius * radius
    annulus = pi * thickness * (2 * radius + thickness)
    return disk, annulus


def expected_for(dimensions, stations):
    wide = dimensions["inlet_diameter_mm"] * 0.5
    narrow = dimensions["throat_diameter_mm"] * 0.5
    thickness = dimensions["wall_thickness_mm"]
    radii = (wide, wide, narrow, narrow, wide, wide)
    knots = list(accumulate([0, *(dimensions[f"{name}_length_mm"] for name in NAMES)]))
    sections = []
    for index, name in enumerate(NAMES):
        x0, x1 = knots[index:index + 2]
        if x0 == x1:
            continue
        first, last = radii[index:index + 2]
        length = x1 - x0
        endpoint0 = areas(first, thickness)
        midpoint = areas((first + last) / 2, thickness)
        endpoint1 = areas(last, thickness)
        # Sections have linear radii, so Simpson integration is exact for each area.
        fluid, wall = [length * (a + 4 * b + c) / 6 for a, b, c in zip(endpoint0, midpoint, endpoint1)]
        mean_circumference = (2 * pi * first + 2 * pi * last) / 2
        slope = (last - first) / length
        sections.append({
            "name": name, "x0_mm": x0, "x1_mm": x1,
            "inner_r0_mm": first, "inner_r1_mm": last,
            "outer_r0_mm": first + thickness, "outer_r1_mm": last + thickness,
            "fluid_volume_mm3": fluid, "wall_volume_mm3": wall,
            "wetted_area_mm2": mean_circumference * length * sqrt(1 + slope ** 2),
        })

    totals = {"length_mm": knots[-1]}
    for field in ("fluid_volume_mm3", "wall_volume_mm3", "wetted_area_mm2"):
        totals[field] = sum(section[field] for section in sections)

    result = []
    breaks = [section["x1_mm"] for section in sections]
    for station in stations:
        section = sections[bisect_left(breaks, station)]
        left, right = section["x0_mm"], section["x1_mm"]
        radius = ((right - station) * section["inner_r0_mm"] + (station - left) * section["inner_r1_mm"]) / (right - left)
        bore, wall = areas(radius, thickness)
        result.append({
            "x_mm": station, "inner_radius_mm": radius, "outer_radius_mm": radius + thickness,
            "bore_area_mm2": bore, "wall_area_mm2": wall,
        })
    return {"sections": sections, "totals": totals, "stations": result}


def fixture(name, stations, **changed):
    dimensions = BASELINE | changed
    return {
        "name": name,
        "input": {"dimensions": dimensions, "stations_mm": stations},
        "expected": expected_for(dimensions, stations),
    }


def cases():
    return [
        fixture("native_mcp_synthetic_dimensions", [0, 20, 35, 50, 65, 95, 125, 145]),
        fixture("native_mcp_no_stubs", [105, 0, 30, 45, 75, 0], inlet_length_mm=0, outlet_length_mm=0),
        fixture("native_edit_larger_throat", [50, 51.67, 68, 72.25, 128], throat_diameter_mm=16),
        fixture("no_inlet_stub", [0, 3, 30, 45, 105, 125], inlet_length_mm=0),
        fixture("no_outlet_stub", [125, 95, 65, 35, 0], outlet_length_mm=0),
        fixture("asymmetric_fractional", [3.875, 3.75, 8.5, 5, 0, 8.5, 1.625], inlet_diameter_mm=8.75,
                throat_diameter_mm=2.25, wall_thickness_mm=0.625, inlet_length_mm=1.25,
                convergent_length_mm=2.5, throat_length_mm=1.25, diffuser_length_mm=2.5, outlet_length_mm=1),
        fixture("steep_taper_thick_wall", [0, 0.5, 2, 4.25, 6], inlet_diameter_mm=80,
                throat_diameter_mm=1, wall_thickness_mm=7.5, inlet_length_mm=0,
                convergent_length_mm=1, throat_length_mm=1, diffuser_length_mm=3, outlet_length_mm=1),
        fixture("long_shallow_taper_no_stations", [], inlet_diameter_mm=60,
                throat_diameter_mm=59, wall_thickness_mm=0.5, convergent_length_mm=500, diffuser_length_mm=1000),
    ]
