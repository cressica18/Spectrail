#!/usr/bin/env python3
import json
import os
import sys

out_path = os.environ.get("SPECTRAIL_RESULTS_PATH", "/out/results.json")
os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)

# Try to parse jest json if exists
jest_json = "/work/jest-results.json"
vitest_json = "/work/vitest-results.json"

results_data = {
    "executed": True,
    "total": 0,
    "passed": 0,
    "failed": 0,
    "errors": 0,
    "skipped": 0,
    "items": [],
    "collection_errors": [],
}

try:
    if os.path.exists(jest_json):
        with open(jest_json) as f:
            data = json.load(f)
        results_data["total"] = data.get("numTotalTests", 0)
        results_data["passed"] = data.get("numPassedTests", 0)
        results_data["failed"] = data.get("numFailedTests", 0)
        results_data["skipped"] = data.get("numPendingTests", 0) + data.get("numTodoTests", 0)
        for suite in data.get("testResults", []):
            for test in suite.get("assertionResults", []):
                status = test.get("status")
                outcome = "passed" if status == "passed" else ("skipped" if status in ("pending", "todo") else "failed")
                item = {
                    "nodeid": test.get("fullName") or test.get("title"),
                    "outcome": outcome,
                    "phase": "call",
                    "duration": 0.0,
                }
                if outcome == "failed":
                    item["is_assertion_failure"] = True
                    item["exc_type"] = "AssertionError"
                    failure_msgs = test.get("failureMessages", [])
                    if failure_msgs:
                        item["message_tail"] = failure_msgs[0][:400]
                results_data["items"].append(item)
    else:
        # Create minimal results if tests ran but no structured output
        results_data["executed"] = True
        results_data["total"] = 0
        results_data["items"] = []
except Exception as e:
    print(f"Error converting JS results: {e}", file=sys.stderr)

with open(out_path, "w") as f:
    json.dump(results_data, f, indent=2)
