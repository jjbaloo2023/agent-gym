# Measure a parametric Venturi profile

Write a standard-library Python program at `/app/solve.py`. Run it as `python solve.py INPUT_JSON OUTPUT_JSON`. Use `sample.json` to exercise the original synthetic toolchain dimensions.

The input object has `dimensions` and `stations_mm`. Dimensions are `inlet_diameter_mm`, `throat_diameter_mm`, `wall_thickness_mm`, `inlet_length_mm`, `convergent_length_mm`, `throat_length_mm`, `diffuser_length_mm` and `outlet_length_mm`. All dimensions are finite. The throat diameter is smaller than the inlet diameter. The inlet and outlet straight sections may have length zero. Other dimensions are positive. Stations are finite axial coordinates from zero through the total length, inclusive. They may be repeated or out of order.

Build the inner radius profile from the five sections in order. The `inlet` and `outlet` use the inlet radius. The `convergent` tapers linearly from the inlet radius to the throat radius. The `throat` has constant throat radius. The `diffuser` tapers linearly from the throat radius to the inlet radius. Omit zero-length sections. Add the wall thickness radially to the inner profile to obtain the outer profile.

Write one JSON object with these fields.

- `sections` lists the retained axial sections in order. Each has `name`, `x0_mm`, `x1_mm`, `inner_r0_mm`, `inner_r1_mm`, `outer_r0_mm`, `outer_r1_mm`, `fluid_volume_mm3`, `wall_volume_mm3` and `wetted_area_mm2`.
- `totals` has `length_mm`, `fluid_volume_mm3`, `wall_volume_mm3` and `wetted_area_mm2`.
- `stations` lists the requested stations in input order. Each has `x_mm`, `inner_radius_mm`, `outer_radius_mm`, `bore_area_mm2` and `wall_area_mm2`.

The fluid occupies the inner solid of revolution. The wall occupies the outer solid with the fluid volume removed. Report wetted area along the sloped or straight inner sidewalls. Exclude the circular end faces and section interfaces. At each station, report the bore disk area and the wall annulus area. Include enough numerical precision for relative agreement within `1e-8`.
