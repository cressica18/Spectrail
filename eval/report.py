"""
eval/report.py
==============
Evaluation reporting, regression detection, and comparison utilities.

Provides:
- Comprehensive evaluation reports with category-wise analysis
- Baseline comparison and regression detection
- False positive/negative analysis
- Performance bottleneck identification
- Reproducible report generation
- Historical result tracking without overwriting
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_baseline(results_dir: Path, baseline_name: str | None = None) -> dict[str, Any] | None:
    """Load baseline results for comparison."""
    if baseline_name:
        baseline_path = results_dir / baseline_name
    else:
        # Try to find a baseline file
        baseline_candidates = [
            results_dir / "baseline.json",
            results_dir / "latest_baseline.json",
        ]
        # Also look for files with 'baseline' in name
        for f in results_dir.glob("*baseline*.json"):
            if f.name != "latest.json":
                baseline_candidates.append(f)
        baseline_path = None
        for candidate in baseline_candidates:
            if candidate.exists():
                baseline_path = candidate
                break
    
    if baseline_path and baseline_path.exists():
        try:
            with open(baseline_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def save_baseline(results_dir: Path, report: dict[str, Any], name: str = "baseline.json") -> Path:
    """Save results as baseline for future comparisons."""
    baseline_path = results_dir / name
    # Never overwrite if it's the "current" baseline that might be referenced
    if baseline_path.exists() and name == "baseline.json":
        # Create timestamped backup
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_path = results_dir / f"baseline_backup_{timestamp}.json"
        baseline_path.rename(backup_path)
    
    with open(baseline_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return baseline_path


def compare_with_baseline(current: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    """Compare current results with baseline and identify regressions/improvements."""
    current_metrics = current.get("metrics", {})
    baseline_metrics = baseline.get("metrics", {})
    
    comparison = {
        "baseline_timestamp": baseline.get("timestamp"),
        "current_timestamp": current.get("timestamp"),
        "regressions": [],
        "improvements": [],
        "unchanged": [],
        "summary": {}
    }
    
    # Key metrics to compare
    key_metrics = [
        ("micro_accuracy", "Micro Accuracy", True),  # higher is better
        ("macro_accuracy", "Macro Accuracy", True),
        ("false_verified_rate", "False Verified Rate", False),  # lower is better
        ("false_failed_rate", "False Failed Rate", False),  # lower is better
        ("mean_retrieval_recall@5", "Retrieval Recall@5", True),
        ("mean_retrieval_mrr", "Retrieval MRR", True),
        ("mean_linking_f1", "Linking F1", True),
    ]
    
    for key, name, higher_better in key_metrics:
        curr_val = current_metrics.get(key)
        base_val = baseline_metrics.get(key)
        
        if curr_val is None or base_val is None:
            continue
        
        diff = curr_val - base_val
        diff_pct = (diff / base_val * 100) if base_val != 0 else (100 if diff != 0 else 0)
        
        comparison["summary"][key] = {
            "current": curr_val,
            "baseline": base_val,
            "diff": diff,
            "diff_pct": diff_pct,
            "name": name
        }
        
        # Consider significant changes (>1% or >0.001 absolute)
        if abs(diff) > 0.001 or abs(diff_pct) > 1.0:
            if (higher_better and diff < -0.001) or (not higher_better and diff > 0.001):
                comparison["regressions"].append({
                    "metric": name,
                    "current": curr_val,
                    "baseline": base_val,
                    "diff": diff,
                    "diff_pct": diff_pct
                })
            elif (higher_better and diff > 0.001) or (not higher_better and diff < -0.001):
                comparison["improvements"].append({
                    "metric": name,
                    "current": curr_val,
                    "baseline": base_val,
                    "diff": diff,
                    "diff_pct": diff_pct
                })
            else:
                comparison["unchanged"].append(name)
        else:
            comparison["unchanged"].append(name)
    
    # Compare false verified/failed counts
    curr_fv = current_metrics.get("total_false_verified", 0)
    base_fv = baseline_metrics.get("total_false_verified", 0)
    curr_ff = current_metrics.get("total_false_failed", 0)
    base_ff = baseline_metrics.get("total_false_failed", 0)
    
    comparison["safety_critical"] = {
        "false_verified": {"current": curr_fv, "baseline": base_fv, "diff": curr_fv - base_fv},
        "false_failed": {"current": curr_ff, "baseline": base_ff, "diff": curr_ff - base_ff}
    }
    
    return comparison


def analyze_failures(current: dict[str, Any]) -> dict[str, Any]:
    """Analyze failed benchmark cases and identify patterns."""
    analysis = {
        "failed_cases": [],
        "false_verified_cases": [],
        "false_failed_cases": [],
        "retrieval_weaknesses": [],
        "category_performance": {},
        "patterns": []
    }
    
    case_summaries = current.get("case_summaries", [])
    
    for case in case_summaries:
        case_id = case.get("case_id")
        accuracy = case.get("accuracy", 1.0)
        fv = case.get("false_verified", 0)
        ff = case.get("false_failed", 0)
        linking_f1 = case.get("linking_f1", 1.0)
        retrieval_mrr = case.get("retrieval_mrr", 1.0)
        
        if accuracy < 1.0:
            analysis["failed_cases"].append({
                "case_id": case_id,
                "title": case.get("title"),
                "accuracy": accuracy,
                "false_verified": fv,
                "false_failed": ff,
                "linking_f1": linking_f1,
                "retrieval_mrr": retrieval_mrr,
                "per_requirement": case.get("per_requirement", [])
            })
        
        if fv > 0:
            analysis["false_verified_cases"].append({
                "case_id": case_id,
                "count": fv
            })
        
        if ff > 0:
            analysis["false_failed_cases"].append({
                "case_id": case_id,
                "count": ff
            })
        
        if retrieval_mrr < 0.8:
            analysis["retrieval_weaknesses"].append({
                "case_id": case_id,
                "mrr": retrieval_mrr,
                "issue": "Low retrieval MRR - relevant items not ranked highly"
            })
        
        if linking_f1 < 0.9:
            analysis["retrieval_weaknesses"].append({
                "case_id": case_id,
                "linking_f1": linking_f1,
                "issue": "Low linking F1 - evidence validation issues"
            })
    
    return analysis


def generate_comprehensive_report(current: dict[str, Any], baseline: dict[str, Any] | None = None) -> str:
    """Generate a comprehensive evaluation report in Markdown."""
    metrics = current.get("metrics", {})
    timestamp = current.get("timestamp", "unknown")
    variant = current.get("variant", "unknown")
    mode = current.get("mode", "unknown")
    
    lines = []
    lines.append(f"# SpecTrail Phase 8 Evaluation Report")
    lines.append(f"")
    lines.append(f"**Generated:** {datetime.now(timezone.utc).isoformat()}")
    lines.append(f"**Benchmark Timestamp:** {timestamp}")
    lines.append(f"**Variant:** {variant}")
    lines.append(f"**Mode:** {mode}")
    lines.append(f"")
    
    # Overall Performance
    lines.append("## Overall Performance")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Total Requirements | {metrics.get('total_requirements', 0)} |")
    lines.append(f"| Micro Accuracy | {metrics.get('micro_accuracy', 0)*100:.2f}% ({metrics.get('total_correct', 0)}/{metrics.get('total_requirements', 0)}) |")
    lines.append(f"| Macro Accuracy | {metrics.get('macro_accuracy', 0)*100:.2f}% |")
    lines.append(f"| False Verified (Count/Rate) | {metrics.get('total_false_verified', 0)} / {metrics.get('false_verified_rate', 0)*100:.2f}% |")
    lines.append(f"| False Failed (Count/Rate) | {metrics.get('total_false_failed', 0)} / {metrics.get('false_failed_rate', 0)*100:.2f}% |")
    lines.append(f"| Retrieval Recall@5 | {metrics.get('mean_retrieval_recall@5', 0):.4f} |")
    lines.append(f"| Retrieval Recall@8 | {metrics.get('mean_retrieval_recall@8', 0):.4f} |")
    lines.append(f"| Retrieval Precision@5 | {metrics.get('mean_retrieval_precision@5', 0):.4f} |")
    lines.append(f"| Retrieval MRR | {metrics.get('mean_retrieval_mrr', 0):.4f} |")
    lines.append(f"| Evidence Linking F1 | {metrics.get('mean_linking_f1', 0):.4f} |")
    lines.append(f"")
    
    # Baseline Comparison
    if baseline:
        comparison = compare_with_baseline(current, baseline)
        lines.append("## Baseline Comparison")
        lines.append("")
        lines.append(f"**Baseline:** {comparison['baseline_timestamp']}")
        lines.append(f"**Current:** {comparison['current_timestamp']}")
        lines.append(f"")
        
        if comparison['regressions']:
            lines.append("### ⚠️ Regressions")
            lines.append("")
            lines.append("| Metric | Baseline | Current | Change |")
            lines.append("|--------|----------|---------|--------|")
            for reg in comparison['regressions']:
                lines.append(f"| {reg['metric']} | {reg['baseline']:.4f} | {reg['current']:.4f} | {reg['diff']:.4f} ({reg['diff_pct']:.1f}%) |")
            lines.append(f"")
        
        if comparison['improvements']:
            lines.append("### ✅ Improvements")
            lines.append("")
            lines.append("| Metric | Baseline | Current | Change |")
            lines.append("|--------|----------|---------|--------|")
            for imp in comparison['improvements']:
                lines.append(f"| {imp['metric']} | {imp['baseline']:.4f} | {imp['current']:.4f} | +{imp['diff']:.4f} ({imp['diff_pct']:.1f}%) |")
            lines.append(f"")
        
        if comparison['safety_critical']['false_verified']['diff'] != 0 or comparison['safety_critical']['false_failed']['diff'] != 0:
            lines.append("### 🔒 Safety-Critical Changes")
            lines.append("")
            lines.append(f"- False Verified: {comparison['safety_critical']['false_verified']['baseline']} → {comparison['safety_critical']['false_verified']['current']} (Δ{comparison['safety_critical']['false_verified']['diff']:+d})")
            lines.append(f"- False Failed: {comparison['safety_critical']['false_failed']['baseline']} → {comparison['safety_critical']['false_failed']['current']} (Δ{comparison['safety_critical']['false_failed']['diff']:+d})")
            lines.append(f"")
    
    # Case-by-Case Performance
    lines.append("## Case-by-Case Performance")
    lines.append("")
    lines.append("| Case | Title | Category | Accuracy | False-V | False-F | Link F1 | Retrieval MRR |")
    lines.append("|------|-------|----------|----------|---------|---------|---------|---------------|")
    for case in current.get("case_summaries", []):
        lines.append(
            f"| {case.get('case_id')} | {case.get('title')} | {case.get('category', '—')} | "
            f"{case.get('accuracy',0)*100:.1f}% | {case.get('false_verified',0)} | {case.get('false_failed',0)} | "
            f"{case.get('linking_f1',0):.4f} | {case.get('retrieval_mrr',0):.4f} |"
        )
    lines.append(f"")

    # Category-Wise Summary
    case_summaries = current.get("case_summaries", [])
    category_groups: dict[str, list] = {}
    for case in case_summaries:
        cat = case.get("category", "uncategorized")
        category_groups.setdefault(cat, []).append(case)

    if len(category_groups) > 1:
        lines.append("## Category-Wise Summary")
        lines.append("")
        lines.append("| Category | Cases | Avg Accuracy | False-V | False-F | Avg Link F1 | Avg MRR |")
        lines.append("|----------|-------|-------------|---------|---------|-------------|---------|")
        for cat in sorted(category_groups):
            group = category_groups[cat]
            n = len(group)
            avg_acc = sum(c.get("accuracy", 0) for c in group) / n
            total_fv = sum(c.get("false_verified", 0) for c in group)
            total_ff = sum(c.get("false_failed", 0) for c in group)
            avg_f1 = sum(c.get("linking_f1", 0) for c in group) / n
            avg_mrr = sum(c.get("retrieval_mrr", 0) for c in group) / n
            lines.append(
                f"| {cat} | {n} | {avg_acc*100:.1f}% | {total_fv} | {total_ff} | "
                f"{avg_f1:.4f} | {avg_mrr:.4f} |"
            )
        lines.append(f"")
    
    # Error Analysis
    analysis = analyze_failures(current)
    if analysis['failed_cases']:
        lines.append("## Failed Cases & Error Analysis")
        lines.append("")
        for failed in analysis['failed_cases']:
            lines.append(f"### {failed['case_id']}: {failed['title']}")
            lines.append(f"- Accuracy: {failed['accuracy']*100:.1f}%")
            lines.append(f"- False Verified: {failed['false_verified']}, False Failed: {failed['false_failed']}")
            lines.append(f"- Linking F1: {failed['linking_f1']:.4f}, Retrieval MRR: {failed['retrieval_mrr']:.4f}")
            lines.append(f"")
    
    if analysis['retrieval_weaknesses']:
        lines.append("## Retrieval & Traceability Weaknesses")
        lines.append("")
        for weakness in analysis['retrieval_weaknesses']:
            lines.append(f"- **{weakness['case_id']}**: {weakness['issue']}")
        lines.append(f"")
    
    # Performance
    if 'duration_seconds' in metrics or current.get('duration_seconds'):
        duration = current.get('duration_seconds') or metrics.get('duration_seconds')
        lines.append("## Performance")
        lines.append("")
        lines.append(f"- **Total Evaluation Time:** {duration:.2f}s")
        lines.append(f"- **Live API Calls:** {current.get('live_api_calls', 0)}")
        lines.append(f"- **Estimated Cost:** ${current.get('estimated_cost_usd', 0.0):.4f}")
        lines.append(f"")
    
    lines.append("## Notes")
    lines.append("")
    lines.append("- All metrics computed without live LLM calls in mock mode")
    lines.append("- False Verified and False Failed are safety-critical metrics")
    lines.append("- Results are reproducible and stored without overwriting history")
    lines.append("- Mutation testing results are kept separate from verdict accuracy")
    
    return "\n".join(lines)


def save_comprehensive_report(current: dict[str, Any], results_dir: Path, baseline: dict[str, Any] | None = None) -> tuple[Path, Path]:
    """Save comprehensive report in both JSON and Markdown formats."""
    timestamp = current.get("timestamp") or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    
    # Save detailed JSON report
    detailed_report = {
        **current,
        "comprehensive_analysis": analyze_failures(current),
        "baseline_comparison": compare_with_baseline(current, baseline) if baseline else None,
        "generated_at": datetime.now(timezone.utc).isoformat()
    }
    
    json_path = results_dir / f"{timestamp}_comprehensive.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(detailed_report, f, indent=2)
    
    # Save Markdown report
    md_content = generate_comprehensive_report(current, baseline)
    md_path = results_dir / f"{timestamp}_comprehensive.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)
    
    return json_path, md_path
