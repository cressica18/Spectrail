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

# JavaScript/TypeScript project
if [ -f "package.json" ] && [ ! -f "pom.xml" ] && [ ! -f "build.gradle" ] && [ ! -f "build.gradle.kts" ] && [ ! -f "pytest.ini" ] && [ ! -f "setup.py" ] && [ ! -f "pyproject.toml" ]; then
    if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
        if [ -f "package-lock.json" ]; then
            npm ci --prefer-offline --no-audit --no-fund --ignore-scripts 2>&1 | tail -60 || npm install --prefer-offline --no-audit --no-fund --ignore-scripts 2>&1 | tail -60
        elif [ -f "yarn.lock" ]; then
            if command -v yarn >/dev/null 2>&1; then yarn install --frozen-lockfile --ignore-scripts 2>&1 | tail -60 || yarn install --ignore-scripts 2>&1 | tail -60; else npm install --prefer-offline --no-audit --no-fund --ignore-scripts 2>&1 | tail -60; fi
        elif [ -f "pnpm-lock.yaml" ]; then
            if command -v pnpm >/dev/null 2>&1; then pnpm install --frozen-lockfile --ignore-scripts 2>&1 | tail -60 || pnpm install --ignore-scripts 2>&1 | tail -60; else npm install --prefer-offline --no-audit --no-fund --ignore-scripts 2>&1 | tail -60; fi
        elif [ -f "package.json" ]; then
            npm install --prefer-offline --no-audit --no-fund --ignore-scripts 2>&1 | tail -60 || true
        fi
        TEST_EXIT=0
        if grep -q '"test"' package.json 2>&1; then
            npm test -- --watchAll=false --runInBand --ci --reporters=default --json --outputFile=/work/jest-results.json 2>&1 | tail -100 || TEST_EXIT=$?
        fi
        if [ ! -f "/work/jest-results.json" ] || [ ! -s "/work/jest-results.json" ]; then
            npx --yes jest --runInBand --ci --json --outputFile=/work/jest-results.json 2>&1 | tail -80 || true
        fi
        if [ ! -f "/work/jest-results.json" ] || [ ! -s "/work/jest-results.json" ]; then
            npx --yes vitest run --reporter=json 2>&1 | tail -80 || true
        fi
        if [ ! -f "/work/jest-results.json" ] || [ ! -s "/work/jest-results.json" ]; then
            npx --yes mocha --reporter json 2>&1 | tail -80 || true
        fi
        python /opt/spectrail/js_to_spectrail.py 2>&1 | tail -30 || true
        exit 0
    else
        echo "Node/npm not available" >&2
        python -c "
import json,os
d={'executed':False,'error_code':'MISSING_RUNTIME','raw_error':'Node.js not available','total':0,'passed':0,'failed':0,'errors':0,'skipped':0,'items':[],'collection_errors':[]}
os.makedirs('/out',exist_ok=True)
open('/out/results.json','w').write(json.dumps(d))
" 2>&1 | tail -5
        exit 0
    fi
fi

# Java project
if [ -f "pom.xml" ]; then
    if command -v mvn >/dev/null 2>&1; then
        mvn test 2>&1 | tail -120 || true
        # Try to convert surefire reports
        python /opt/spectrail/java_to_spectrail.py 2>&1 | tail -40 || true
        exit 0
    else
        echo "Maven not available" >&2
        python -c "
import json,os
d={'executed':False,'error_code':'MISSING_RUNTIME','raw_error':'Maven not available in container','total':0,'passed':0,'failed':0,'errors':0,'skipped':0,'items':[],'collection_errors':[]}
os.makedirs('/out',exist_ok=True)
open('/out/results.json','w').write(json.dumps(d))
" 2>&1 | tail -5
        exit 0
    fi
elif [ -f "build.gradle" ] || [ -f "build.gradle.kts" ]; then
    if command -v gradle >/dev/null 2>&1 || command -v ./gradlew >/dev/null 2>&1; then
        if [ -f "gradlew" ]; then chmod +x gradlew && ./gradlew test 2>&1 | tail -120 || true; else gradle test 2>&1 | tail -120 || true; fi
        python /opt/spectrail/java_to_spectrail.py 2>&1 | tail -40 || true
        exit 0
    else
        echo "Gradle not available" >&2
        python -c "
import json,os
d={'executed':False,'error_code':'MISSING_RUNTIME','raw_error':'Gradle not available in container','total':0,'passed':0,'failed':0,'errors':0,'skipped':0,'items':[],'collection_errors':[]}
os.makedirs('/out',exist_ok=True)
open('/out/results.json','w').write(json.dumps(d))
" 2>&1 | tail -5
        exit 0
    fi
fi

# C++ project: static analysis only; no execution support implemented.
if ls *.cpp *.cc *.cxx *.hpp *.h *.hh 1>/dev/null 2>&1; then
    python -c "
import json,os
d={'executed':False,'error_code':'UNSUPPORTED_LANGUAGE','raw_error':'C++ test execution not implemented; static analysis only','total':0,'passed':0,'failed':0,'errors':0,'skipped':0,'items':[],'collection_errors':[]}
os.makedirs('/out',exist_ok=True)
open('/out/results.json','w').write(json.dumps(d))
"
    exit 0
fi

# Python project (default)
python -m pytest -p spectrail_plugin -p no:cacheprovider --continue-on-collection-errors --timeout=15 -q --tb=short --junitxml=/out/junit.xml .
exit $?
