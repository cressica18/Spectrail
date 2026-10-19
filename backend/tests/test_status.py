"""
backend/tests/test_status.py
============================
Table-driven unit tests for deterministic status computation (Section 6 of plan).
Tests EVERY row of the condition-level truth table and requirement-level aggregation rules.
"""

from __future__ import annotations

import pytest
from backend.app.schemas import (
    Condition,
    ConditionStatus,
    ReasonCode,
    Requirement,
    RequirementStatus,
    TestOutcome,
    TestResultItem,
    TestResults,
    ValidatedLink,
)
from backend.app.status.engine import (
    compute_condition_status,
    compute_requirement_status,
)


@pytest.fixture
def base_condition() -> Condition:
    return Condition(id="REQ-001.C1", description="Valid order creation")


def test_status_passed(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_ok", relation="asserts")
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        passed=1,
        items=[TestResultItem(nodeid="test.py::test_ok", outcome=TestOutcome.PASSED)],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.PASSED
    assert verif.reason_code is None


def test_status_failed_at_assertion_line(base_condition: Condition) -> None:
    link = ValidatedLink(
        condition_id=base_condition.id,
        evidence_id="T:test.py::test_fail",
        relation="asserts",
        line_range=(20, 25),
    )
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        failed=1,
        items=[
            TestResultItem(
                nodeid="test.py::test_fail",
                outcome=TestOutcome.FAILED,
                is_assertion_failure=True,
                failing_line=22,
            )
        ],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.FAILED
    assert verif.reason_code is None


def test_status_conflict_both_pass_and_fail(base_condition: Condition) -> None:
    link1 = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_p", relation="asserts")
    link2 = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_f", relation="asserts", line_range=(10, 15))
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=2,
        passed=1,
        failed=1,
        items=[
            TestResultItem(nodeid="test.py::test_p", outcome=TestOutcome.PASSED),
            TestResultItem(nodeid="test.py::test_f", outcome=TestOutcome.FAILED, is_assertion_failure=True, failing_line=12),
        ],
    )

    verif = compute_condition_status(base_condition, [link1, link2], results)
    assert verif.status == ConditionStatus.CONFLICT
    assert verif.reason_code == ReasonCode.UNV_CONFLICTING_EVIDENCE


def test_status_unresolved_failure_at_other_assertion(base_condition: Condition) -> None:
    link = ValidatedLink(
        condition_id=base_condition.id,
        evidence_id="T:test.py::test_f",
        relation="asserts",
        line_range=(10, 15),
    )
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        failed=1,
        items=[
            TestResultItem(
                nodeid="test.py::test_f",
                outcome=TestOutcome.FAILED,
                is_assertion_failure=True,
                failing_line=45,  # Outside 10-15
            )
        ],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_FAILURE_AT_OTHER_ASSERTION


def test_status_unresolved_non_assertion_failure(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_err", relation="asserts")
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        failed=1,
        items=[
            TestResultItem(
                nodeid="test.py::test_err",
                outcome=TestOutcome.FAILED,
                exc_type="TypeError",
                is_assertion_failure=False,
            )
        ],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_NON_ASSERTION_FAILURE


def test_status_unresolved_skipped_test(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_sk", relation="asserts")
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        skipped=1,
        items=[TestResultItem(nodeid="test.py::test_sk", outcome=TestOutcome.SKIPPED)],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_TEST_SKIPPED


def test_status_unresolved_timeout(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_to", relation="asserts")
    results = TestResults(
        executed=True,
        exec_mode="docker",
        total=1,
        errors=1,
        items=[TestResultItem(nodeid="test.py::test_to", outcome=TestOutcome.TIMEOUT)],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_TEST_TIMEOUT


def test_status_unresolved_execution_disabled(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_ok", relation="asserts")
    results = TestResults(executed=False, exec_mode="disabled", raw_error="Disabled")

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_EXECUTION_DISABLED


def test_status_unresolved_collection_error(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_ok", relation="asserts")
    results = TestResults(
        executed=True,
        exec_mode="docker",
        collection_errors=["test_bad.py: SyntaxError"],
    )

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_EXECUTION_UNAVAILABLE


def test_status_unresolved_no_covering_test(base_condition: Condition) -> None:
    # Context link only, no 'asserts' link
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="S:app.py::foo", relation="context")
    results = TestResults(executed=True, exec_mode="docker")

    verif = compute_condition_status(base_condition, [link], results)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_NO_COVERING_TEST


def test_status_unresolved_ambiguous_condition(base_condition: Condition) -> None:
    link = ValidatedLink(condition_id=base_condition.id, evidence_id="T:test.py::test_ok", relation="asserts")
    results = TestResults(
        executed=True,
        exec_mode="docker",
        items=[TestResultItem(nodeid="test.py::test_ok", outcome=TestOutcome.PASSED)],
    )

    verif = compute_condition_status(base_condition, [link], results, is_ambiguous=True)
    assert verif.status == ConditionStatus.UNRESOLVED
    assert verif.reason_code == ReasonCode.UNV_NOT_TESTABLE


# ── Requirement-level tests ────────────────────────────────────────────────

def test_requirement_status_verified() -> None:
    req = Requirement(id="REQ-001", title="Order", text="Create order")
    c1 = compute_condition_status(
        Condition(id="REQ-001.C1", description="c1"),
        [ValidatedLink(condition_id="REQ-001.C1", evidence_id="T:t.py::t1", relation="asserts")],
        TestResults(executed=True, items=[TestResultItem(nodeid="t.py::t1", outcome=TestOutcome.PASSED)]),
    )
    c2 = compute_condition_status(
        Condition(id="REQ-001.C2", description="c2"),
        [ValidatedLink(condition_id="REQ-001.C2", evidence_id="T:t.py::t2", relation="asserts")],
        TestResults(executed=True, items=[TestResultItem(nodeid="t.py::t2", outcome=TestOutcome.PASSED)]),
    )

    req_verif = compute_requirement_status(req, [c1, c2])
    assert req_verif.status == RequirementStatus.VERIFIED
    assert req_verif.reason_code is None


def test_requirement_status_failed_if_any_condition_failed() -> None:
    req = Requirement(id="REQ-001", title="Order", text="Create order")
    c1 = compute_condition_status(
        Condition(id="REQ-001.C1", description="c1"),
        [ValidatedLink(condition_id="REQ-001.C1", evidence_id="T:t.py::t1", relation="asserts")],
        TestResults(executed=True, items=[TestResultItem(nodeid="t.py::t1", outcome=TestOutcome.PASSED)]),
    )
    c2 = compute_condition_status(
        Condition(id="REQ-001.C2", description="c2"),
        [ValidatedLink(condition_id="REQ-001.C2", evidence_id="T:t.py::t2", relation="asserts")],
        TestResults(
            executed=True,
            items=[TestResultItem(nodeid="t.py::t2", outcome=TestOutcome.FAILED, is_assertion_failure=True)],
        ),
    )

    req_verif = compute_requirement_status(req, [c1, c2])
    assert req_verif.status == RequirementStatus.FAILED


def test_requirement_status_partial_coverage() -> None:
    req = Requirement(id="REQ-001", title="Order", text="Create order")
    c1 = compute_condition_status(
        Condition(id="REQ-001.C1", description="c1"),
        [ValidatedLink(condition_id="REQ-001.C1", evidence_id="T:t.py::t1", relation="asserts")],
        TestResults(executed=True, items=[TestResultItem(nodeid="t.py::t1", outcome=TestOutcome.PASSED)]),
    )
    c2 = compute_condition_status(
        Condition(id="REQ-001.C2", description="c2"),
        [],  # no test link
        TestResults(executed=True),
    )

    req_verif = compute_requirement_status(req, [c1, c2])
    assert req_verif.status == RequirementStatus.UNVERIFIED
    assert req_verif.reason_code == ReasonCode.UNV_PARTIAL_COVERAGE


def test_requirement_status_ambiguity_blocked() -> None:
    req = Requirement(id="REQ-001", title="Perf", text="Fast", ambiguity_blocked=True)
    c1 = compute_condition_status(
        Condition(id="REQ-001.C1", description="c1"),
        [ValidatedLink(condition_id="REQ-001.C1", evidence_id="T:t.py::t1", relation="asserts")],
        TestResults(executed=True, items=[TestResultItem(nodeid="t.py::t1", outcome=TestOutcome.PASSED)]),
    )

    req_verif = compute_requirement_status(req, [c1])
    assert req_verif.status == RequirementStatus.UNVERIFIED
    assert req_verif.reason_code == ReasonCode.UNV_NOT_TESTABLE
