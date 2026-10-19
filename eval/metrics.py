"""
eval/metrics.py
===============
Deterministic retrieval evaluation harness and metrics calculation.
Computes Recall@K, Precision@K, and Mean Reciprocal Rank (MRR) against
golden dataset labels without any LLM dependencies.

Usage:
    python -m eval.metrics --retrieval --case G01
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.retrieval.retriever import HybridRetriever


def compute_recall_at_k(retrieved: list[str], gold: list[str], k: int) -> float:
    """Compute Recall@K = |Retrieved[:k] ∩ Gold| / |Gold|."""
    if not gold:
        return 1.0  # Empty gold means no relevant items exist; not penalized
    top_k = set(retrieved[:k])
    gold_set = set(gold)
    return len(top_k.intersection(gold_set)) / len(gold_set)


def compute_precision_at_k(retrieved: list[str], gold: list[str], k: int) -> float:
    """Compute Precision@K = |Retrieved[:k] ∩ Gold| / K."""
    if k <= 0:
        return 0.0
    if not gold:
        return 1.0 if not retrieved[:k] else 0.0
    top_k = set(retrieved[:k])
    gold_set = set(gold)
    return len(top_k.intersection(gold_set)) / k


def compute_reciprocal_rank(retrieved: list[str], gold: list[str]) -> float:
    """Compute Reciprocal Rank = 1 / rank of first relevant item, or 0.0."""
    if not gold:
        return 1.0
    gold_set = set(gold)
    for rank_0, item_id in enumerate(retrieved):
        if item_id in gold_set:
            return 1.0 / (rank_0 + 1)
    return 0.0


def evaluate_case_retrieval(case_dir: Path) -> dict[str, Any]:
    """Evaluate retrieval on a golden case directory containing repo/ and expected.json."""
    expected_file = case_dir / "expected.json"
    repo_dir = case_dir / "repo"
    req_file = case_dir / "requirements.md"

    if not expected_file.exists():
        raise FileNotFoundError(f"Missing expected.json in {case_dir}")
    if not repo_dir.exists():
        raise FileNotFoundError(f"Missing repo/ directory in {case_dir}")
    if not req_file.exists():
        raise FileNotFoundError(f"Missing requirements.md in {case_dir}")

    with open(expected_file, "r", encoding="utf-8") as f:
        expected_data = json.load(f)

    req_text = req_file.read_text(encoding="utf-8")
    requirements = parse_requirements(req_text)
    index = inspect_repository(repo_dir)
    retriever = HybridRetriever(index)

    # Build gold label maps by requirement ID and condition ID
    gold_reqs = {r["id"]: r for r in expected_data.get("requirements", [])}
    gold_conds_map: dict[str, dict[str, Any]] = {}
    for r in expected_data.get("requirements", []):
        for c in r.get("conditions", []):
            gold_conds_map[c["id"]] = c

    per_condition_metrics: list[dict[str, Any]] = []

    test_r5_list: list[float] = []
    test_r8_list: list[float] = []
    test_p5_list: list[float] = []
    test_mrr_list: list[float] = []

    comb_r5_list: list[float] = []
    comb_r8_list: list[float] = []
    comb_p5_list: list[float] = []
    comb_p8_list: list[float] = []
    comb_mrr_list: list[float] = []

    for req in requirements:
        gold_info = gold_reqs.get(req.id, {})

        for cond in req.conditions:
            cond_gold = gold_conds_map.get(cond.id, {})
            gold_tests = cond_gold.get("relevant_tests", gold_info.get("relevant_tests", []))
            gold_symbols = cond_gold.get("relevant_symbols", gold_info.get("relevant_symbols", []))
            gold_all = list(set(gold_tests + gold_symbols))

            cand = retriever.retrieve_candidates_for_condition(cond, requirement=req)

            # Test-specific retrieval metrics
            if gold_tests:
                t_r5 = compute_recall_at_k(cand.test_ids, gold_tests, k=5)
                t_r8 = compute_recall_at_k(cand.test_ids, gold_tests, k=8)
                t_p5 = compute_precision_at_k(cand.test_ids, gold_tests, k=5)
                t_mrr = compute_reciprocal_rank(cand.test_ids, gold_tests)
                test_r5_list.append(t_r5)
                test_r8_list.append(t_r8)
                test_p5_list.append(t_p5)
                test_mrr_list.append(t_mrr)
            else:
                t_r5 = t_r8 = t_p5 = t_mrr = 1.0

            # Combined retrieval metrics
            ranked_all = cand.all_candidate_ids
            if gold_all:
                c_r5 = compute_recall_at_k(ranked_all, gold_all, k=5)
                c_r8 = compute_recall_at_k(ranked_all, gold_all, k=8)
                c_p5 = compute_precision_at_k(ranked_all, gold_all, k=5)
                c_p8 = compute_precision_at_k(ranked_all, gold_all, k=8)
                c_mrr = compute_reciprocal_rank(ranked_all, gold_all)
                comb_r5_list.append(c_r5)
                comb_r8_list.append(c_r8)
                comb_p5_list.append(c_p5)
                comb_p8_list.append(c_p8)
                comb_mrr_list.append(c_mrr)
            else:
                c_r5 = c_r8 = c_p5 = c_p8 = c_mrr = 1.0

            per_condition_metrics.append({
                "condition_id": cond.id,
                "gold_tests": gold_tests,
                "gold_symbols": gold_symbols,
                "retrieved_tests": cand.test_ids,
                "retrieved_symbols": cand.symbol_ids,
                "test_recall@5": round(t_r5, 4),
                "test_mrr": round(t_mrr, 4),
                "combined_recall@5": round(c_r5, 4),
                "combined_recall@8": round(c_r8, 4),
                "combined_precision@5": round(c_p5, 4),
                "combined_precision@8": round(c_p8, 4),
                "combined_mrr": round(c_mrr, 4),
            })

    summary = {
        "case_id": expected_data.get("case_id", case_dir.name),
        "total_conditions": len(per_condition_metrics),
        "evaluated_conditions": len(comb_r5_list),
        # Test-specific metrics
        "test_mean_recall@5": round(sum(test_r5_list) / len(test_r5_list), 4) if test_r5_list else 1.0,
        "test_mean_recall@8": round(sum(test_r8_list) / len(test_r8_list), 4) if test_r8_list else 1.0,
        "test_mean_mrr": round(sum(test_mrr_list) / len(test_mrr_list), 4) if test_mrr_list else 1.0,
        # Combined overall metrics
        "combined_mean_recall@5": round(sum(comb_r5_list) / len(comb_r5_list), 4) if comb_r5_list else 1.0,
        "combined_mean_recall@8": round(sum(comb_r8_list) / len(comb_r8_list), 4) if comb_r8_list else 1.0,
        "combined_mean_precision@5": round(sum(comb_p5_list) / len(comb_p5_list), 4) if comb_p5_list else 1.0,
        "combined_mean_precision@8": round(sum(comb_p8_list) / len(comb_p8_list), 4) if comb_p8_list else 1.0,
        "combined_mean_mrr": round(sum(comb_mrr_list) / len(comb_mrr_list), 4) if comb_mrr_list else 1.0,
        "per_condition": per_condition_metrics,
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate SpecTrail retrieval metrics")
    parser.add_argument("--retrieval", action="store_true", help="Run retrieval metrics")
    parser.add_argument("--case", default="G01", help="Case directory name in eval/cases/")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    case_dir = repo_root / "eval" / "cases" / args.case

    if not case_dir.exists():
        print(f"Error: case directory '{case_dir}' not found.", file=sys.stderr)
        return 1

    results = evaluate_case_retrieval(case_dir)
    print(f"=== Retrieval Evaluation: {results['case_id']} ===")
    print(f"  Conditions evaluated       : {results['evaluated_conditions']}")
    print("  -- Test Retrieval --")
    print(f"  Test Mean Recall@5         : {results['test_mean_recall@5']:.4f}")
    print(f"  Test Mean Recall@8         : {results['test_mean_recall@8']:.4f}")
    print(f"  Test Mean MRR              : {results['test_mean_mrr']:.4f}")
    print("  -- Combined (Tests + Symbols) --")
    print(f"  Combined Mean Recall@5     : {results['combined_mean_recall@5']:.4f}")
    print(f"  Combined Mean Recall@8     : {results['combined_mean_recall@8']:.4f}")
    print(f"  Combined Mean Precision@5  : {results['combined_mean_precision@5']:.4f}")
    print(f"  Combined Mean Precision@8  : {results['combined_mean_precision@8']:.4f}")
    print(f"  Combined Mean MRR          : {results['combined_mean_mrr']:.4f}")
    print("\nPer-Condition Breakdown:")
    for c in results["per_condition"]:
        print(
            f"  {c['condition_id']:12s} | Test R@5: {c['test_recall@5']:.2f} | Test MRR: {c['test_mrr']:.2f} | "
            f"Comb R@5: {c['combined_recall@5']:.2f} | Comb MRR: {c['combined_mrr']:.2f} | "
            f"tests: {c['retrieved_tests'][:2]}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
