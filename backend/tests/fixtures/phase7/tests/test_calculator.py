"""
backend/tests/fixtures/phase7/tests/test_calculator.py
=======================================================
Tests for the phase 7 calculator fixture.

Designed so that some mutants are killed (tests catch the mutation)
and some survive (tests don't cover the mutation).
"""

import sys
from pathlib import Path

# Ensure the fixture package is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calculator import (  # noqa: E402
    add,
    subtract,
    multiply,
    divide,
    modulo,
    is_equal,
    is_not_equal,
    is_less_than,
    is_less_or_equal,
    is_greater_than,
    is_greater_or_equal,
    is_positive_and_even,
    is_positive_or_even,
    negate,
    abs_value,
    is_flag_enabled,
    boundary_check,
)


def test_add():
    assert add(2, 3) == 5
    assert add(-1, 1) == 0


def test_subtract():
    assert subtract(5, 3) == 2
    assert subtract(3, 5) == -2


def test_multiply():
    assert multiply(2, 3) == 6
    assert multiply(-2, 3) == -6


def test_divide():
    assert divide(6, 3) == 2.0
    assert divide(5, 2) == 2.5


def test_modulo():
    assert modulo(7, 3) == 1
    assert modulo(10, 5) == 0


def test_is_equal():
    assert is_equal(2, 2) is True
    assert is_equal(2, 3) is False


def test_is_not_equal():
    assert is_not_equal(2, 3) is True
    assert is_not_equal(2, 2) is False


def test_is_less_than():
    assert is_less_than(2, 3) is True
    assert is_less_than(3, 2) is False


def test_is_less_or_equal():
    assert is_less_or_equal(2, 3) is True
    assert is_less_or_equal(3, 3) is True
    assert is_less_or_equal(4, 3) is False


def test_is_greater_than():
    assert is_greater_than(3, 2) is True
    assert is_greater_than(2, 3) is False


def test_is_greater_or_equal():
    assert is_greater_or_equal(3, 2) is True
    assert is_greater_or_equal(3, 3) is True
    assert is_greater_or_equal(2, 3) is False


def test_is_positive_and_even():
    assert is_positive_and_even(2) is True
    assert is_positive_and_even(3) is False
    assert is_positive_and_even(-2) is False
    assert is_positive_and_even(0) is False


def test_is_positive_or_even():
    assert is_positive_or_even(2) is True
    assert is_positive_or_even(-3) is False  # -3 is not >0 and not even
    assert is_positive_or_even(-2) is True   # -2 is even
    assert is_positive_or_even(0) is True    # 0 is even


def test_negate():
    assert negate(5) == -5
    assert negate(-3) == 3


def test_abs_value():
    assert abs_value(5) == 5
    assert abs_value(-5) == 5


def test_is_flag_enabled():
    assert is_flag_enabled(True) is True
    assert is_flag_enabled(False) is False


def test_boundary_check_zero():
    assert boundary_check(0) == 0


def test_boundary_check_one():
    assert boundary_check(1) == 1


def test_boundary_check_other():
    assert boundary_check(5) == 10
