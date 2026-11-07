"""
backend/tests/fixtures/phase7/calculator.py
============================================
Simple calculator module with mutatable expressions:
- Arithmetic: +, -, *, /, %
- Comparisons: ==, !=, <, <=, >, >=
- Booleans: and, or
- Constants: 0, 1, True, False
"""


def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def multiply(a, b):
    return a * b


def divide(a, b):
    return a / b


def modulo(a, b):
    return a % b


def is_equal(a, b):
    return a == b


def is_not_equal(a, b):
    return a != b


def is_less_than(a, b):
    return a < b


def is_less_or_equal(a, b):
    return a <= b


def is_greater_than(a, b):
    return a > b


def is_greater_or_equal(a, b):
    return a >= b


def is_positive_and_even(n):
    return n > 0 and n % 2 == 0


def is_positive_or_even(n):
    return n > 0 or n % 2 == 0


def negate(value):
    return -value


def abs_value(value):
    return -value if value < 0 else value


def is_flag_enabled(flag):
    return flag is True


def boundary_check(x):
    if x == 0:
        return 0
    if x == 1:
        return 1
    return x * 2
