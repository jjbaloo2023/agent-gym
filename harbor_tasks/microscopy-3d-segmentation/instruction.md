# Segment a 3D intensity volume and measure its components

Create `/app/solve.py` using the Python standard library. Run it as `python solve.py INPUT_JSON OUTPUT_JSON`. Use `sample.json` to exercise the command. The same command will be run on additional synthetic volumes.

The input object contains `shape_xyz` with three positive integers, `spacing_xyz_um` with three positive finite numbers in micrometers, and `intensity_u8` with one integer from 0 through 255 per voxel. The flat array stores X fastest, then Y, then Z. The linear index of voxel `(x,y,z)` is `(z * size_y + y) * size_x + x`. Each spatial dimension is at most 48. The input contains at most 65,536 voxels and 256 foreground components.

1. A voxel is foreground when its intensity is at least 100.
2. Segment foreground into six-neighbor connected components. A neighbor shares a face and lies inside the volume.
3. Give components consecutive positive integer labels in order of their smallest linear voxel indices. Use label 0 for background.
4. Measure the voxel count, volume and centroid for each component. Volume is its voxel count times the product of the three spacing values. The center of voxel `(x,y,z)` is `((x+0.5)*spacing_x, (y+0.5)*spacing_y, (z+0.5)*spacing_z)`. The component centroid is the mean of its voxel centers, in XYZ order.

Write a JSON object with `labels` as one flat array in the input order and `measurements` as an array of objects in ascending label order. Each measurement contains `label`, `voxel_count`, `volume_um3` and `centroid_um`. An empty foreground yields an all-zero label array and an empty measurements array. Retain components that touch volume boundaries.

This task measures agreement with known synthetic shapes and declared voxel spacing.
