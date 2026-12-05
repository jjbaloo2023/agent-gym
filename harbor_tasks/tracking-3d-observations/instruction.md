# Link synthetic 3D observations with motion evidence

Create `/app/solve.py` using the Python standard library. Run it as `python solve.py INPUT_JSON OUTPUT_JSON`. Use the supplied synthetic `sample.json` to exercise the command. The same command will be run on additional acquisitions.

The input object has `metadata` with `voxel_spacing_um_xyz` and `frame_times_s`, `detections` with one `id`, zero-based `frame` and `xyz_voxel` tuple per observation, plus `max_speed_um_s` and `max_missing_frames`. There are at most 32 detections and 1 to 10 strictly increasing acquisition times, in seconds. Detection IDs are unique ASCII strings. Coordinates and positive spacing are in XYZ order. Speed and the number of missing frames are nonnegative. Inputs use ordinary finite numbers. Detections may arrive in arbitrary order, and frames can be empty.

Process frames in acquisition order. Multiply the XYZ voxel coordinates by the corresponding spacing to obtain physical positions in micrometers.

1. For each existing track and current observation, compute elapsed acquisition time and the number of missing frames since the track's last observation. The pair is eligible if the missing-frame count is at most the configured limit and the Euclidean distance between the observed endpoints is at most `max_speed_um_s * elapsed_s`.
2. For a one-observation track, predict its last observed position. For a track with at least two observations, extrapolate the velocity between its last two observations over the elapsed time. Calculate residual as Euclidean distance from the predicted position to the current observation. The assignment cost is residual divided by elapsed time.
3. Sort all eligible pairs for the frame by cost, track creation order and observation ID, ascending. Accept pairs greedily, using each track and observation at most once in the frame. Start a track for each unmatched observation in ascending ID order. Give tracks zero-based IDs in creation order.

Write the JSON object `{"tracks": [...]}`. Return tracks in creation order. Each track has these fields.

- `track_id`, and `observations` in frame order. Each observation has its original `id`, `frame`, `xyz_voxel` and the computed `xyz_um`.
- `observed_span_s` gives the elapsed time between the first and last observations. `missing_frames` counts absent interior frames. `left_censored` and `right_censored` indicate an observation at the first or last acquisition frame, respectively.
- `links` gives one evidence object for each consecutive pair, in frame order. Report `from_id`, `to_id`, `history_ids`, `prediction_kind` as `"last_observation"` or `"last_two_observed_velocity"`, `elapsed_s`, `frame_gap` as the difference in frame indices, `predicted_xyz_um`, `observed_distance_um`, `speed_gate_um`, `residual_um` and `cost_um_s`. In `history_ids`, list exactly the observations used to make that prediction, in frame order. This is one ID for `"last_observation"` and two IDs for `"last_two_observed_velocity"`.

Retain each input observation exactly once. The declared association rule can be verified on synthetic observations. The censor flags describe acquisition boundaries.
