#!/bin/sh
set -eu
test_dir=$(dirname "$0")
mkdir -p /logs/verifier
if /usr/bin/python3 "$test_dir/evaluate.py" --reference "$test_dir/reference" \
    --submission /workspace --output /logs/verifier/valve-geometry.json; then
    printf '1\n' > /logs/verifier/reward.txt
else
    printf '0\n' > /logs/verifier/reward.txt
fi
