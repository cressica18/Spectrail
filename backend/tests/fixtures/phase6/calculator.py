"""Calculator class wrapping calc operations (uses self./cls. dispatch)."""

from .calc import add, subtract, multiply, divide


class Calculator:
    def add(self, a, b):
        return add(a, b)

    def subtract(self, a, b):
        return subtract(a, b)

    def multiply(self, a, b):
        return multiply(a, b)

    def divide(self, a, b):
        return divide(a, b)

    def compute(self, a, b, op):
        if op == "add":
            return self.add(a, b)
        if op == "subtract":
            return self.subtract(a, b)
        if op == "multiply":
            return self.multiply(a, b)
        if op == "divide":
            return self.divide(a, b)
        return None
