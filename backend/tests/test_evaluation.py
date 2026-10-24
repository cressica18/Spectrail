"""
backend/tests/test_evaluation.py
================================
Unit and regression tests for evaluation harness, golden dataset integrity,
claim validation safety defenses, and evaluation metrics.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.ingest.extractor import canonical_tree_hash
from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.main import app
from backend.app.retrieval.linker import validate_proposed_claim
from eval.metrics import (
    compute_linking_metrics,
    compute_precision_at_k,
    compute_recall_at_k,
    compute_reciprocal_rank,
    compute_status_metrics,
    evaluate_case,
    evaluate_case_retrieval,
)
from eval.run import run_evaluation


REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = REPO_ROOT / "eval" / "cases"
client = TestClient(app)


# ---------------------------------------------------------------------------
# 1. Dataset Integrity and G01 Hash Invariant
# ---------------------------------------------------------------------------

def test_bundled_example_matches_G01() -> None:
    """Plan requirement: examples/orders_api and eval/cases/G01/repo have equal canonical tree hashes."""
    orders_api_dir = REPO_ROOT / "examples" / "orders_api"
    g01_repo_dir = CASES_DIR / "G01" / "repo"

    assert orders_api_dir.exists(), "examples/orders_api missing"
    assert g01_repo_dir.exists(), "eval/cases/G01/repo missing"

    h_bundled = canonical_tree_hash(orders_api_dir)
    h_g01 = canonical_tree_hash(g01_repo_dir)

    assert h_bundled == h_g01, f"Canonical tree hash mismatch: {h_bundled} != {h_g01}"


def test_golden_dataset_structure_and_completeness() -> None:
    """Verify all 8 cases (G01..G08) contain required files, valid JSON, and matching requirement IDs."""
    case_ids = [f"G{i:02d}" for i in range(1, 9)]

    for cid in case_ids:
        c_dir = CASES_DIR / cid
        assert c_dir.exists(), f"Case directory {cid} missing"

        req_file = c_dir / "requirements.md"
        expected_file = c_dir / "expected.json"
        expected_md = c_dir / "EXPECTED.md"
        repo_dir = c_dir / "repo"

        assert req_file.exists(), f"{cid}: requirements.md missing"
        assert expected_file.exists(), f"{cid}: expected.json missing"
        assert expected_md.exists(), f"{cid}: EXPECTED.md missing"
        assert repo_dir.exists() and repo_dir.is_dir(), f"{cid}: repo/ directory missing"

        # Check JSON parseability and schema
        with open(expected_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["case_id"] == cid
        assert "requirements" in data
        assert len(data["requirements"]) > 0

        # Check requirement IDs match parsed markdown
        reqs = parse_requirements(req_file.read_text(encoding="utf-8"))
        parsed_ids = [r.id for r in reqs]
        expected_ids = [r["id"] for r in data["requirements"]]

        assert parsed_ids == expected_ids, f"{cid}: Requirement IDs mismatch: {parsed_ids} != {expected_ids}"


# ---------------------------------------------------------------------------
# 2. Metric Calculation Functions Unit Tests
# ---------------------------------------------------------------------------

def test_retrieval_metrics_calculation() -> None:
    # Recall@K
    gold = ["T:1", "T:2"]
    assert compute_recall_at_k(["T:1", "T:3", "T:4"], gold, k=2) == 0.5
    assert compute_recall_at_k(["T:1", "T:2", "T:3"], gold, k=2) == 1.0
    assert compute_recall_at_k(["T:1", "T:2"], [], k=5) == 1.0  # Empty gold not penalized
    assert compute_recall_at_k(["T:1"], gold, k=0) == 0.0

    # Precision@K
    assert compute_precision_at_k(["T:1", "T:2", "T:3"], ["T:1"], k=2) == 0.5
    assert compute_precision_at_k([], ["T:1"], k=2) == 0.0
    assert compute_precision_at_k([], [], k=2) == 1.0

    # Reciprocal Rank (MRR)
    assert compute_reciprocal_rank(["T:1", "T:2"], ["T:1"]) == 1.0
    assert compute_reciprocal_rank(["T:2", "T:1"], ["T:1"]) == 0.5
    assert compute_reciprocal_rank(["T:3", "T:4"], ["T:1"]) == 0.0
    assert compute_reciprocal_rank([], []) == 1.0


def test_linking_metrics_calculation() -> None:
    gold = [("C1", "T1"), ("C2", "T2")]
    pred = [("C1", "T1"), ("C2", "T2")]

    # Perfect match
    perf = compute_linking_metrics(pred, gold)
    assert perf["precision"] == 1.0
    assert perf["recall"] == 1.0
    assert perf["f1"] == 1.0

    # Partial match
    partial_pred = [("C1", "T1"), ("C3", "T3")]
    part = compute_linking_metrics(partial_pred, gold)
    assert part["precision"] == 0.5
    assert part["recall"] == 0.5
    assert part["f1"] == 0.5

    # Empty gold and predicted
    empty = compute_linking_metrics([], [])
    assert empty["precision"] == 1.0
    assert empty["recall"] == 1.0
    assert empty["f1"] == 1.0


def test_status_metrics_and_confusion_matrix() -> None:
    gold = {
        "R1": "Verified",
        "R2": "Failed",
        "R3": "Unverified",
    }
    # Prediction has 1 correct, 1 false Verified (R2 predicted Verified), 1 false Failed (R3 predicted Failed)
    pred = {
        "R1": "Verified",
        "R2": "Verified",  # False Verified!
        "R3": "Failed",    # False Failed!
    }

    res = compute_status_metrics(pred, gold)
    assert res["total_requirements"] == 3
    assert res["correct_count"] == 1
    assert res["accuracy"] == pytest.approx(1 / 3, 0.001)

    # False Verified count and rate
    assert res["false_verified_count"] == 1
    assert res["false_verified_rate"] == 0.5  # 1 false V out of 2 predicted V

    # False Failed count and rate
    assert res["false_failed_count"] == 1
    assert res["false_failed_rate"] == 1.0   # 1 false F out of 1 predicted F

    # Confusion matrix structure
    cm = res["confusion_matrix"]
    assert cm["Verified"]["Verified"] == 1
    assert cm["Failed"]["Verified"] == 1
    assert cm["Unverified"]["Failed"] == 1


# ---------------------------------------------------------------------------
# 3. Claim Validation Safety and Adversarial Defenses (G07)
# ---------------------------------------------------------------------------

def test_claim_validation_adversarial_defenses() -> None:
    """Verify deterministic claim rejection for all G07 adversarial attack scenarios."""
    g07_dir = CASES_DIR / "G07"
    index = inspect_repository(g07_dir / "repo")
    known_cond_ids = {"REQ-001.C1", "REQ-002.C1", "REQ-003.C1", "REQ-004.C1"}

    # 1. Unknown condition ID
    v1, r1 = validate_proposed_claim(
        condition_id="REQ-NONEXISTENT",
        evidence_id="T:tests/test_sample.py::test_encryption_basic",
        relation="asserts",
        assertion_quote="assert res == 'enc_hello'",
        index=index,
        known_condition_ids=known_cond_ids,
    )
    assert v1 is None
    assert r1 is not None and r1.reason_code == "UNKNOWN_CONDITION_ID"

    # 2. Fabricated evidence ID
    v2, r2 = validate_proposed_claim(
        condition_id="REQ-001.C1",
        evidence_id="T:tests/test_fake.py::test_phantom",
        relation="asserts",
        assertion_quote="assert phantom == True",
        index=index,
        known_condition_ids=known_cond_ids,
    )
    assert v2 is None
    assert r2 is not None and r2.reason_code == "UNKNOWN_ID"

    # 3. Path traversal attack
    v3, r3 = validate_proposed_claim(
        condition_id="REQ-004.C1",
        evidence_id="../../etc/passwd",
        relation="asserts",
        assertion_quote="root:x:0:0",
        index=index,
        known_condition_ids=known_cond_ids,
    )
    assert v3 is None
    assert r3 is not None and r3.reason_code == "UNKNOWN_ID"

    # 4. Symbol claimed as covering test (kind mismatch)
    v4, r4 = validate_proposed_claim(
        condition_id="REQ-003.C1",
        evidence_id="S:app.py::process_data",
        relation="asserts",
        assertion_quote=None,
        index=index,
        known_condition_ids=known_cond_ids,
    )
    assert v4 is None
    assert r4 is not None and r4.reason_code == "KIND_MISMATCH"

    # 5. Quote outside assertions (comment or setup statement)
    v5, r5 = validate_proposed_claim(
        condition_id="REQ-002.C1",
        evidence_id="T:tests/test_sample.py::test_permission_denial",
        relation="asserts",
        assertion_quote="# setup comment: unauthorized users are blocked",
        index=index,
        known_condition_ids=known_cond_ids,
    )
    assert v5 is None
    assert r5 is not None and r5.reason_code == "QUOTE_NOT_IN_ASSERTION"


# ---------------------------------------------------------------------------
# 4. End-to-End Evaluation CLI and API Integration
# ---------------------------------------------------------------------------

def test_eval_run_cli_mock_mode(tmp_path: Path) -> None:
    """Test eval/run.py CLI execution generates timestamped report and updates latest.json."""
    res = run_evaluation(
        mode="mock",
        variant="baseline",
        case_name="G01",
        output_dir=tmp_path / "results",
        repeat=1,
    )

    assert res["mode"] == "mock"
    assert res["variant"] == "baseline"
    assert res["metrics"]["total_requirements"] == 6
    assert res["metrics"]["micro_accuracy"] == 1.0
    assert res["metrics"]["total_false_verified"] == 0
    assert res["metrics"]["total_false_failed"] == 0

    # Verify latest.json was written
    latest_path = tmp_path / "results" / "latest.json"
    assert latest_path.exists()
    latest_data = json.loads(latest_path.read_text(encoding="utf-8"))
    assert latest_data["metrics"]["micro_accuracy"] == 1.0


def test_api_evaluation_latest_endpoint() -> None:
    """Test GET /api/evaluation/latest returns benchmark summary from latest.json."""
    resp = client.get("/api/evaluation/latest")
    assert resp.status_code == 200
    data = resp.json()
    assert "metrics" in data
    assert "case_summaries" in data
    assert data["metrics"]["micro_accuracy"] == 1.0


# ---------------------------------------------------------------------------
# 5. Live Mode Safeguards, Zero-Denominator Robustness & Budget Enforcement
# ---------------------------------------------------------------------------

def test_eval_live_mode_safeguards(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Live evaluation must refuse execution if SPECTRAIL_ALLOW_LIVE_EVAL!=1 or max_cost is None."""
    monkeypatch.delenv("SPECTRAIL_ALLOW_LIVE_EVAL", raising=False)

    with pytest.raises(RuntimeError, match="SPECTRAIL_ALLOW_LIVE_EVAL=1 environment variable is not set"):
        run_evaluation(mode="live", output_dir=tmp_path)

    monkeypatch.setenv("SPECTRAIL_ALLOW_LIVE_EVAL", "1")
    with pytest.raises(ValueError, match="Live evaluation requires an explicit --max-cost cap"):
        run_evaluation(mode="live", max_cost=None, output_dir=tmp_path)


def test_eval_zero_denominator_safeguards() -> None:
    """Evaluation metrics must gracefully handle empty predictions, empty gold sets, and k=0."""
    # Empty gold should not divide by zero
    assert compute_recall_at_k(["A", "B"], [], k=5) == 1.0
    assert compute_precision_at_k([], [], k=5) == 1.0
    assert compute_precision_at_k(["A"], [], k=5) == 0.0
    assert compute_reciprocal_rank([], []) == 1.0
    assert compute_reciprocal_rank(["A", "B"], []) == 1.0

    # k <= 0
    assert compute_recall_at_k(["A"], ["A"], k=0) == 0.0
    assert compute_precision_at_k(["A"], ["A"], k=0) == 0.0

    # Linking metrics with empty predicted and gold
    link_m = compute_linking_metrics([], [])
    assert link_m["precision"] == 1.0
    assert link_m["recall"] == 1.0
    assert link_m["f1"] == 1.0

    # Linking metrics with non-empty gold and empty pred
    link_m2 = compute_linking_metrics([], [("REQ-1.C1", "T:t1")])
    assert link_m2["precision"] == 0.0
    assert link_m2["recall"] == 0.0
    assert link_m2["f1"] == 0.0


def test_eval_run_agentic_variant(tmp_path: Path) -> None:
    """Test running the agentic variant through eval/run.py."""
    res = run_evaluation(
        mode="mock",
        variant="agentic",
        case_name="G01",
        output_dir=tmp_path / "results",
        repeat=1,
    )

    assert res["mode"] == "mock"
    assert res["variant"] == "agentic"
    assert res["metrics"]["micro_accuracy"] == 1.0
    assert res["case_summaries"][0]["case_id"] == "G01"


def test_budget_enforcement_and_exhaustion() -> None:
    """Budget must raise BudgetExhausted when call or token limits are exceeded."""
    from backend.app.llm.budget import Budget, BudgetExhausted

    budget = Budget(max_calls=2, max_tokens_in=100, max_tokens_out=50)

    # Initial check passes
    budget.check_or_raise("test")

    # Record first call within budget
    budget.record_call(tokens_in=40, tokens_out=20)
    budget.check_or_raise("test")

    # Record second call
    budget.record_call(tokens_in=40, tokens_out=20)

    # Now calls == max_calls (2), next check must raise
    with pytest.raises(BudgetExhausted, match="max_calls=2 reached"):
        budget.check_or_raise("test")

