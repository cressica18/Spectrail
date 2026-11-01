"""
backend/app/status/engine.py
============================
Deterministic status computation engine.
Status is computed purely by backend code from validated evidence links and actual
test execution outcomes. The LLM never selects or overrides the final status.
"""

from __future__ import annotations

from backend.app.schemas import (
    Condition,
    ConditionStatus,
    ConditionVerification,
    ReasonCode,
    Requirement,
    RequirementStatus,
    RequirementVerification,
    TestOutcome,
    TestResults,
    ValidatedLink,
)


def compute_condition_status(
    condition: Condition,
    links: list[ValidatedLink],
    test_results: TestResults | None,
    is_ambiguous: bool = False,
) -> ConditionVerification:
    """Compute the deterministic verification status of a single acceptance condition.

    Pure function implementing the Section 6 truth table:
    - PASSED: linked test passed
    - FAILED: linked test failed at the linked assertion's line range
    - CONFLICT: both passing and failing-at-assertion links exist
    - UNRESOLVED: missing, ambiguous, non-assertion failure, timeout, or wrong assertion
    """
    cond_id = condition.id

    # 1. Non-testable / Ambiguous
    if is_ambiguous:
        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.UNRESOLVED,
            reason_code=ReasonCode.UNV_NOT_TESTABLE,
            evidence_ids=[l.evidence_id for l in links],
            explanation="Condition is flagged as subjective, non-measurable, or non-verifiable.",
        )

    # 2. No validated covering tests
    test_links = [l for l in links if l.relation == "asserts"]
    if not test_links:
        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.UNRESOLVED,
            reason_code=ReasonCode.UNV_NO_COVERING_TEST,
            evidence_ids=[l.evidence_id for l in links],
            explanation="No covering test with a validated assertion was linked to this condition.",
        )

    # 3. Test execution unavailable or disabled
    if test_results is None or not test_results.executed:
        reason = ReasonCode.UNV_EXECUTION_DISABLED
        if test_results and "refused" in (test_results.raw_error or "").lower():
            reason = ReasonCode.UNV_EXECUTION_DISABLED
        elif test_results and test_results.exec_mode == "disabled":
            reason = ReasonCode.UNV_EXECUTION_DISABLED
        else:
            reason = ReasonCode.UNV_EXECUTION_UNAVAILABLE

        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.UNRESOLVED,
            reason_code=reason,
            evidence_ids=[l.evidence_id for l in test_links],
            explanation=test_results.raw_error if test_results and test_results.raw_error else "Test execution was not performed or sandbox was unavailable.",
        )

    # Check for global collection errors when no tests were collected
    if not test_results.items and test_results.collection_errors:
        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.UNRESOLVED,
            reason_code=ReasonCode.UNV_EXECUTION_UNAVAILABLE,
            evidence_ids=[l.evidence_id for l in test_links],
            explanation=f"Collection errors occurred: {'; '.join(test_results.collection_errors[:2])}",
        )

    # 4. Evaluate each linked test outcome
    has_passed = False
    has_failed_at_assertion = False
    unresolved_reasons: list[tuple[ReasonCode, str]] = []

    # Map test nodeid to result item
    result_map = {r.nodeid: r for r in test_results.items}

    # Also build a fallback map by function qualname (e.g. 'test_ship_unpaid_order_fails')
    func_name_map = {}
    for r in test_results.items:
        func_name = r.nodeid.split("::")[-1]
        func_name_map[func_name] = r

    for link in test_links:
        # Resolve test result by full nodeid or qualname
        # link.evidence_id is like 'T:tests/test_orders.py::test_create_order_success'
        ev_key = link.evidence_id.removeprefix("T:")
        r = result_map.get(ev_key)
        if not r:
            # Handle qualname format difference (Class.method vs Class::method)
            parts = ev_key.split("::", 1)
            if len(parts) == 2:
                r = result_map.get(f"{parts[0]}::{parts[1].replace('.', '::')}")
        if not r:
            short_name = ev_key.split("::")[-1].split(".")[-1]
            r = func_name_map.get(short_name)

        if not r:
            unresolved_reasons.append((
                ReasonCode.UNV_EXECUTION_UNAVAILABLE,
                f"Test '{link.evidence_id}' was not found in sandbox test execution results.",
            ))
            continue

        if r.outcome == TestOutcome.PASSED:
            has_passed = True
        elif r.outcome == TestOutcome.FAILED:
            # Check if this failure is an assertion failure AT the linked assertion's line range
            if r.is_assertion_failure:
                # Check that failure occurred in the test file itself, not an external fixture/helper
                test_file = ev_key.split("::")[0].replace("\\", "/")
                failing_f = (r.failing_file or "").replace("\\", "/")
                if failing_f and not (failing_f.endswith(test_file) or test_file.endswith(failing_f)):
                    unresolved_reasons.append((
                        ReasonCode.UNV_FAILURE_AT_OTHER_ASSERTION,
                        f"Test '{r.nodeid}' failed at assertion in external file '{r.failing_file}', outside linked test file '{test_file}'.",
                    ))
                elif link.line_range and r.failing_line is not None:
                    start_l, end_l = link.line_range
                    if start_l <= r.failing_line <= end_l:
                        has_failed_at_assertion = True
                    else:
                        unresolved_reasons.append((
                            ReasonCode.UNV_FAILURE_AT_OTHER_ASSERTION,
                            f"Test '{r.nodeid}' failed at assertion on line {r.failing_line}, which is outside linked assertion range [{start_l}, {end_l}].",
                        ))
                else:
                    has_failed_at_assertion = True
            else:
                unresolved_reasons.append((
                    ReasonCode.UNV_NON_ASSERTION_FAILURE,
                    f"Test '{r.nodeid}' failed with non-assertion exception ({r.exc_type or 'Error'}): {r.message_tail or ''}",
                ))
        elif r.outcome == TestOutcome.SKIPPED:
            unresolved_reasons.append((
                ReasonCode.UNV_TEST_SKIPPED,
                f"Test '{r.nodeid}' was skipped.",
            ))
        elif r.outcome == TestOutcome.TIMEOUT:
            unresolved_reasons.append((
                ReasonCode.UNV_TEST_TIMEOUT,
                f"Test '{r.nodeid}' timed out.",
            ))
        elif r.outcome == TestOutcome.ERROR:
            unresolved_reasons.append((
                ReasonCode.UNV_TEST_ERROR,
                f"Test '{r.nodeid}' encountered an execution error.",
            ))

    # 5. Determine final condition status
    ev_ids = [l.evidence_id for l in test_links]

    if has_passed and has_failed_at_assertion:
        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.CONFLICT,
            reason_code=ReasonCode.UNV_CONFLICTING_EVIDENCE,
            evidence_ids=ev_ids,
            explanation="Conflicting evidence: both a passing test and an assertion failure were observed for this condition.",
        )

    if has_failed_at_assertion:
        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.FAILED,
            reason_code=None,
            evidence_ids=ev_ids,
            explanation="Validated failing assertion confirmed at linked test location.",
        )

    if has_passed and not unresolved_reasons:
        return ConditionVerification(
            condition_id=cond_id,
            status=ConditionStatus.PASSED,
            reason_code=None,
            evidence_ids=ev_ids,
            explanation="All linked covering tests passed in sandbox execution.",
        )

    # If unresolved
    pri_reason, pri_msg = unresolved_reasons[0] if unresolved_reasons else (
        ReasonCode.UNV_NO_COVERING_TEST,
        "Evidence is incomplete or ambiguous.",
    )

    return ConditionVerification(
        condition_id=cond_id,
        status=ConditionStatus.UNRESOLVED,
        reason_code=pri_reason,
        evidence_ids=ev_ids,
        explanation=pri_msg,
    )


def compute_requirement_status(
    requirement: Requirement,
    condition_results: list[ConditionVerification],
) -> RequirementVerification:
    """Compute overall requirement status from its condition verifications.

    Rules:
    - Failed: at least one condition is FAILED.
    - Verified: ALL conditions are PASSED and requirement is not ambiguity-blocked.
    - Unverified: otherwise, with the most specific reason code.
    """
    req_id = requirement.id
    title = requirement.title

    if not condition_results:
        return RequirementVerification(
            req_id=req_id,
            title=title,
            status=RequirementStatus.UNVERIFIED,
            conditions=[],
            reason_code=ReasonCode.UNV_NO_COVERING_TEST,
            explanation="No acceptance conditions were defined or evaluated.",
        )

    has_failed = any(c.status == ConditionStatus.FAILED for c in condition_results)
    has_conflict = any(c.status == ConditionStatus.CONFLICT for c in condition_results)
    all_passed = all(c.status == ConditionStatus.PASSED for c in condition_results)
    some_passed = any(c.status == ConditionStatus.PASSED for c in condition_results)

    # 1. Failed
    if has_failed:
        failing_conds = [c.condition_id for c in condition_results if c.status == ConditionStatus.FAILED]
        return RequirementVerification(
            req_id=req_id,
            title=title,
            status=RequirementStatus.FAILED,
            conditions=condition_results,
            reason_code=None,
            explanation=f"One or more conditions failed assertion checks: {', '.join(failing_conds)}.",
        )

    # 2. Verified
    if all_passed and not requirement.ambiguity_blocked:
        return RequirementVerification(
            req_id=req_id,
            title=title,
            status=RequirementStatus.VERIFIED,
            conditions=condition_results,
            reason_code=None,
            explanation="All acceptance conditions have verified passing test evidence.",
        )

    # 3. Unverified
    reason_code = ReasonCode.UNV_NO_COVERING_TEST
    explanation = "Requirement could not be verified."

    if requirement.ambiguity_blocked:
        reason_code = ReasonCode.UNV_NOT_TESTABLE
        explanation = requirement.ambiguity_note or "Requirement contains non-verifiable or ambiguous criteria."
    elif has_conflict:
        reason_code = ReasonCode.UNV_CONFLICTING_EVIDENCE
        explanation = "Conflicting test evidence was detected across acceptance conditions."
    elif some_passed:
        reason_code = ReasonCode.UNV_PARTIAL_COVERAGE
        explanation = "Partial coverage: some conditions passed, but others remain unverified."
    else:
        # Pick the most common or first non-null reason code from conditions
        first_reason = next((c.reason_code for c in condition_results if c.reason_code), None)
        if first_reason:
            reason_code = first_reason
            explanation = next((c.explanation for c in condition_results if c.explanation), explanation)

    return RequirementVerification(
        req_id=req_id,
        title=title,
        status=RequirementStatus.UNVERIFIED,
        conditions=condition_results,
        reason_code=reason_code,
        explanation=explanation,
    )
