package com.example;

public class CalculatorTest {
    private Calculator calc = new Calculator();
    
    public void testAdd() {
        int result = calc.add(2, 3);
        assert result == 5;
    }
    
    public void testSubtract() {
        int result = calc.subtract(5, 3);
        assert result == 2;
    }
    
    public void testMultiply() {
        int result = calc.multiply(4, 3);
        assert result == 12;
    }
    
    public void testDivide() {
        int result = calc.divide(10, 2);
        assert result == 5;
    }
}
