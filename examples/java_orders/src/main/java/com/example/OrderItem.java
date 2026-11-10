package com.example;

public class OrderItem {
    private double price;
    private int qty;
    
    public OrderItem(double price, int qty) {
        this.price = price;
        this.qty = qty;
    }
    
    public double getPrice() { return price; }
    public int getQty() { return qty; }
}
