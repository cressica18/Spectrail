"""
docker/runner/spectrail_plugin.py
=================================
Trusted Pytest plugin for SpecTrail sandboxed execution.
Captures per-test structured execution telemetry into results.json:
- Exact failing file and line number
- Distinguishes AssertionError from non-assertion errors (TypeError, ImportError, etc.)
- Captures test phase, duration, and collection errors
"""

import json
import os
import sys
import traceback
from typing import Any

def pytest_sessionstart(session):
    """Reset global records at the start of a test session."""
    global _TEST_RECORDS, _COLLECTION_ERRORS
    _TEST_RECORDS = []
    _COLLECTION_ERRORS = []


def pytest_collectreport(report):
    """Capture collection errors so one bad module doesn't hide others."""
    if report.failed:
        err_msg = str(report.longrepr)
        _COLLECTION_ERRORS.append(f"{report.nodeid}: {err_msg[:300]}")


def pytest_runtest_makereport(item, call):
    """Hook called when a test report is being made for each phase."""
    pass


def pytest_runtest_logreport(report):
    """Process each test phase report (setup, call, teardown)."""
    # Only record if it's the call phase, or if setup/teardown failed or skipped
    if report.when == "call" or report.failed or report.skipped:
        outcome = report.outcome  # 'passed', 'failed', 'skipped'
        exc_type = None
        is_assertion_failure = False
        failing_file = None
        failing_line = None
        message_tail = None

        if report.failed:
            if report.when in ("setup", "teardown"):
                outcome = "error"
            # Check if this was a timeout
            longrepr_str = str(report.longrepr)
            if "Timeout" in longrepr_str or "timed out" in longrepr_str.lower():
                outcome = "timeout"
                exc_type = "TimeoutError"
            elif hasattr(report, "longrepr") and hasattr(report.longrepr, "reprcrash"):
                crash = report.longrepr.reprcrash
                failing_file = getattr(crash, "path", None)
                failing_line = getattr(crash, "lineno", None)
                message = getattr(crash, "message", "")
                message_tail = message[:400]

                # Check exception type
                if hasattr(report.longrepr, "reprtraceback"):
                    # Find last entry or crash info
                    pass

                # Inspect exception in excinfo if available.
                # pytest.raises(expected) that does not receive the expected
                # exception calls pytest.fail("DID NOT RAISE ..."), and
                # pytest.fail() called directly also produces a "Failed"
                # exception. Both are assertion failures even though the
                # reported exc_type is "Failed" rather than "AssertionError".
                if "DID NOT RAISE" in message or message.startswith("Failed:"):
                    exc_type = "AssertionError"
                    is_assertion_failure = True
                elif "AssertionError" in longrepr_str or "assert " in message:
                    exc_type = "AssertionError"
                    is_assertion_failure = True
                elif "TypeError" in longrepr_str:
                    exc_type = "TypeError"
                elif "ImportError" in longrepr_str or "ModuleNotFoundError" in longrepr_str:
                    exc_type = "ImportError"
                else:
                    # Extract exception class name from first line or message
                    first_line = longrepr_str.splitlines()[-1] if longrepr_str else ""
                    exc_type = first_line.split(":")[0].strip() or "Exception"
            else:
                # String representation fallback
                lines = longrepr_str.splitlines()
                message_tail = lines[-1] if lines else ""
                if "AssertionError" in longrepr_str:
                    exc_type = "AssertionError"
                    is_assertion_failure = True
                else:
                    exc_type = "Exception"

        # Check existing record for this nodeid to avoid duplicate recording on teardown
        existing = next((r for r in _TEST_RECORDS if r["nodeid"] == report.nodeid), None)
        if existing:
            # If call succeeded but teardown failed, update outcome
            if report.failed:
                existing["outcome"] = outcome
                existing["phase"] = report.when
                existing["exc_type"] = exc_type
                existing["is_assertion_failure"] = is_assertion_failure
                existing["failing_file"] = failing_file
                existing["failing_line"] = failing_line
                existing["message_tail"] = message_tail
            return

        record = {
            "nodeid": report.nodeid,
            "outcome": outcome,
            "phase": report.when,
            "exc_type": exc_type,
            "is_assertion_failure": is_assertion_failure,
            "failing_file": failing_file,
            "failing_line": failing_line,
            "message_tail": message_tail,
            "duration": round(report.duration, 4),
        }
        _TEST_RECORDS.append(record)


def pytest_sessionfinish(session, exitstatus):
    """Write results.json to the designated output path."""
    out_path = os.environ.get("SPECTRAIL_RESULTS_PATH", "/out/results.json")
    if out_path.startswith("/out") and not os.path.exists("/out"):
        # Local or test execution fallback
        out_path = "results.json"

    passed_count = sum(1 for r in _TEST_RECORDS if r["outcome"] == "passed")
    failed_count = sum(1 for r in _TEST_RECORDS if r["outcome"] == "failed")
    error_count = sum(1 for r in _TEST_RECORDS if r["outcome"] in ("error", "timeout"))
    skipped_count = sum(1 for r in _TEST_RECORDS if r["outcome"] == "skipped")

    results_data = {
        "executed": True,
        "total": len(_TEST_RECORDS),
        "passed": passed_count,
        "failed": failed_count,
        "errors": error_count,
        "skipped": skipped_count,
        "items": _TEST_RECORDS,
        "collection_errors": _COLLECTION_ERRORS,
    }

    try:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results_data, f, indent=2)
    except Exception as exc:
        print(f"Error writing spectrail results.json: {exc}", file=sys.stderr)
