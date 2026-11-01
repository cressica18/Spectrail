#!/usr/bin/env bash
set -euo pipefail

# Copy mounted read-only source repo into ephemeral working directory
cp -a /src/. /work/ || {
    echo "ERROR: Failed to copy source from /src to /work" >&2
    exit 1
}
cd /work

# Common Python project layouts: add /work and /work/src (if present) to PYTHONPATH
if [ -d "/work/src" ]; then
    export PYTHONPATH="/opt/spectrail:/work:/work/src:${PYTHONPATH:-}"
else
    export PYTHONPATH="/opt/spectrail:/work:${PYTHONPATH:-}"
fi
export SPECTRAIL_RESULTS_PATH="/out/results.json"

# Run pytest - let failures propagate (no || true)
# Use --continue-on-collection-errors so one broken test module doesn't abort the entire suite
python -m pytest \
    -p spectrail_plugin \
    -p no:cacheprovider \
    --continue-on-collection-errors \
    --timeout=15 \
    -q \
    --tb=short \
    --junitxml=/out/junit.xml \
    .

# Exit code from pytest is preserved
exit $?

