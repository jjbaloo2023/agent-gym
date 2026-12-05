# Audit integer registration between two channels

Create `/app/solve.py` using the Python standard library. Run it as `python solve.py INPUT_JSON OUTPUT_JSON`. Use the supplied synthetic `sample.json` to exercise the command. The same command will be run on additional channel pairs.

The input object has `axes` equal to `"ZYX"`, `reference_volume` and `moving_volume` as nested ZYX arrays, `spacing_xyz_um` in XYZ order and `radius` as a nonnegative integer. The arrays have matching nonempty rectangular dimensions and at most 4096 voxels each. The radius is at most 3. Intensities are finite numbers, spacing is finite and positive, and arithmetic on the supplied values fits in binary64.

Search all integer translations `d` in `[-radius, radius]^3` in ascending lexicographic ZYX order. A translation pairs `reference[p]` with `moving[p+d]` wherever both indices are valid. Use their common support and admit shifts with at least half the original volume in common. Score the admitted pairs with the mean squared intensity residual. Sum squared residuals with Python's `sum` in ZYX order before dividing by the overlap count. The physical displacement is the componentwise product of `d` and spacing in ZYX order.

Write one JSON object with these fields.

- `shape_zyx` and `spacing_zyx_um` give the array shape and reordered input spacing.
- `candidates` lists one object per searched translation, including excluded translations. Each row has `displacement_zyx_voxels` and `overlap_voxels`. Report both half-open crop bounds in `reference_crop_zyx` and `moving_crop_zyx` as three `[low, high]` pairs, or use `null` for both on empty support. Also report `displacement_zyx_um`, `residual_mse` and `rank`. Use `null` for these last three fields when a shift is excluded.
- `rank` is zero-based among admitted translations in increasing MSE order, with lexicographic ZYX order for exact ties.
- `best_candidate_index` and `runner_up_candidate_index` are zero-based indices into `candidates`. Use `null` for the runner-up when only one shift is admitted.
- `exact_minimizer_indices` lists candidate indices whose MSE equals the best MSE. `near_minimizer_indices` includes every admitted candidate whose MSE is close to the best according to `math.isclose` with relative tolerance `1e-10` and absolute tolerance `1e-12`. Put both lists in rank order.
- `decision` has `status`, `reason` and `displacement_zyx_voxels`. Inspect the reference channel first, then the moving channel. Use `"needs_input"` with `"empty_signal"` if the first constant channel is all zero, or `"ambiguous_constant_signal"` if it is nonzero. If both channels vary and the best and runner-up MSE are close by the same tolerance, use `"needs_input"` with `"ambiguous_equal_scores"`. For any `"needs_input"` decision, use `null` for the displacement. Otherwise use `"completed"`, `null` for the reason and the best shift for the displacement. Populate the candidate list even for a `"needs_input"` decision.

These data support synthetic numerical verification only. A unique minimum can occur even when the generating displacement falls outside the allowed overlap.
