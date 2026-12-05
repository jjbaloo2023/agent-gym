"""Run the Agent Gym analytical baseline with a single local checkpoint."""

import argparse
import json
from pathlib import Path

from pipe_runtime import RunLockedError, run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--steps", type=int, required=True, help="Total proposal budget")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.run_dir, args.steps, args.seed, args.resume)
    except (ValueError, OSError, RunLockedError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
