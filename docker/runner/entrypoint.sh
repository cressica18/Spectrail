#!/usr/bin/env bash
set -euo pipefail

# Copy mounted read-only source repo into ephemeral working directory
cp -r /src/* /work/
cd /work

# Execute fixed pytest command using the trusted in-image plugin
export PYTHONPATH="/opt/spectrail:${PYTHONPATH:-.}"
export SPECTRAIL_RESULTS_PATH="/out/results.json"

python -m pytest \
    -p spectrail_plugin \
    -p no:cacheprovider \
    --timeout=15 \
    -q \
    --tb=short \
    --junitxml=/out/junit.xml \
    . || true
