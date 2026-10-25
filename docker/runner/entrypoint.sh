#!/usr/bin/env bash
set -euo pipefail

# Copy mounted read-only source repo into ephemeral working directory
# Use rsync for better handling of edge cases
rsync -a --ignore-missing-args /src/ /work/ || {
    echo "ERROR: Failed to copy source from /src to /work" >&2
    exit 1
}
cd /work

# Execute fixed pytest command using the trusted in-image plugin
export PYTHONPATH="/opt/spectrail:${PYTHONPATH:-.}"
export SPECTRAIL_RESULTS_PATH="/out/results.json"

# Run pytest - let failures propagate (no || true)
# The backend handles timeout and interprets results
python -m pytest \
    -p spectrail_plugin \
    -p no:cacheprovider \
    --timeout=15 \
    -q \
    --tb=short \
    --junitxml=/out/junitxml \
    .

# Exit code from pytest is preserved
exit $?
