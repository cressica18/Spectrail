"""
eval/run.py
===========
Reproducible command-line evaluation entry point for SpecTrail benchmarks.

Supports:
- Modes: mock (local, deterministic, zero live LLM calls) or live (with cost caps)
- Variants: baseline (current direct pipeline) and agentic (deferred to Phase 9)
- Cases: individual (e.g. G01) or 'all' (G01 through G08)
- Formats: JSON results file, Markdown summary table, and updates eval/results/latest.json

Usage:
    python -m eval.run --mode mock --case all
    python -m eval.run --mode mock --case G01
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

repo_root = Path(__file__).resolve().parents[1]
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from eval.metrics import evaluate_all_cases, evaluate_case, evaluate_case_retrieval
from eval.report import load_baseline, save_baseline, save_comprehensive_report, compare_with_baseline
from backend.app.sandbox.modes import ExecutionMode


def run_evaluation(
    mode: str = "mock",
    variant: str = "baseline",
    case_name: str = "all",
    output_dir: Path | None = None,
    repeat: int = 1,
    max_cost: float | None = None,
    no_cache: bool = False,
    save_baseline_flag: bool = False,
    compare_baseline: bool = True,
) -> dict[str, Any]:
    """Execute evaluation harness runs and compile structured benchmark reports."""
    repo_root = Path(__file__).resolve().parents[1]
    cases_dir = repo_root / "eval" / "cases"
    output_dir = output_dir or (repo_root / "eval" / "results")
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")

    # Handle agentic variant: Phase 9 investigation loop
    max_investigations: int = 0
    if variant.lower() == "agentic":
        print(
            "Notice: Running Phase 9 agentic investigation loop with "
            f"max_investigations=2 (baseline=0). Variant recorded as 'agentic'.",
            file=sys.stderr,
        )
        max_investigations = 2

    # Live mode checks
    if mode == "live":
        if os.environ.get("SPECTRAIL_ALLOW_LIVE_EVAL") != "1":
            raise RuntimeError(
                "Live evaluation refused: SPECTRAIL_ALLOW_LIVE_EVAL=1 environment variable "
                "is not set. Live evaluation incurs API token costs."
            )
        if max_cost is None:
            raise ValueError("Live evaluation requires an explicit --max-cost cap in USD.")

    # Execute runs (supports repeat count)
    runs_data: list[dict[str, Any]] = []

    for r_idx in range(repeat):
        work_dir = output_dir / f"scratch_run_{r_idx}"
        if case_name.lower() == "all":
            run_res = evaluate_all_cases(
                cases_dir,
                exec_mode=ExecutionMode.TRUSTED_ONLY,
                work_dir=work_dir,
                max_investigations=max_investigations,
            )
        else:
            target_case_dir = cases_dir / case_name.upper()
            if not target_case_dir.exists():
                raise FileNotFoundError(f"Case '{case_name}' not found in {cases_dir}")
            single_res = evaluate_case(
                target_case_dir,
                exec_mode=ExecutionMode.TRUSTED_ONLY,
                work_dir=work_dir,
                max_investigations=max_investigations,
            )
            run_res = {
                "total_cases": 1,
                "total_requirements": single_res["status"]["total_requirements"],
                "total_correct": single_res["status"]["correct_count"],
                "micro_accuracy": single_res["status"]["accuracy"],
                "macro_accuracy": single_res["status"]["accuracy"],
                "total_false_verified": single_res["status"]["false_verified_count"],
                "false_verified_rate": single_res["status"]["false_verified_rate"],
                "total_false_failed": single_res["status"]["false_failed_count"],
                "false_failed_rate": single_res["status"]["false_failed_rate"],
                "mean_combined_recall@5": single_res["retrieval"]["combined_mean_recall@5"],
                "mean_combined_recall@8": single_res["retrieval"]["combined_mean_recall@8"],
                "mean_combined_precision@5": single_res["retrieval"]["combined_mean_precision@5"],
                "mean_combined_mrr": single_res["retrieval"]["combined_mean_mrr"],
                "mean_linking_f1": single_res["linking"]["f1"],
                "cases": [single_res],
            }
        runs_data.append(run_res)

    primary_run = runs_data[0]

    report_payload = {
        "timestamp": timestamp,
        "mode": mode,
        "variant": variant,
        "case_selection": case_name,
        "repeat_count": repeat,
        "live_api_calls": 0 if mode == "mock" else None,
        "estimated_cost_usd": 0.0 if mode == "mock" else None,
        "metrics": {
            "micro_accuracy": primary_run["micro_accuracy"],
            "macro_accuracy": primary_run["macro_accuracy"],
            "total_requirements": primary_run["total_requirements"],
            "total_correct": primary_run["total_correct"],
            "total_false_verified": primary_run["total_false_verified"],
            "false_verified_rate": primary_run["false_verified_rate"],
            "total_false_failed": primary_run["total_false_failed"],
            "false_failed_rate": primary_run["false_failed_rate"],
            "mean_retrieval_recall@5": primary_run["mean_combined_recall@5"],
            "mean_retrieval_recall@8": primary_run["mean_combined_recall@8"],
            "mean_retrieval_precision@5": primary_run["mean_combined_precision@5"],
            "mean_retrieval_mrr": primary_run["mean_combined_mrr"],
            "mean_linking_f1": primary_run["mean_linking_f1"],
        },
        "case_summaries": [
            {
                "case_id": c["case_id"],
                "title": c.get("title", ""),
                "accuracy": c["status"]["accuracy"],
                "false_verified": c["status"]["false_verified_count"],
                "false_failed": c["status"]["false_failed_count"],
                "linking_f1": c["linking"]["f1"],
                "retrieval_mrr": c["retrieval"]["combined_mean_mrr"],
                "per_requirement": c.get("per_requirement", []),
            }
            for c in primary_run["cases"]
        ],
    }

    # Save timestamped JSON
    out_json_path = output_dir / f"{timestamp}_{variant}.json"
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(report_payload, f, indent=2)

    # Save latest.json for API consumption
    latest_json_path = output_dir / "latest.json"
    with open(latest_json_path, "w", encoding="utf-8") as f:
        json.dump(report_payload, f, indent=2)

    # Generate Markdown summary table
    md_lines = [
        f"# SpecTrail Evaluation Report — {timestamp}",
        f"- **Mode:** `{mode}`",
        f"- **Variant:** `{variant}`",
        f"- **Case Selection:** `{case_name}`",
        f"- **Repeats:** `{repeat}`",
        "",
        "## Overall Summary",
        "| Metric | Value |",
        "|---|---|",
        f"| Total Cases Evaluated | {primary_run['total_cases']} |",
        f"| Total Requirements | {primary_run['total_requirements']} |",
        f"| Classification Accuracy | **{primary_run['micro_accuracy'] * 100:.2f}%** ({primary_run['total_correct']}/{primary_run['total_requirements']}) |",
        f"| Safety: False Verified Count | **{primary_run['total_false_verified']}** (Rate: {primary_run['false_verified_rate'] * 100:.2f}%) |",
        f"| Safety: False Failed Count | **{primary_run['total_false_failed']}** (Rate: {primary_run['false_failed_rate'] * 100:.2f}%) |",
        f"| Retrieval Mean Recall@5 | {primary_run['mean_combined_recall@5']:.4f} |",
        f"| Retrieval Mean Recall@8 | {primary_run['mean_combined_recall@8']:.4f} |",
        f"| Retrieval Mean Precision@5 | {primary_run['mean_combined_precision@5']:.4f} |",
        f"| Retrieval Mean MRR | {primary_run['mean_combined_mrr']:.4f} |",
        f"| Evidence Linking F1 | {primary_run['mean_linking_f1']:.4f} |",
        "",
        "## Case-by-Case Breakdown",
        "| Case | Title | Accuracy | False-V | False-F | Link F1 | Retrieval MRR |",
        "|---|---|---|---|---|---|---|",
    ]

    for c in report_payload["case_summaries"]:
        md_lines.append(
            f"| **{c['case_id']}** | {c['title']} | {c['accuracy'] * 100:.1f}% | {c['false_verified']} | {c['false_failed']} | {c['linking_f1']:.4f} | {c['retrieval_mrr']:.4f} |"
        )

    md_content = "\n".join(md_lines) + "\n"
    out_md_path = output_dir / f"{timestamp}_{variant}.md"
    with open(out_md_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    # Save comprehensive reports
    baseline_data = load_baseline(output_dir) if compare_baseline else None
    try:
        json_path, md_path = save_comprehensive_report(report_payload, output_dir, baseline_data)
        print(f"Comprehensive report saved to {json_path.name} and {md_path.name}", file=sys.stderr)
    except Exception as e:
        print(f"Warning: Failed to save comprehensive report: {e}", file=sys.stderr)
    
    # Save as baseline if requested
    if save_baseline_flag:
        try:
            baseline_path = save_baseline(output_dir, report_payload)
            print(f"Saved as baseline: {baseline_path.name}", file=sys.stderr)
        except Exception as e:
            print(f"Warning: Failed to save baseline: {e}", file=sys.stderr)
    
    # Show comparison if baseline exists
    if baseline_data and compare_baseline:
        try:
            comparison = compare_with_baseline(report_payload, baseline_data)
            if comparison['regressions']:
                print(f"\n⚠️  {len(comparison['regressions'])} regression(s) detected vs baseline!", file=sys.stderr)
            if comparison['improvements']:
                print(f"✅ {len(comparison['improvements'])} improvement(s) detected vs baseline!", file=sys.stderr)
        except Exception as e:
            print(f"Warning: Failed to compare with baseline: {e}", file=sys.stderr)

    return report_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SpecTrail Evaluation Harness CLI")
    parser.add_argument("--mode", choices=["mock", "live"], default="mock", help="Evaluation execution mode")
    parser.add_argument("--mock", action="store_true", help="Run benchmark in mock mode (default)")
    parser.add_argument("--variant", choices=["baseline", "agentic"], default="baseline", help="Pipeline variant")
    parser.add_argument("--case", default="all", help="Golden case name (e.g. G01) or 'all'")
    parser.add_argument("--output-dir", default=None, help="Directory to save eval results")
    parser.add_argument("--repeat", type=int, default=1, help="Number of benchmark repeat runs")
    parser.add_argument("--max-cost", type=float, default=None, help="Cost limit cap in USD for live runs")
    parser.add_argument("--no-cache", action="store_true", help="Bypass LLM cache during live runs")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    parser.add_argument("--save-baseline", action="store_true", help="Save results as baseline for future comparisons")
    parser.add_argument("--no-compare", action="store_true", help="Skip baseline comparison")
    args = parser.parse_args(argv)

    out_dir = Path(args.output_dir) if args.output_dir else None

    try:
        report = run_evaluation(
            mode=args.mode,
            variant=args.variant,
            case_name=args.case,
            output_dir=out_dir,
            repeat=args.repeat,
            max_cost=args.max_cost,
            no_cache=args.no_cache,
            save_baseline_flag=args.save_baseline,
            compare_baseline=not args.no_compare,
        )
    except Exception as exc:
        print(f"Evaluation error: {exc}", file=sys.stderr)
        return 1

    m = report["metrics"]
    print("=" * 64)
    print(f" SpecTrail Benchmark Run ({report['timestamp']}) — {report['variant'].upper()} [{report['mode'].upper()}]")
    print("=" * 64)
    print(f" Total Requirements      : {m['total_requirements']}")
    print(f" Micro Accuracy          : {m['micro_accuracy'] * 100:.2f}% ({m['total_correct']}/{m['total_requirements']})")
    print(f" Macro Accuracy          : {m['macro_accuracy'] * 100:.2f}%")
    print(f" False-Verified Count    : {m['total_false_verified']} (Rate: {m['false_verified_rate'] * 100:.2f}%)")
    print(f" False-Failed Count      : {m['total_false_failed']} (Rate: {m['false_failed_rate'] * 100:.2f}%)")
    print(f" Mean Retrieval Recall@5 : {m['mean_retrieval_recall@5']:.4f}")
    print(f" Mean Retrieval Recall@8 : {m['mean_retrieval_recall@8']:.4f}")
    print(f" Mean Retrieval MRR      : {m['mean_retrieval_mrr']:.4f}")
    print(f" Mean Evidence Link F1   : {m['mean_linking_f1']:.4f}")
    print("-" * 64)
    print(" Case Breakdown:")
    for c in report["case_summaries"]:
        print(
            f"   {c['case_id']:5s} ({c['title']:<16s}): Acc: {c['accuracy'] * 100:>5.1f}% | "
            f"False-V: {c['false_verified']} | False-F: {c['false_failed']} | "
            f"Link F1: {c['linking_f1']:.2f} | MRR: {c['retrieval_mrr']:.2f}"
        )
    print("=" * 64)
    print(f"Results saved to eval/results/{report['timestamp']}_{report['variant']}.json and eval/results/latest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
