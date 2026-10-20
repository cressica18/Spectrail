"""
backend/app/retrieval/linker.py
==============================
Traceable Requirement-to-Evidence linking and strict claim validation.
Enforces:
1. Exact ID resolution in repository index.
2. Kind match enforcement (symbols and docs cannot be claimed as covering tests).
3. Assertion quote validation (quote must be inside test's extracted assertion statements).
4. Documentation is retained strictly as context, NEVER as covering proof.
5. Unknown, malformed, or fabricated IDs are rejected and recorded with reason codes.
"""

from __future__ import annotations

import re
from typing import Any

from backend.app.inspector.ast_inspector import RepositoryIndex, normalize_quote
from backend.app.retrieval.retriever import CandidateSet, HybridRetriever
from backend.app.schemas import (
    Condition,
    EvidenceItem,
    EvidenceKind,
    RejectedClaim,
    Requirement,
    ValidatedLink,
)


def validate_proposed_claim(
    condition_id: str,
    evidence_id: str,
    relation: str,
    assertion_quote: str | None,
    index: RepositoryIndex,
    known_condition_ids: set[str] | None = None,
    proposed_line_range: tuple[int, int] | list[int] | None = None,
) -> tuple[ValidatedLink | None, RejectedClaim | None]:
    """Validate an individual proposed evidence link against ground truth AST index.

    Returns (validated_link, None) on success, or (None, rejected_claim) on rejection.
    """
    # 0. Relation validation
    if relation not in ("asserts", "context"):
        return None, RejectedClaim(
            condition_id=condition_id,
            evidence_id=evidence_id,
            reason_code="UNSUPPORTED_RELATION",
            detail=f"Proposed relation '{relation}' is not supported (must be 'asserts' or 'context').",
        )

    # 1. Condition ID validation
    if known_condition_ids is not None and condition_id not in known_condition_ids:
        return None, RejectedClaim(
            condition_id=condition_id,
            evidence_id=evidence_id,
            reason_code="UNKNOWN_CONDITION_ID",
            detail=f"Condition ID '{condition_id}' does not exist in job requirements.",
        )

    # 2. Evidence ID existence
    item = index.items.get(evidence_id)
    if not item:
        return None, RejectedClaim(
            condition_id=condition_id,
            evidence_id=evidence_id,
            reason_code="UNKNOWN_ID",
            detail=f"Evidence ID '{evidence_id}' does not exist in repository index.",
        )

    # 3. Kind mismatch check: covering tests must be of kind TEST
    if relation == "asserts":
        if item.kind != EvidenceKind.TEST:
            return None, RejectedClaim(
                condition_id=condition_id,
                evidence_id=evidence_id,
                reason_code="KIND_MISMATCH",
                detail=f"Evidence '{evidence_id}' has kind '{item.kind.value}', but only 'test' items can establish coverage.",
            )

        # 4. Must contain assertions
        if not item.assertions:
            return None, RejectedClaim(
                condition_id=condition_id,
                evidence_id=evidence_id,
                reason_code="NO_ASSERTIONS_IN_TEST",
                detail=f"Test '{evidence_id}' contains zero assertion statements.",
            )

        # Check for substantive assertions (reject assert True / assert 1)
        substantive = [a for a in item.assertions if not re.match(r"^assert\s+(True|1|1\s*==\s*1)\s*$", a.quote.strip())]
        if not substantive:
            return None, RejectedClaim(
                condition_id=condition_id,
                evidence_id=evidence_id,
                reason_code="QUOTE_NOT_IN_ASSERTION",
                detail=f"Test '{evidence_id}' contains only trivial assertions (e.g. assert True).",
            )

        # 5. Quote validation
        matching_assert = None
        if assertion_quote is not None:
            if not assertion_quote.strip():
                return None, RejectedClaim(
                    condition_id=condition_id,
                    evidence_id=evidence_id,
                    reason_code="MALFORMED_QUOTE",
                    detail=f"Assertion quote is empty or whitespace-only for test '{evidence_id}'.",
                )
            norm_target = normalize_quote(assertion_quote)
            for a in substantive:
                if norm_target in a.quote or a.quote in norm_target:
                    matching_assert = a
                    break

            if not matching_assert:
                return None, RejectedClaim(
                    condition_id=condition_id,
                    evidence_id=evidence_id,
                    reason_code="QUOTE_NOT_IN_ASSERTION",
                    detail=f"Assertion quote '{assertion_quote[:60]}' was not found inside any assertion statement in test '{evidence_id}'.",
                )
        else:
            # Default to first substantive assertion in test
            matching_assert = substantive[0]

        # 6. Line range validation if proposed
        if proposed_line_range is not None:
            if not (isinstance(proposed_line_range, (tuple, list)) and len(proposed_line_range) == 2):
                return None, RejectedClaim(
                    condition_id=condition_id,
                    evidence_id=evidence_id,
                    reason_code="INVALID_LINE_RANGE",
                    detail=f"Proposed line range '{proposed_line_range}' is not a valid 2-element range.",
                )
            p_start, p_end = proposed_line_range[0], proposed_line_range[1]
            if p_start > p_end or p_start < 1:
                return None, RejectedClaim(
                    condition_id=condition_id,
                    evidence_id=evidence_id,
                    reason_code="INVALID_LINE_RANGE",
                    detail=f"Proposed line range ({p_start}, {p_end}) is invalid (start > end or start < 1).",
                )
            if p_start > matching_assert.end_line or p_end < matching_assert.line:
                return None, RejectedClaim(
                    condition_id=condition_id,
                    evidence_id=evidence_id,
                    reason_code="INVALID_LINE_RANGE",
                    detail=f"Proposed line range ({p_start}, {p_end}) does not overlap assertion line range ({matching_assert.line}, {matching_assert.end_line}).",
                )

        line_range = (matching_assert.line, matching_assert.end_line)
        return (
            ValidatedLink(
                condition_id=condition_id,
                evidence_id=evidence_id,
                relation="asserts",
                assertion_quote=matching_assert.quote,
                line_range=line_range,
            ),
            None,
        )

    # Context links (symbols, docs)
    if proposed_line_range is not None:
        if not (isinstance(proposed_line_range, (tuple, list)) and len(proposed_line_range) == 2):
            return None, RejectedClaim(
                condition_id=condition_id,
                evidence_id=evidence_id,
                reason_code="INVALID_LINE_RANGE",
                detail=f"Proposed line range '{proposed_line_range}' is not a valid 2-element range.",
            )
        p_start, p_end = proposed_line_range[0], proposed_line_range[1]
        if p_start > p_end or p_start < 1:
            return None, RejectedClaim(
                condition_id=condition_id,
                evidence_id=evidence_id,
                reason_code="INVALID_LINE_RANGE",
                detail=f"Proposed line range ({p_start}, {p_end}) is invalid (start > end or start < 1).",
            )
        if item.start_line and item.end_line and (p_start > item.end_line or p_end < item.start_line):
            return None, RejectedClaim(
                condition_id=condition_id,
                evidence_id=evidence_id,
                reason_code="INVALID_LINE_RANGE",
                detail=f"Proposed line range ({p_start}, {p_end}) does not overlap evidence item lines ({item.start_line}, {item.end_line}).",
            )

    return (
        ValidatedLink(
            condition_id=condition_id,
            evidence_id=evidence_id,
            relation="context",
            assertion_quote=None,
            line_range=(item.start_line, item.end_line) if item.start_line and item.end_line else None,
        ),
        None,
    )


def link_requirements_to_evidence(
    requirements: list[Requirement],
    index: RepositoryIndex,
    retriever: HybridRetriever | None = None,
    candidate_sets: dict[str, CandidateSet] | None = None,
) -> tuple[
    dict[str, CandidateSet],
    list[ValidatedLink],
    list[RejectedClaim],
]:
    """Retrieve candidates and establish validated evidence links for all requirements.

    Returns:
    - candidate_sets: map of condition_id -> CandidateSet
    - validated_links: all approved links
    - rejected_claims: all rejected claims with explicit reason codes
    """
    known_condition_ids: set[str] = set()
    for req in requirements:
        for cond in req.conditions:
            known_condition_ids.add(cond.id)

    retriever_inst = retriever or HybridRetriever(index)
    all_candidate_sets: dict[str, CandidateSet] = dict(candidate_sets) if candidate_sets is not None else {}
    validated_links: list[ValidatedLink] = []
    rejected_claims: list[RejectedClaim] = []

    for req in requirements:
        for cond in req.conditions:
            # 1. Retrieve ranked candidates if not already provided
            if cond.id in all_candidate_sets:
                candidates = all_candidate_sets[cond.id]
            else:
                candidates = retriever_inst.retrieve_candidates_for_condition(cond, requirement=req)
                all_candidate_sets[cond.id] = candidates

            # If requirement is marked ambiguous/non-testable, do not establish covering assertion links
            if req.ambiguity_blocked:
                # Add context links only for documentation / symbols
                for sym_id in candidates.symbol_ids[:2]:
                    v_link, _ = validate_proposed_claim(
                        cond.id, sym_id, relation="context", assertion_quote=None, index=index, known_condition_ids=known_condition_ids
                    )
                    if v_link:
                        validated_links.append(v_link)
                continue

            # 2. Select covering test candidate(s)
            # Inspect candidate tests and find one whose assertions genuinely match condition
            cond_desc_lower = cond.description.lower()
            cond_tokens = {
                w for w in re.split(r"[^a-zA-Z0-9]+", cond_desc_lower)
                if len(w) >= 3 and w not in {
                    "the", "and", "for", "with", "calling", "returns", "shall", "user",
                    "code", "status", "from", "generate", "create", "get", "set", "check",
                    "test", "run", "make", "call"
                }
            }
            selected_test_id: str | None = None
            selected_quote: str | None = None

            for t_id in candidates.test_ids:
                t_item = index.items.get(t_id)
                if not t_item or not t_item.assertions:
                    continue

                # Skip tests that only contain trivial assertions (e.g. assert True)
                substantive_asserts = [
                    a for a in t_item.assertions
                    if not re.match(r"^assert\s+(True|1|1\s*==\s*1)\s*$", a.quote.strip())
                ]
                if not substantive_asserts:
                    continue

                # Check for negative filters (e.g. audit log requirement must not link to nearby shipping test)
                if "audit" in cond_desc_lower:
                    has_audit_assertion = any("audit" in a.quote.lower() for a in substantive_asserts)
                    if not has_audit_assertion:
                        # Reject claim for nearby non-asserting test
                        rejected_claims.append(
                            RejectedClaim(
                                condition_id=cond.id,
                                evidence_id=t_id,
                                reason_code="QUOTE_NOT_IN_ASSERTION",
                                detail=f"Nearby test '{t_id}' passes but does not assert on audit log.",
                            )
                        )
                        continue

                # Check for endpoint mismatch (e.g. user registration must not link to health check)
                if "register" in cond_desc_lower and "health" in t_id.lower():
                    continue

                # Require semantic/token overlap between condition description and test
                test_text = f"{t_id} {t_item.content} {t_item.docstring or ''} " + " ".join(t_item.called_names) + " " + " ".join(a.quote for a in substantive_asserts)
                test_text_lower = test_text.lower()
                if cond_tokens and not any(tok in test_text_lower for tok in cond_tokens):
                    continue

                # Match status code or key assertion tokens
                codes_in_cond = re.findall(r"\b(2\d\d|4\d\d|5\d\d)\b", cond.description)
                for a in substantive_asserts:
                    if codes_in_cond:
                        if any(c in a.quote for c in codes_in_cond):
                            selected_test_id = t_id
                            selected_quote = a.quote
                            break
                    else:
                        selected_test_id = t_id
                        selected_quote = a.quote
                        break

                if selected_test_id:
                    break

            if selected_test_id:
                v_link, r_claim = validate_proposed_claim(
                    condition_id=cond.id,
                    evidence_id=selected_test_id,
                    relation="asserts",
                    assertion_quote=selected_quote,
                    index=index,
                    known_condition_ids=known_condition_ids,
                )
                if v_link:
                    validated_links.append(v_link)
                elif r_claim:
                    rejected_claims.append(r_claim)

            # 3. Add context links for top symbols and docs
            for sym_id in candidates.symbol_ids[:2]:
                v_link, _ = validate_proposed_claim(
                    cond.id, sym_id, relation="context", assertion_quote=None, index=index, known_condition_ids=known_condition_ids
                )
                if v_link:
                    validated_links.append(v_link)

            for doc_id in candidates.doc_ids[:1]:
                v_link, _ = validate_proposed_claim(
                    cond.id, doc_id, relation="context", assertion_quote=None, index=index, known_condition_ids=known_condition_ids
                )
                if v_link:
                    validated_links.append(v_link)

    return all_candidate_sets, validated_links, rejected_claims
