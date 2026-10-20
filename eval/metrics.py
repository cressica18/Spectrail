"""
eval/metrics.py
===============
Evaluation metrics suite and benchmarking calculation for SpecTrail.
Computes:
1. Retrieval metrics: Recall@K, Precision@K (K=5, 8), and Mean Reciprocal Rank (MRR)
   across test IDs, symbol IDs, and combined evidence items.
2. Linking metrics: Precision, Recall, F1, and rejection reason breakdown.
3. Status metrics: 3x3 confusion matrix, accuracy, false-Verified count & rate,
   and false-Failed count & rate.

Deterministic and locally executable in CI/mock mode without live LLM calls.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from backend.app.ingest.requirements_parser import parse_requirements
from backend.app.inspector.ast_inspector import inspect_repository
from backend.app.pipeline import run_verification_pipeline
from backend.app.retrieval.retriever import HybridRetriever
from backend.app.sandbox.modes import ExecutionMode
from backend.app.schemas import Report


STATUS_CLASSES = ["Verified", "Failed", "Unverified"]


def compute_recall_at_k(retrieved: list[str], gold: list[str], k: int) -> float:
    """Compute Recall@K = |Retrieved[:k] ∩ Gold| / |Gold|."""
    if not gold:
        return 1.0  # Empty gold means no relevant items exist; not penalized
    if k <= 0:
        return 0.0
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


def compute_linking_metrics(
    predicted_links: list[tuple[str, str]] | set[tuple[str, str]],
    gold_links: list[tuple[str, str]] | set[tuple[str, str]],
) -> dict[str, Any]:
    """Compute Precision, Recall, and F1 for requirement/condition to evidence links.

    Links are tuples of (condition_id, evidence_id).
    """
    pred_set = set(predicted_links)
    gold_set = set(gold_links)

    if not gold_set and not pred_set:
        return {
            "precision": 1.0,
            "recall": 1.0,
            "f1": 1.0,
            "predicted_count": 0,
            "gold_count": 0,
            "tp_count": 0,
        }
    if not gold_set:
        return {
            "precision": 0.0,
            "recall": 1.0,
            "f1": 0.0,
            "predicted_count": len(pred_set),
            "gold_count": 0,
            "tp_count": 0,
        }
    if not pred_set:
        return {
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "predicted_count": 0,
            "gold_count": len(gold_set),
            "tp_count": 0,
        }

    tp = len(pred_set.intersection(gold_set))
    precision = tp / len(pred_set)
    recall = tp / len(gold_set)
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "predicted_count": len(pred_set),
        "gold_count": len(gold_set),
        "tp_count": tp,
    }


def compute_status_metrics(
    predicted_statuses: dict[str, str],
    gold_statuses: dict[str, str],
) -> dict[str, Any]:
    """Compute classification accuracy, 3x3 confusion matrix, and safety-critical failure metrics.

    Evaluates across classes: Verified, Failed, Unverified.
    Safety-critical metrics:
    - false_verified_count: predicted Verified, gold was not Verified
    - false_verified_rate: false_verified_count / total predicted Verified
    - false_failed_count: predicted Failed, gold was not Failed
    - false_failed_rate: false_failed_count / total predicted Failed
    """
    req_ids = sorted(list(gold_statuses.keys()))
    total = len(req_ids)
    if total == 0:
        return {
            "total_requirements": 0,
            "correct_count": 0,
            "accuracy": 1.0,
            "confusion_matrix": {g: {p: 0 for p in STATUS_CLASSES} for g in STATUS_CLASSES},
            "false_verified_count": 0,
            "false_verified_rate": 0.0,
            "false_failed_count": 0,
            "false_failed_rate": 0.0,
            "per_class": {},
        }

    matrix: dict[str, dict[str, int]] = {g: {p: 0 for p in STATUS_CLASSES} for g in STATUS_CLASSES}
    correct = 0

    for req_id in req_ids:
        gold = gold_statuses[req_id]
        pred = predicted_statuses.get(req_id, "Unverified")

        gold_norm = gold.capitalize() if gold.capitalize() in STATUS_CLASSES else "Unverified"
        pred_norm = pred.capitalize() if pred.capitalize() in STATUS_CLASSES else "Unverified"

        matrix[gold_norm][pred_norm] += 1
        if gold_norm == pred_norm:
            correct += 1

    accuracy = correct / total

    # Safety-critical: False Verified
    total_pred_verified = sum(matrix[g]["Verified"] for g in STATUS_CLASSES)
    false_verified_count = sum(matrix[g]["Verified"] for g in STATUS_CLASSES if g != "Verified")
    false_verified_rate = (false_verified_count / total_pred_verified) if total_pred_verified > 0 else 0.0

    # Safety-critical: False Failed
    total_pred_failed = sum(matrix[g]["Failed"] for g in STATUS_CLASSES)
    false_failed_count = sum(matrix[g]["Failed"] for g in STATUS_CLASSES if g != "Failed")
    false_failed_rate = (false_failed_count / total_pred_failed) if total_pred_failed > 0 else 0.0

    # Per-class precision, recall, F1
    per_class = {}
    for cls in STATUS_CLASSES:
        tp = matrix[cls][cls]
        pred_total = sum(matrix[g][cls] for g in STATUS_CLASSES)
        gold_total = sum(matrix[cls][p] for p in STATUS_CLASSES)

        p = (tp / pred_total) if pred_total > 0 else (1.0 if gold_total == 0 else 0.0)
        r = (tp / gold_total) if gold_total > 0 else (1.0 if pred_total == 0 else 0.0)
        f1 = (2 * p * r) / (p + r) if (p + r) > 0 else 0.0
        per_class[cls] = {
            "precision": round(p, 4),
            "recall": round(r, 4),
            "f1": round(f1, 4),
            "support": gold_total,
        }

    return {
        "total_requirements": total,
        "correct_count": correct,
        "accuracy": round(accuracy, 4),
        "confusion_matrix": matrix,
        "false_verified_count": false_verified_count,
        "false_verified_rate": round(false_verified_rate, 4),
        "false_failed_count": false_failed_count,
        "false_failed_rate": round(false_failed_rate, 4),
        "per_class": per_class,
    }


def evaluate_case_retrieval(case_dir: Path) -> dict[str, Any]:
    """Evaluate retrieval only on a golden case directory containing repo/ and expected.json."""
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
        "test_mean_recall@5": round(sum(test_r5_list) / len(test_r5_list), 4) if test_r5_list else 1.0,
        "test_mean_recall@8": round(sum(test_r8_list) / len(test_r8_list), 4) if test_r8_list else 1.0,
        "test_mean_precision@5": round(sum(test_p5_list) / len(test_p5_list), 4) if test_p5_list else 1.0,
        "test_mean_mrr": round(sum(test_mrr_list) / len(test_mrr_list), 4) if test_mrr_list else 1.0,
        "combined_mean_recall@5": round(sum(comb_r5_list) / len(comb_r5_list), 4) if comb_r5_list else 1.0,
        "combined_mean_recall@8": round(sum(comb_r8_list) / len(comb_r8_list), 4) if comb_r8_list else 1.0,
        "combined_mean_precision@5": round(sum(comb_p5_list) / len(comb_p5_list), 4) if comb_p5_list else 1.0,
        "combined_mean_precision@8": round(sum(comb_p8_list) / len(comb_p8_list), 4) if comb_p8_list else 1.0,
        "combined_mean_mrr": round(sum(comb_mrr_list) / len(comb_mrr_list), 4) if comb_mrr_list else 1.0,
        "per_condition": per_condition_metrics,
    }
    return summary


def evaluate_case(
    case_dir: Path,
    exec_mode: ExecutionMode = ExecutionMode.TRUSTED_ONLY,
    work_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute end-to-end evaluation on a golden case directory and compute all metrics."""
    case_dir = case_dir.resolve()
    expected_file = case_dir / "expected.json"
    req_file = case_dir / "requirements.md"
    repo_dir = case_dir / "repo"
    claims_file = case_dir / "adversarial_claims.json"

    with open(expected_file, "r", encoding="utf-8") as f:
        expected_data = json.load(f)

    req_text = req_file.read_text(encoding="utf-8")
    proposed_claims = None
    if claims_file.exists():
        with open(claims_file, "r", encoding="utf-8") as f:
            proposed_claims = json.load(f)

    # 1. Run pipeline
    report = run_verification_pipeline(
        requirements_text=req_text,
        zip_bytes=None,
        repo_dir_override=repo_dir,
        exec_mode=exec_mode,
        data_dir=work_dir,
        proposed_claims=proposed_claims,
    )

    # 2. Retrieval metrics
    retrieval_summary = evaluate_case_retrieval(case_dir)

    # 3. Linking metrics
    gold_links: list[tuple[str, str]] = []
    gold_statuses: dict[str, str] = {}
    for r in expected_data.get("requirements", []):
        gold_statuses[r["id"]] = r.get("expected_status", "Unverified")
        for c in r.get("conditions", []):
            for t in c.get("relevant_tests", []):
                gold_links.append((c["id"], t))

    pred_links = [(l.condition_id, l.evidence_id) for l in report.validated_links if l.relation == "asserts"]
    linking_summary = compute_linking_metrics(pred_links, gold_links)

    # Rejection breakdown
    rejection_breakdown: dict[str, int] = {}
    for rc in report.rejected_claims:
        rejection_breakdown[rc.reason_code] = rejection_breakdown.get(rc.reason_code, 0) + 1
    linking_summary["rejection_counts"] = rejection_breakdown

    # 4. Status metrics
    pred_statuses = {r.req_id: r.status.value for r in report.requirements}
    status_summary = compute_status_metrics(pred_statuses, gold_statuses)

    return {
        "case_id": expected_data.get("case_id", case_dir.name),
        "title": expected_data.get("title", case_dir.name),
        "retrieval": retrieval_summary,
        "linking": linking_summary,
        "status": status_summary,
        "pipeline_summary": {
            "total_requirements": report.summary.total_requirements,
            "verified_count": report.summary.verified_count,
            "failed_count": report.summary.failed_count,
            "unverified_count": report.summary.unverified_count,
            "total_tests": report.summary.total_tests,
            "tests_passed": report.summary.tests_passed,
            "tests_failed": report.summary.tests_failed,
        },
        "per_requirement": [
            {
                "req_id": r.req_id,
                "status": r.status.value,
                "gold_status": gold_statuses.get(r.req_id),
                "reason_code": r.reason_code.value if r.reason_code else None,
            }
            for r in report.requirements
        ],
    }


def evaluate_all_cases(
    cases_dir: Path,
    exec_mode: ExecutionMode = ExecutionMode.TRUSTED_ONLY,
    work_dir: Path | None = None,
) -> dict[str, Any]:
    """Run full evaluation suite across all golden cases and compute micro/macro aggregates."""
    case_subdirs = sorted([d for d in cases_dir.iterdir() if d.is_dir() and (d / "expected.json").exists()])

    case_results: list[dict[str, Any]] = []
    total_reqs = 0
    total_correct = 0
    total_false_v = 0
    total_pred_v = 0
    total_false_f = 0
    total_pred_f = 0

    all_retrieval_r5 = []
    all_retrieval_r8 = []
    all_retrieval_p5 = []
    all_retrieval_mrr = []
    all_linking_f1 = []

    for c_dir in case_subdirs:
        res = evaluate_case(c_dir, exec_mode=exec_mode, work_dir=work_dir)
        case_results.append(res)

        status_met = res["status"]
        total_reqs += status_met["total_requirements"]
        total_correct += status_met["correct_count"]
        total_false_v += status_met["false_verified_count"]
        total_false_f += status_met["false_failed_count"]

        # Pred V and F totals from confusion matrix
        cm = status_met["confusion_matrix"]
        total_pred_v += sum(cm[g]["Verified"] for g in STATUS_CLASSES)
        total_pred_f += sum(cm[g]["Failed"] for g in STATUS_CLASSES)

        ret = res["retrieval"]
        all_retrieval_r5.append(ret["combined_mean_recall@5"])
        all_retrieval_r8.append(ret["combined_mean_recall@8"])
        all_retrieval_p5.append(ret["combined_mean_precision@5"])
        all_retrieval_mrr.append(ret["combined_mean_mrr"])

        all_linking_f1.append(res["linking"]["f1"])

    macro_accuracy = sum(c["status"]["accuracy"] for c in case_results) / len(case_results) if case_results else 0.0
    micro_accuracy = (total_correct / total_reqs) if total_reqs > 0 else 0.0
    false_v_rate = (total_false_v / total_pred_v) if total_pred_v > 0 else 0.0
    false_f_rate = (total_false_f / total_pred_f) if total_pred_f > 0 else 0.0

    return {
        "total_cases": len(case_results),
        "total_requirements": total_reqs,
        "total_correct": total_correct,
        "micro_accuracy": round(micro_accuracy, 4),
        "macro_accuracy": round(macro_accuracy, 4),
        "total_false_verified": total_false_v,
        "false_verified_rate": round(false_v_rate, 4),
        "total_false_failed": total_false_f,
        "false_failed_rate": round(false_f_rate, 4),
        "mean_combined_recall@5": round(sum(all_retrieval_r5) / len(all_retrieval_r5), 4) if all_retrieval_r5 else 0.0,
        "mean_combined_recall@8": round(sum(all_retrieval_r8) / len(all_retrieval_r8), 4) if all_retrieval_r8 else 0.0,
        "mean_combined_precision@5": round(sum(all_retrieval_p5) / len(all_retrieval_p5), 4) if all_retrieval_p5 else 0.0,
        "mean_combined_mrr": round(sum(all_retrieval_mrr) / len(all_retrieval_mrr), 4) if all_retrieval_mrr else 0.0,
        "mean_linking_f1": round(sum(all_linking_f1) / len(all_linking_f1), 4) if all_linking_f1 else 0.0,
        "cases": case_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate SpecTrail retrieval, linking, and status metrics")
    parser.add_argument("--retrieval", action="store_true", help="Run retrieval metrics only")
    parser.add_argument("--case", default=None, help="Specific case ID (e.g. G01)")
    parser.add_argument("--all", action="store_true", help="Evaluate all golden cases")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parents[1]
    cases_dir = repo_root / "eval" / "cases"

    if args.all or (args.case is None and not args.retrieval):
        results = evaluate_all_cases(cases_dir)
        print("=== SpecTrail Benchmark Evaluation Summary ===")
        print(f"Total Cases Evaluated   : {results['total_cases']}")
        print(f"Total Requirements      : {results['total_requirements']}")
        print(f"Micro Accuracy          : {results['micro_accuracy'] * 100:.2f}% ({results['total_correct']}/{results['total_requirements']})")
        print(f"Macro Accuracy          : {results['macro_accuracy'] * 100:.2f}%")
        print(f"False-Verified Count    : {results['total_false_verified']} (Rate: {results['false_verified_rate'] * 100:.2f}%)")
        print(f"False-Failed Count      : {results['total_false_failed']} (Rate: {results['false_failed_rate'] * 100:.2f}%)")
        print(f"Mean Retrieval Recall@5 : {results['mean_combined_recall@5']:.4f}")
        print(f"Mean Retrieval Precision@5: {results['mean_combined_precision@5']:.4f}")
        print(f"Mean Retrieval MRR      : {results['mean_combined_mrr']:.4f}")
        print(f"Mean Linking F1         : {results['mean_linking_f1']:.4f}")
        print("\nPer-Case Breakdown:")
        for c in results["cases"]:
            st = c["status"]
            print(f"  {c['case_id']:5s} | Acc: {st['accuracy']:.2f} ({st['correct_count']}/{st['total_requirements']}) | False-V: {st['false_verified_count']} | False-F: {st['false_failed_count']} | Link F1: {c['linking']['f1']:.2f}")
        return 0

    case_name = args.case or "G01"
    case_dir = cases_dir / case_name
    if not case_dir.exists():
        print(f"Error: case directory '{case_dir}' not found.", file=sys.stderr)
        return 1

    if args.retrieval:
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
        return 0

    c_res = evaluate_case(case_dir)
    print(f"=== Case Evaluation: {c_res['case_id']} ({c_res['title']}) ===")
    print(f"  Accuracy           : {c_res['status']['accuracy'] * 100:.1f}%")
    print(f"  False-Verified     : {c_res['status']['false_verified_count']} (Rate: {c_res['status']['false_verified_rate']:.2f})")
    print(f"  False-Failed       : {c_res['status']['false_failed_count']} (Rate: {c_res['status']['false_failed_rate']:.2f})")
    print(f"  Linking F1         : {c_res['linking']['f1']:.4f}")
    print(f"  Retrieval MRR      : {c_res['retrieval']['combined_mean_mrr']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
