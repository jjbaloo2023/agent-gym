#!/bin/bash
set -euo pipefail
mkdir -p /logs/verifier
chmod 0700 /tests /logs/verifier
python -I /tests/grade.py /app --reward-dir /logs/verifier
