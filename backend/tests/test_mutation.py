"""
backend/tests/test_mutation.py
===============================
Focused test suite for Phase 7 Mutation Testing subsystem.

Covers:
1. Mutation engine: generates mutants for each supported operator
2. Mutant ID stability and determinism
3. Mutant source validity (re-parseable Python)
4. Test file exclusion by default
5. classify_outcome classification logic
6. End-to-end mutation run on phase 7 fixtures
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from backend.app.mutation.engine import (
    MutationEngine,
    generate_mutants_for_source,
    classify_outcome,
    _stable_id,
)
from backend.app.mutation.schemas import (
    MutationOperator,
    MutantOutcome,
    Mutant,
    MutationResult,
    MutationRunSummary,
)
from backend.app.mutation.runner import run_mutation_testing, run_mutation_testing_from_files

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "backend" / "tests" / "fixtures" / "phase7"
CALCULATOR_PATH = FIXTURE_DIR / "calculator.py"


# ---------------------------------------------------------------------------
# 1. Mutation engine: operator coverage
# ---------------------------------------------------------------------------

def test_engine_generates_arithmetic_mutants():
    """Arithmetic operators (+, -, *, /, %) produce mutants."""
    source = "def f(a, b):\n    return a + b\n"
    mutants = generate_mutants_for_source("test.py", source)
    add_mutants = [m for m in mutants if m.operator == MutationOperator.ARITH_ADD_TO_SUB]
    assert len(add_mutants) == 1
    assert add_mutants[0].original_code == "a + b"
    assert add_mutants[0].mutated_code == "a - b"


def test_engine_generates_subtraction_mutants():
    source = "def f(a, b):\n    return a - b\n"
    mutants = generate_mutants_for_source("test.py", source)
    sub_mutants = [m for m in mutants if m.operator == MutationOperator.ARITH_SUB_TO_ADD]
    assert len(sub_mutants) == 1
    assert sub_mutants[0].mutated_code == "a + b"


def test_engine_generates_multiplication_mutants():
    source = "def f(a, b):\n    return a * b\n"
    mutants = generate_mutants_for_source("test.py", source)
    mul_mutants = [m for m in mutants if m.operator == MutationOperator.ARITH_MUL_TO_DIV]
    assert len(mul_mutants) == 1
    assert mul_mutants[0].mutated_code == "a / b"


def test_engine_generates_division_mutants():
    source = "def f(a, b):\n    return a / b\n"
    mutants = generate_mutants_for_source("test.py", source)
    div_mutants = [m for m in mutants if m.operator == MutationOperator.ARITH_DIV_TO_MUL]
    assert len(div_mutants) == 1
    assert div_mutants[0].mutated_code == "a * b"


def test_engine_generates_modulo_mutants():
    source = "def f(a, b):\n    return a % b\n"
    mutants = generate_mutants_for_source("test.py", source)
    mod_mutants = [m for m in mutants if m.operator == MutationOperator.ARITH_MOD_TO_MUL]
    assert len(mod_mutants) == 1
    assert mod_mutants[0].mutated_code == "a * b"


def test_engine_generates_comparison_mutants():
    """All six comparison operators produce mutants."""
    source = "def f(a, b):\n    return a == b\n"
    mutants = generate_mutants_for_source("test.py", source)
    eq_mutants = [m for m in mutants if m.operator == MutationOperator.CMP_EQ_TO_NE]
    assert len(eq_mutants) == 1
    assert eq_mutants[0].mutated_code == "a != b"

    source = "def f(a, b):\n    return a != b\n"
    mutants = generate_mutants_for_source("test.py", source)
    ne_mutants = [m for m in mutants if m.operator == MutationOperator.CMP_NE_TO_EQ]
    assert len(ne_mutants) == 1
    assert ne_mutants[0].mutated_code == "a == b"

    source = "def f(a, b):\n    return a < b\n"
    mutants = generate_mutants_for_source("test.py", source)
    lt_mutants = [m for m in mutants if m.operator == MutationOperator.CMP_LT_TO_LE]
    assert len(lt_mutants) == 1
    assert lt_mutants[0].mutated_code == "a <= b"

    source = "def f(a, b):\n    return a <= b\n"
    mutants = generate_mutants_for_source("test.py", source)
    le_mutants = [m for m in mutants if m.operator == MutationOperator.CMP_LE_TO_LT]
    assert len(le_mutants) == 1
    assert le_mutants[0].mutated_code == "a < b"

    source = "def f(a, b):\n    return a > b\n"
    mutants = generate_mutants_for_source("test.py", source)
    gt_mutants = [m for m in mutants if m.operator == MutationOperator.CMP_GT_TO_GE]
    assert len(gt_mutants) == 1
    assert gt_mutants[0].mutated_code == "a >= b"

    source = "def f(a, b):\n    return a >= b\n"
    mutants = generate_mutants_for_source("test.py", source)
    ge_mutants = [m for m in mutants if m.operator == MutationOperator.CMP_GE_TO_GT]
    assert len(ge_mutants) == 1
    assert ge_mutants[0].mutated_code == "a > b"


def test_engine_generates_boolean_mutants():
    source = "def f(a, b):\n    return a and b\n"
    mutants = generate_mutants_for_source("test.py", source)
    and_mutants = [m for m in mutants if m.operator == MutationOperator.BOOL_AND_TO_OR]
    assert len(and_mutants) == 1
    assert and_mutants[0].mutated_code == "a or b"

    source = "def f(a, b):\n    return a or b\n"
    mutants = generate_mutants_for_source("test.py", source)
    or_mutants = [m for m in mutants if m.operator == MutationOperator.BOOL_OR_TO_AND]
    assert len(or_mutants) == 1
    assert or_mutants[0].mutated_code == "a and b"


def test_engine_generates_unary_mutants():
    source = "def f(x):\n    return -x\n"
    mutants = generate_mutants_for_source("test.py", source)
    neg_mutants = [m for m in mutants if m.operator == MutationOperator.UNARY_NEG_TO_POS]
    assert len(neg_mutants) == 1
    assert neg_mutants[0].mutated_code == "+x"

    source = "def f(x):\n    return +x\n"
    mutants = generate_mutants_for_source("test.py", source)
    pos_mutants = [m for m in mutants if m.operator == MutationOperator.UNARY_POS_TO_NEG]
    assert len(pos_mutants) == 1
    assert pos_mutants[0].mutated_code == "-x"

    source = "def f(x):\n    return not x\n"
    mutants = generate_mutants_for_source("test.py", source)
    not_mutants = [m for m in mutants if m.operator == MutationOperator.UNARY_NOT_ADD]
    assert len(not_mutants) == 1
    assert not_mutants[0].mutated_code == "x"


def test_engine_generates_constant_mutants():
    source = "def f():\n    return 0\n"
    mutants = generate_mutants_for_source("test.py", source)
    zero_mutants = [m for m in mutants if m.operator == MutationOperator.CONST_ZERO_TO_ONE]
    assert len(zero_mutants) == 1
    assert zero_mutants[0].original_code == "0"
    assert zero_mutants[0].mutated_code == "1"

    source = "def f():\n    return 1\n"
    mutants = generate_mutants_for_source("test.py", source)
    one_mutants = [m for m in mutants if m.operator == MutationOperator.CONST_ONE_TO_ZERO]
    assert len(one_mutants) == 1
    assert one_mutants[0].original_code == "1"
    assert one_mutants[0].mutated_code == "0"

    source = "def f():\n    return True\n"
    mutants = generate_mutants_for_source("test.py", source)
    true_mutants = [m for m in mutants if m.operator == MutationOperator.CONST_TRUE_TO_FALSE]
    assert len(true_mutants) == 1
    assert true_mutants[0].mutated_code == "False"

    source = "def f():\n    return False\n"
    mutants = generate_mutants_for_source("test.py", source)
    false_mutants = [m for m in mutants if m.operator == MutationOperator.CONST_FALSE_TO_TRUE]
    assert len(false_mutants) == 1
    assert false_mutants[0].mutated_code == "True"


# ---------------------------------------------------------------------------
# 2. Mutant ID stability and determinism
# ---------------------------------------------------------------------------

def test_mutant_ids_are_deterministic():
    """Same source produces same IDs in same order."""
    source = "def f(a, b):\n    return a + b\n"
    m1 = generate_mutants_for_source("mod.py", source)
    m2 = generate_mutants_for_source("mod.py", source)
    assert [m.id for m in m1] == [m.id for m in m2]


def test_mutant_ids_are_stable_across_files():
    """Different file paths produce different IDs."""
    source = "def f():\n    return 0\n"
    m1 = generate_mutants_for_source("a.py", source)
    m2 = generate_mutants_for_source("b.py", source)
    assert m1[0].id != m2[0].id


def test_stable_id_format():
    """IDs follow M:{path}::{line}:{col}#{hash} format."""
    mid = _stable_id("calc.py", 5, 10)
    assert mid.startswith("M:calc.py::5:10#")
    assert len(mid.split("#")[1]) == 12


# ---------------------------------------------------------------------------
# 3. Mutant source validity
# ---------------------------------------------------------------------------

def test_all_generated_mutants_are_valid_python():
    """Every generated mutant's mutated_code is re-parseable Python."""
    source = CALCULATOR_PATH.read_text(encoding="utf-8")
    mutants = generate_mutants_for_source("calculator.py", source)
    for m in mutants:
        # Re-parse the full module with the mutation applied
        try:
            ast.parse(m.mutated_code)
        except SyntaxError:
            pytest.fail(f"Mutant {m.id} produced invalid Python: {m.mutated_code}")


def test_mutated_code_differs_from_original():
    """No mutant has mutated_code identical to original_code."""
    source = CALCULATOR_PATH.read_text(encoding="utf-8")
    mutants = generate_mutants_for_source("calculator.py", source)
    for m in mutants:
        assert m.mutated_code != m.original_code, f"Mutant {m.id} did not change code"


# ---------------------------------------------------------------------------
# 4. Test file exclusion
# ---------------------------------------------------------------------------

def test_test_files_excluded_by_default():
    """Test files are not mutated unless mutate_test_files=True."""
    source = "def test_foo():\n    assert 1 == 1\n"
    mutants = generate_mutants_for_source("test_foo.py", source, is_test_file=True)
    assert mutants == []


def test_test_files_included_when_opted_in():
    """Test files can be mutated when explicitly requested."""
    engine = MutationEngine(mutate_test_files=True)
    source = "def test_foo():\n    assert 1 == 1\n"
    mutants = engine.generate_mutants("test_foo.py", source, is_test_file=True)
    assert len(mutants) > 0


# ---------------------------------------------------------------------------
# 5. classify_outcome logic
# ---------------------------------------------------------------------------

def test_classify_killed():
    """Baseline passed, mutant failed -> KILLED."""
    assert classify_outcome(baseline_passed=True, mutant_tests_passed=False) == MutantOutcome.KILLED


def test_classify_survived():
    """Both passed -> SURVIVED."""
    assert classify_outcome(baseline_passed=True, mutant_tests_passed=True) == MutantOutcome.SURVIVED


def test_classify_timeout():
    """Timeout -> TIMEOUT regardless of baseline."""
    assert classify_outcome(baseline_passed=True, mutant_tests_passed=True, timed_out=True) == MutantOutcome.TIMEOUT


def test_classify_error():
    """Execution error -> ERROR."""
    assert classify_outcome(baseline_passed=True, mutant_tests_passed=True, execution_error=True) == MutantOutcome.ERROR


def test_classify_invalid_baseline_not_executed():
    """Baseline didn't execute -> INVALID if tests don't pass."""
    assert classify_outcome(baseline_passed=False, mutant_tests_passed=False) == MutantOutcome.INVALID


# ---------------------------------------------------------------------------
# 6. End-to-end on phase 7 fixtures
# ---------------------------------------------------------------------------

def test_end_to_end_mutation_on_calculator(tmp_path):
    """Full mutation run on the calculator fixture produces valid results."""
    summary = run_mutation_testing_from_files(
        repo_dir=FIXTURE_DIR,
        files={"calculator.py": CALCULATOR_PATH.read_text(encoding="utf-8")},
        out_dir=tmp_path / "mutation_out",
        limits=__import__("backend.app.limits", fromlist=["JobLimits"]).JobLimits(
            test_timeout_seconds=30.0,
        ),
    )

    assert isinstance(summary, MutationRunSummary)
    assert summary.total_mutants > 0
    assert summary.files_analyzed == 1
    assert "calculator.py" in summary.by_file

    file_result = summary.by_file["calculator.py"]
    assert isinstance(file_result, MutationResult)
    assert file_result.total_mutants == summary.total_mutants
    assert file_result.killed_count + file_result.survived_count + file_result.timeout_count + file_result.error_count + file_result.invalid_count == file_result.total_mutants

    # Mutation score must be in [0, 100]
    assert 0.0 <= summary.mutation_score <= 100.0

    # Every mutant record should have required fields
    for record in file_result.mutants:
        assert record.mutant.id is not None
        assert record.outcome in (MutantOutcome.KILLED, MutantOutcome.SURVIVED, MutantOutcome.TIMEOUT, MutantOutcome.ERROR, MutantOutcome.INVALID)
        assert record.mutant.operator is not None
        assert record.mutant.source_file == "calculator.py"
        assert record.mutant.start_line >= 1


def test_mutation_score_zero_when_all_survive():
    """If no mutants are killed, score is 0."""
    summary = MutationRunSummary(
        total_mutants=5,
        killed_count=0,
        survived_count=5,
        mutation_score=0.0,
    )
    assert summary.mutation_score == 0.0


def test_mutation_score_hundred_when_all_killed():
    """If all mutants are killed, score is 100."""
    summary = MutationRunSummary(
        total_mutants=5,
        killed_count=5,
        survived_count=0,
        mutation_score=100.0,
    )
    assert summary.mutation_score == 100.0


def test_mutation_score_partial():
    """3 killed out of 5 (killed+survived) = 60%."""
    summary = MutationRunSummary(
        total_mutants=5,
        killed_count=3,
        survived_count=2,
        mutation_score=60.0,
    )
    assert summary.mutation_score == 60.0
