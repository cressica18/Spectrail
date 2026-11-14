package com.example;

import java.util.List;

public class Order {
    private final String id;
    private final List<OrderItem> items;
    private final double total;
    private final String status;

    public Order(String id, List<OrderItem> items, double total, String status) {
        this.id = id;
        this.items = items;
        this.total = total;
        this.status = status;
    }

    public String getId() { return id; }
    public List<OrderItem> getItems() { return items; }
    public double getTotal() { return total; }
    public String getStatus() { return status; }
}
