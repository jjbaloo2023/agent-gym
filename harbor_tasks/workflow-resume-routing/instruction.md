# Reconstruct a workflow resume

Write a self-contained Python 3 program at `/app/solve.py` using the standard library. The grader runs `python -I solve.py INPUT.json OUTPUT.json`. Read the input and write the predicted resume record as JSON. `sample.json` is available for development. Additional cases vary workflow topology, statuses, inputs and transition budgets.

The input has a `workflow` graph, a `checkpoint` projection and a `resume` object. The graph contains `max_steps` and a list of nodes with `id`, `inputs`, `next` and explicit `routes` keyed by outcome. The saved checkpoint already passed the runtime's compatibility checks. It contains `status`, `terminal_status`, `current_node`, `step`, `state`, `history` and `in_flight`. History entries have `node_id`, `step` and `status`. The in-flight entry is either null or an object with `node_id` and `step`. The resume contains a `state_updates` object and a nullable `max_transitions`. No case exhausts a wall-clock budget.

## Resume rules

1. An in-flight record makes the run `unknown` without another node invocation. Preserve the in-flight record and saved state, even if state updates or outcome routes were supplied.
2. A checkpoint at `needs_input` resumes only when shallow-merging the supplied updates changes its saved state. If rejected, return the saved checkpoint without modification. If accepted, retry its current node and keep its existing history.
3. Other terminal checkpoints return the saved checkpoint if the update object is empty. With a nonempty update object, reject and keep the checkpoint.
4. A paused checkpoint resumes at its saved current node after shallow-merging the update object. A previously completed invocation is retained in history. It never executes merely because the controller resumed. A graph edge can intentionally revisit a node.
5. Before each new invocation, if the cumulative step budget is exhausted, set status and terminal status to `unknown` and retain the current node. Otherwise, if the per-resume transition limit has been reached, set status to `paused` and terminal status to null. A null transition limit is unlimited.
6. For each invocation, increment step by one and apply the node's projected handler behavior below. Append its invocation record to history and include its node ID in `new_calls`.
7. A `needs_input` result stops at the current node. For other results, select an explicit route for that status if present. In the absence of such a route, use `next` only for `completed`. If no destination exists, clear the current node and make the outcome terminal. For terminal results, both status fields hold that outcome.

## Projected handlers

Node `inputs` contain a static `outcome` and `updates`. A normal invocation returns that outcome and shallow-merges those updates into state, including updates from normal failed results. The special outcome `timeout` becomes `unknown` without applying the node's updates. The special outcome `interrupt` describes a call already in flight in the input checkpoint and is never invoked during resume.

Some nodes have an input called `require`. If that key is missing from state, the invocation returns `needs_input` with no updates. Otherwise the node follows its static outcome and copies the required value to the state key named by its `copy_to` input. The copy is part of the node update. Use exact JSON types throughout.

## Output

Write one object with exactly three fields. Set `accepted` to a boolean indicating whether the resume was accepted. Set `checkpoint` to the predicted post-resume projection with the same seven keys as the input checkpoint. Set `new_calls` to the ordered list of node IDs invoked during this resume. Keep the input file unchanged.
