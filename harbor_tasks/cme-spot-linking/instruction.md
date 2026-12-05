# Link synthetic optical spots and preserve the output

Write `/app/solve.py` using the Python standard library. The command is `python solve.py INPUT_JSON OUTPUT_JSON`. Use `sample.json` to try it.

The input has `frame_interval_s`, a positive finite number, and `observations`, a list in arbitrary order. Each observation has a nonnegative integer `observation_id`, a nonnegative integer `frame`, and finite pixel coordinates `x` and `y`. There are at most 256 observations. Reject duplicate IDs with a nonzero exit status and leave any existing output and its temporary sibling untouched.

Process frames in ascending order, then observations within each frame by ascending `observation_id`. Link each observation to the nearest track whose last observation is in the immediately preceding frame. A track can receive at most one observation per frame. Use Euclidean pixel distance with an inclusive two-pixel cutoff. Break distance ties by track creation order. Create a track for an observation if no eligible track is within the cutoff. New tracks receive zero-based `track_id` values in creation order.

Write one JSON object with these fields.

- `tracks` lists tracks in creation order. Each track has `track_id`, `observation_ids` in frame order, and `observed_span_s` equal to `(last_frame - first_frame) * frame_interval_s`.
- `observation_count` counts input observations, including singletons. `track_count` counts tracks and `pair_link_count` counts adjacent observation pairs in the tracks.

Write the complete JSON to the temporary sibling formed by appending `.tmp` to the output path. Replace the output atomically using that file. The temporary sibling may contain a partial write from an interrupted attempt. Assume one writer at a time. After success the temporary sibling is absent. The observations are synthetic and the spans describe the recorded measurements.
