#!/usr/bin/env bash
set -euo pipefail
test_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
mkdir -p /logs/verifier
chmod 700 "$test_dir" /logs/verifier
python -B "$test_dir/grade.py" "${1:-/app}" --reward-dir /logs/verifier
