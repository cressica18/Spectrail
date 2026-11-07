"""
backend/app/mutation/__init__.py
=================================
SpecTrail Phase 7: Mutation Testing subsystem.

Deterministic Python AST-based mutation testing that operates strictly on
source code analysis and sandboxed execution. Never modifies the verdict
engine (Verified/Failed/Unverified) — mutation testing is a separate,
complementary subsystem that measures test suite effectiveness.
"""

from __future__ import annotations

from backend.app.mutation.schemas import (
    MutationOperator,
    MutationResult,
    MutationRunSummary,
    MutantRecord,
)
from backend.app.mutation.engine import MutationEngine, Mutant, generate_mutants_for_source
from backend.app.mutation.sandbox import run_mutants_in_sandbox, MutantSandboxError, MutantSandbox
from backend.app.mutation.runner import run_mutation_testing, MutationRunnerError, run_mutation_testing_from_files

__all__ = [
    "MutationOperator",
    "MutationResult",
    "MutationRunSummary",
    "MutantRecord",
    "Mutant",
    "MutationEngine",
    "generate_mutants_for_source",
    "run_mutants_in_sandbox",
    "MutantSandbox",
    "MutantSandboxError",
    "run_mutation_testing",
    "run_mutation_testing_from_files",
    "MutationRunnerError",
]
