#!/bin/bash
set -euo pipefail

mkdir -p /logs/verifier
if python3 -I /tests/verify.py /app; then
    echo 1 > /logs/verifier/reward.txt
else
    echo 0 > /logs/verifier/reward.txt
fi
