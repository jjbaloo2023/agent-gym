#!/bin/bash
set -euo pipefail

python3 "$(dirname "$0")/solve.py" "${1:-/app}"
