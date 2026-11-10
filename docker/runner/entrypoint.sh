#!/usr/bin/env bash
set -euo pipefail

cp -a /src/. /work/ || { echo "ERROR: Failed to copy source" >&2; exit 1; }
cd /work

if [ -d "/work/src" ]; then
    export PYTHONPATH="/opt/spectrail:/work:/work/src:${PYTHONPATH:-}"
else
    export PYTHONPATH="/opt/spectrail:/work:${PYTHONPATH:-}"
fi
export SPECTRAIL_RESULTS_PATH="/out/results.json"

if [ -f "package.json" ] && [ ! -f "pytest.ini" ] && [ ! -f "setup.py" ] && [ ! -f "pyproject.toml" ]; then
    if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
        if [ -f "package-lock.json" ]; then
            npm ci --prefer-offline --no-audit --no-fund 2>&1 | tail -40 || npm install --prefer-offline --no-audit --no-fund 2>&1 | tail -40
        elif [ -f "yarn.lock" ]; then
            if command -v yarn >/dev/null 2>&1; then yarn install --frozen-lockfile 2>&1 | tail -40 || yarn install 2>&1 | tail -40; else npm install --prefer-offline --no-audit --no-fund 2>&1 | tail -40; fi
        elif [ -f "pnpm-lock.yaml" ]; then
            if command -v pnpm >/dev/null 2>&1; then pnpm install --frozen-lockfile 2>&1 | tail -40 || pnpm install 2>&1 | tail -40; else npm install --prefer-offline --no-audit --no-fund 2>&1 | tail -40; fi
        elif [ -f "package.json" ]; then
            npm install --prefer-offline --no-audit --no-fund 2>&1 | tail -40 || true
        fi
        if grep -q '"test"' package.json 2>&1; then
            npm test -- --watchAll=false --runInBand --ci --reporters=default --json --outputFile=/work/jest-results.json 2>&1 | tail -80 || npm test -- --run 2>&1 | tail -80 || npm test 2>&1 | tail -80 || true
        else
            npx --yes jest --runInBand --ci --json --outputFile=/work/jest-results.json 2>&1 | tail -80 || npx --yes vitest run --reporter=json 2>&1 | tail -80 || npx --yes mocha 2>&1 | tail -80 || true
        fi
        python /opt/spectrail/js_to_spectrail.py 2>&1 | tail -20 || true
        exit 0
    else
        echo "Node/npm not available" >&2; exit 1
    fi
fi

python -m pytest -p spectrail_plugin -p no:cacheprovider --continue-on-collection-errors --timeout=15 -q --tb=short --junitxml=/out/junit.xml .
exit $?
