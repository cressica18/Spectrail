"""Utility functions: recursion and augmented assignment."""


def factorial(n):
    result = 1
    while n > 1:
        result *= n
        n -= 1
    return result


def count_positive(items):
    total = 0
    for item in items:
        if item > 0:
            total += 1
    return total
