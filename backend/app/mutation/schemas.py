"""
backend/app/mutation/schemas.py
================================
Pydantic v2 schemas for Phase 7 Mutation Testing subsystem.

Models cover:
- MutationOperator: enumeration of supported AST mutation operators
- Mutant: a single generated mutation (location, operator, original/mutated code)
- MutantRecord: mutant plus execution classification and kill evidence
- MutationResult: per-mutant execution outcome (Killed/Survived/Timeout/Error/Invalid)
- MutationRunSummary: aggregate metrics for a mutation testing run
"""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class MutationOperator(str, Enum):
    """Deterministic AST mutation operators supported by the engine.

    Each operator maps a Python AST node type to a mutated counterpart.
    Mutations are applied at expression granularity only — never to
    statements, imports, or control-flow structure — to keep mutants
    syntactically valid and behaviorally localized.
    """

    # Arithmetic operators
    ARITH_ADD_TO_SUB = "arith_add_to_sub"          # a + b -> a - b
    ARITH_SUB_TO_ADD = "arith_sub_to_add"          # a - b -> a + b
    ARITH_MUL_TO_DIV = "arith_mul_to_div"          # a * b -> a / b
    ARITH_DIV_TO_MUL = "arith_div_to_mul"          # a / b -> a * b
    ARITH_MOD_TO_MUL = "arith_mod_to_mul"          # a % b -> a * b

    # Comparison operators
    CMP_EQ_TO_NE = "cmp_eq_to_ne"                  # a == b -> a != b
    CMP_NE_TO_EQ = "cmp_ne_to_eq"                  # a != b -> a == b
    CMP_LT_TO_LE = "cmp_lt_to_le"                  # a < b -> a <= b
    CMP_LE_TO_LT = "cmp_le_to_lt"                  # a <= b -> a < b
    CMP_GT_TO_GE = "cmp_gt_to_ge"                  # a > b -> a >= b
    CMP_GE_TO_GT = "cmp_ge_to_gt"                  # a >= b -> a > b

    # Boolean operators
    BOOL_AND_TO_OR = "bool_and_to_or"              # a and b -> a or b
    BOOL_OR_TO_AND = "bool_or_to_and"              # a or b -> a and b

    # Unary operators
    UNARY_NOT_ADD = "unary_not_add"                # x -> not x (boolean context)
    UNARY_NEG_TO_POS = "unary_neg_to_pos"          # -x -> +x
    UNARY_POS_TO_NEG = "unary_pos_to_neg"          # +x -> -x

    # Boundary / constant mutations
    CONST_ZERO_TO_ONE = "const_zero_to_one"        # literal 0 -> 1
    CONST_ONE_TO_ZERO = "const_one_to_zero"        # literal 1 -> 0
    CONST_TRUE_TO_FALSE = "const_true_to_false"    # True -> False
    CONST_FALSE_TO_TRUE = "const_false_to_true"    # False -> True


class MutantOutcome(str, Enum):
    """Classification of a mutant after sandboxed test execution."""

    KILLED = "killed"          # At least one test failed on the mutant
    SURVIVED = "survived"      # All tests passed on the mutant
    TIMEOUT = "timeout"        # Test execution timed out on this mutant
    ERROR = "error"            # Mutant caused collection/runtime error (not a test failure)
    INVALID = "invalid"        # Mutant produced invalid/syntactically broken code


class Mutant(BaseModel):
    """A single generated mutation in source code.

    Identifies the exact AST node that was mutated, the operator applied,
    and the original vs. mutated source text. No execution state here —
    purely a static description of the mutation.
    """

    id: str = Field(..., description="Stable deterministic mutant ID (e.g. M:app.py::3:42)")
    source_file: str = Field(..., description="Relative path to the mutated source file")
    start_line: int = Field(..., ge=1, description="1-based starting line of mutated expression")
    end_line: int = Field(..., ge=1, description="1-based ending line of mutated expression")
    col_offset: int = Field(..., ge=0, description="Column offset of mutated expression start")
    end_col_offset: int = Field(..., ge=0, description="Column offset of mutated expression end")
    operator: MutationOperator = Field(..., description="Mutation operator applied")
    original_code: str = Field(..., description="Original source text of the mutated expression")
    mutated_code: str = Field(..., description="Mutated source text of the expression")
    node_type: str = Field(..., description="AST node type that was mutated (e.g. BinOp, Compare)")
    enclosing_symbol: str | None = Field(default=None, description="Qualified name of enclosing function/class, if any")
    is_test_file: bool = Field(default=False, description="True when the mutated file is a test file")


class MutantRecord(BaseModel):
    """A mutant with its execution classification and kill evidence."""

    mutant: Mutant = Field(..., description="The static mutant definition")
    outcome: MutantOutcome = Field(..., description="Execution classification of this mutant")
    killing_tests: list[str] = Field(default_factory=list, description="Test nodeids that killed this mutant")
    failing_test_nodeids: list[str] = Field(default_factory=list, description="All failing test nodeids on this mutant")
    duration: float | None = Field(default=None, description="Execution duration for this mutant, in seconds")
    error_code: str | None = Field(default=None, description="Structured error code (for ERROR/INVALID/Timeout)")
    raw_error: str | None = Field(default=None, description="Sanitized error message, never secrets")


class MutationResult(BaseModel):
    """Complete mutation testing result for one source file or module."""

    source_file: str = Field(..., description="Relative path of the analyzed source file")
    mutants: list[MutantRecord] = Field(default_factory=list, description="All generated and executed mutants")
    total_mutants: int = Field(default=0, description="Total number of mutants generated")
    killed_count: int = Field(default=0, description="Number of mutants classified as Killed")
    survived_count: int = Field(default=0, description="Number of mutants classified as Survived")
    timeout_count: int = Field(default=0, description="Number of mutants classified as Timeout")
    error_count: int = Field(default=0, description="Number of mutants classified as Error")
    invalid_count: int = Field(default=0, description="Number of mutants classified as Invalid")
    mutation_score: float = Field(default=0.0, ge=0.0, le=100.0, description="Mutation score = killed / (killed + survived) * 100")
    execution_mode: str = Field(default="disabled", description="Sandbox execution mode used")
    tests_executed: bool = Field(default=False, description="Whether the test suite actually ran")
    total_tests: int = Field(default=0, description="Total tests in the suite")
    passed_tests: int = Field(default=0, description="Passed tests on baseline (unmutated) code")
    failed_tests: int = Field(default=0, description="Failed tests on baseline (unmutated) code")


class MutationRunSummary(BaseModel):
    """Aggregate mutation testing summary across all analyzed source files."""

    total_mutants: int = Field(default=0, description="Total mutants generated across all files")
    killed_count: int = Field(default=0, description="Total killed mutants")
    survived_count: int = Field(default=0, description="Total survived mutants")
    timeout_count: int = Field(default=0, description="Total timeout mutants")
    error_count: int = Field(default=0, description="Total error mutants")
    invalid_count: int = Field(default=0, description="Total invalid mutants")
    mutation_score: float = Field(default=0.0, ge=0.0, le=100.0, description="Overall mutation score percentage")
    files_analyzed: int = Field(default=0, description="Number of source files analyzed")
    execution_mode: str = Field(default="disabled", description="Sandbox execution mode used")
    by_file: dict[str, MutationResult] = Field(default_factory=dict, description="Per-file mutation results")
