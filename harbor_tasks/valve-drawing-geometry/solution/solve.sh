#!/bin/sh
set -eu
source_dir=$(dirname "$0")
cp "$source_dir/V-A-solid.step" "$source_dir/V-A-fluid.step" /workspace/
