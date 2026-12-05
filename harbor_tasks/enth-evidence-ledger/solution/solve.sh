#!/bin/bash
set -euo pipefail
here="$(cd -- "$(dirname -- "$0")" && pwd)"
cp -- "$here/solve.py" /app/solve.py
