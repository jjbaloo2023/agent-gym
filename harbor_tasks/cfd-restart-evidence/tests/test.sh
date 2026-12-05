#!/bin/sh
set -eu
mkdir -p /logs/verifier
chmod 700 "$(dirname "$0")" /logs/verifier
if python "$(dirname "$0")/grade.py" /workspace/bundle /workspace/audit.py > /logs/verifier/cfd-evidence.json; then
    printf '1\n' > /logs/verifier/reward.txt
else
    printf '0\n' > /logs/verifier/reward.txt
fi
