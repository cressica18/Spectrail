"""Service layer combining calc, calculator, and assertion helpers."""

from .calc import add
from .calculator import Calculator
from .asserts import assert_equal


def total_price(items, tax_rate):
    subtotal = 0
    for price in items:
        subtotal += price  # augmented assignment
    tax = subtotal * tax_rate
    total = subtotal + tax  # variable propagated into the return
    return total


def apply_discount(price, discount):
    if discount > 0:
        final = price - discount
    else:
        final = price
    return final


def process_order(order_id, amount):
    calc = Calculator()
    result = calc.add(amount, 0)  # self. attribute dispatch -> Calculator.add
    assert_equal(result, amount)  # call to custom assertion helper
    return result


def compute_total_with_nested(items):
    def _helper(values):
        return add(values[0], values[1])  # nested function: its own call edge

    return _helper(items) + total_price(items, 0.0)


def caller_uses_later():
    return later_defined()  # forward reference


def later_defined():
    return 42
