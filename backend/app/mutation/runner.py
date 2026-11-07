"""
backend/app/mutation/runner.py
================================
High-level mutation testing runner.

Orchestrates the full mutation testing workflow:
1. Run baseline tests on unmutated code (to establish which tests pass)
2. Generate mutants from source files using the AST engine
3. Execute each mutant in the Docker sandbox
4. Classify each mutant by comparing against baseline (Killed vs Survived)
5. Aggregate results into MutationResult and MutationRunSummary

Never modifies the verdict engine (Verified/Failed/Unverified). Mutation
testing is a separate subsystem measuring test suite effectiveness.

Execution is Docker-only. If Docker is unavailable, all mutants receive
ERROR outcomes — host execution is never used as fallback.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from backend.app.limits import JobLimits, DEFAULT_LIMITS
from backend.app.sandbox.modes import ExecutionMode
from backend.app.sandbox.runner import run_tests
from backend.app.sandbox.policy import resolve_execution
from backend.app.schemas import JobSource, TestOutcome, TestResultItem
from backend.app.mutation.engine import MutationEngine, generate_mutants_for_source
from backend.app.mutation.sandbox import run_mutants_in_sandbox, MutantSandbox
from backend.app.mutation.schemas import (
    MutationOperator,
    MutationResult,
    MutationRunSummary,
    Mutant,
    MutantRecord,
    MutantOutcome,
)

logger = logging.getLogger(__name__)


class MutationRunnerError(Exception):
    """Raised when the mutation runner cannot proceed."""


def _baseline_test_results(
    repo_dir: Path,
    out_dir: Path,
    limits: JobLimits,
) -> Any:
    """
    Run the baseline test suite on unmutated code.

    Returns TestResults with the baseline pass/fail state. If execution
    is disabled or refused, returns a TestResults with executed=False.
    """
    effective_mode, refusal_reason = resolve_execution(
        source=JobSource.BUNDLED_EXAMPLE,
        configured_mode=ExecutionMode.DOCKER,
    )
    if effective_mode == ExecutionMode.DISABLED:
        from backend.app.schemas import TestResults
        return TestResults(
            executed=False,
            exec_mode="disabled",
            error_code="EXECUTION_REFUSED",
            raw_error=refusal_reason or "Baseline execution disabled",
        )

    return run_tests(
        repo_dir=repo_dir,
        out_dir=out_dir,
        mode=effective_mode,
        limits=limits,
        job_source=JobSource.BUNDLED_EXAMPLE,
    )


def _passing_nodeids(test_results: Any) -> set[str]:
    """Extract the set of test nodeids that passed in the baseline."""
    passing: set[str] = set()
    for item in getattr(test_results, "items", []) or []:
        if item.outcome == TestOutcome.PASSED:
            passing.add(item.nodeid)
    return passing


def _classify_mutant_with_baseline(
    mutant: Mutant,
    record: MutantRecord,
    baseline_passing: set[str],
    baseline_executed: bool,
) -> MutantRecord:
    """
    Re-classify a mutant record using baseline comparison.

    A mutant is Killed when:
    - Baseline executed successfully AND
    - At least one test that passed on baseline now fails/errors on the mutant

    Otherwise:
    - If all baseline-passing tests still pass -> SURVIVED
    - If baseline didn't execute -> preserve the sandbox outcome (ERROR/INVALID/TIMEOUT)
    """
    if not baseline_executed:
        # Cannot compare — keep the sandbox's own classification
        return record

    failing_on_mutant = set(record.failing_test_nodeids)

    # A mutant kills a test if that test passed on baseline but fails on mutant
    newly_failed = failing_on_mutant & baseline_passing

    if newly_failed:
        return MutantRecord(
            mutant=record.mutant,
            outcome=MutantOutcome.KILLED,
            killing_tests=sorted(newly_failed),
            failing_test_nodeids=sorted(failing_on_mutant),
            duration=record.duration,
        )

    # No baseline-passing test failed on the mutant
    # Check if the mutant run itself errored/timed out
    if record.outcome in (MutantOutcome.ERROR, MutantOutcome.TIMEOUT, MutantOutcome.INVALID):
        return record  # preserve sandbox-level classification

    return MutantRecord(
        mutant=record.mutant,
        outcome=MutantOutcome.SURVIVED,
        killing_tests=[],
        failing_test_nodeids=sorted(failing_on_mutant),
        duration=record.duration,
    )


def run_mutation_testing(
    repo_dir: Path,
    source_files: dict[str, str] | None = None,
    out_dir: Path | None = None,
    limits: JobLimits = DEFAULT_LIMITS,
    mutate_test_files: bool = False,
    max_mutants_per_file: int = 200,
    test_nodeids: list[str] | None = None,
) -> MutationRunSummary:
    """
    Run the complete mutation testing workflow on a repository.

    Steps:
    1. Run baseline tests on unmutated code
    2. Generate mutants from source files (AST-based)
    3. Execute each mutant in Docker sandbox
    4. Classify mutants using baseline comparison
    5. Aggregate into per-file results and overall summary

    Args:
        repo_dir: Path to the source repository.
        source_files: Optional mapping of relative path -> source code.
                      If None, all .py files in repo_dir (excluding tests)
                      are read and used.
        out_dir: Directory for test runner output (defaults to repo_dir/.mutation_out).
        limits: Resource and execution limits.
        mutate_test_files: Whether to also generate mutants in test files.
        max_mutants_per_file: Cap on mutants per source file.
        test_nodeids: Optional subset of test nodeids to run per mutant.

    Returns:
        MutationRunSummary with per-file breakdown and aggregate metrics.
    """
    repo_dir = repo_dir.resolve()
    out_dir = out_dir or (repo_dir / ".mutation_out")
    out_dir.mkdir(parents=True, exist_ok=True)

    # ── Step 1: Baseline test execution ──
    baseline = _baseline_test_results(repo_dir, out_dir, limits)
    baseline_executed = bool(getattr(baseline, "executed", False))
    baseline_passing = _passing_nodeids(baseline) if baseline_executed else set()

    baseline_passed_count = getattr(baseline, "passed", 0)
    baseline_failed_count = getattr(baseline, "failed", 0)
    baseline_total = getattr(baseline, "total", 0)

    # ── Step 2: Gather source files ──
    if source_files is None:
        source_files = {}
        for py_file in sorted(repo_dir.rglob("*.py")):
            rel = py_file.relative_to(repo_dir)
            rel_str = str(rel)
            # Skip test files unless explicitly opted in
            is_test = rel_str.startswith("test_") or rel_str.endswith("_test.py") or "/test" in rel_str or "/tests/" in rel_str
            if is_test and not mutate_test_files:
                continue
            try:
                source_files[rel_str] = py_file.read_text(encoding="utf-8")
            except Exception:
                continue  # Skip unreadable files

    # ── Step 3: Generate mutants ──
    engine = MutationEngine(mutate_test_files=mutate_test_files, max_mutants_per_file=max_mutants_per_file)
    all_mutants: dict[str, list[Mutant]] = {}
    for path, code in source_files.items():
        is_test = path.startswith("test_") or path.endswith("_test.py") or "/test" in path or "/tests/" in path
        mutants = engine.generate_mutants(path, code, is_test_file=is_test)
        if mutants:
            all_mutants[path] = mutants

    # ── Step 4: Execute mutants in sandbox ──
    by_file: dict[str, MutationResult] = {}
    total_killed = 0
    total_survived = 0
    total_timeout = 0
    total_error = 0
    total_invalid = 0
    total_mutants = 0

    if all_mutants:
        # Flatten all mutants with their source file for sandbox execution
        # We execute per-file to keep sandbox overhead manageable
        for source_file, mutants in all_mutants.items():
            file_mutant_records: list[MutantRecord] = []
            for mutant in mutants:
                sandbox = MutantSandbox(repo_dir=repo_dir, limits=limits)
                try:
                    record = sandbox.execute_mutant(mutant, test_nodeids=test_nodeids)
                    # Re-classify with baseline comparison
                    record = _classify_mutant_with_baseline(
                        mutant, record, baseline_passing, baseline_executed,
                    )
                    file_mutant_records.append(record)
                finally:
                    sandbox.cleanup_all()

            # Build per-file result
            killed = sum(1 for r in file_mutant_records if r.outcome == MutantOutcome.KILLED)
            survived = sum(1 for r in file_mutant_records if r.outcome == MutantOutcome.SURVIVED)
            timeout = sum(1 for r in file_mutant_records if r.outcome == MutantOutcome.TIMEOUT)
            error = sum(1 for r in file_mutant_records if r.outcome == MutantOutcome.ERROR)
            invalid = sum(1 for r in file_mutant_records if r.outcome == MutantOutcome.INVALID)

            total = len(file_mutant_records)
            score = (killed / (killed + survived) * 100.0) if (killed + survived) > 0 else 0.0

            file_result = MutationResult(
                source_file=source_file,
                mutants=file_mutant_records,
                total_mutants=total,
                killed_count=killed,
                survived_count=survived,
                timeout_count=timeout,
                error_count=error,
                invalid_count=invalid,
                mutation_score=round(score, 2),
                execution_mode="docker" if baseline_executed else "disabled",
                tests_executed=baseline_executed,
                total_tests=baseline_total,
                passed_tests=baseline_passed_count,
                failed_tests=baseline_failed_count,
            )
            by_file[source_file] = file_result

            total_mutants += total
            total_killed += killed
            total_survived += survived
            total_timeout += timeout
            total_error += error
            total_invalid += invalid

    # ── Step 5: Aggregate summary ──
    overall_score = (total_killed / (total_killed + total_survived) * 100.0) if (total_killed + total_survived) > 0 else 0.0

    return MutationRunSummary(
        total_mutants=total_mutants,
        killed_count=total_killed,
        survived_count=total_survived,
        timeout_count=total_timeout,
        error_count=total_error,
        invalid_count=total_invalid,
        mutation_score=round(overall_score, 2),
        files_analyzed=len(by_file),
        execution_mode="docker" if baseline_executed else "disabled",
        by_file=by_file,
    )


def run_mutation_testing_from_files(
    repo_dir: Path,
    files: dict[str, str],
    out_dir: Path | None = None,
    limits: JobLimits = DEFAULT_LIMITS,
    mutate_test_files: bool = False,
    max_mutants_per_file: int = 200,
    test_nodeids: list[str] | None = None,
) -> MutationRunSummary:
    """
    Convenience wrapper that accepts a dict of source path -> source code
    instead of reading from disk. Useful for testing and in-memory workflows.
    """
    return run_mutation_testing(
        repo_dir=repo_dir,
        source_files=files,
        out_dir=out_dir,
        limits=limits,
        mutate_test_files=mutate_test_files,
        max_mutants_per_file=max_mutants_per_file,
        test_nodeids=test_nodeids,
    )
