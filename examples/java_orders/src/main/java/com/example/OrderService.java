package com.example;

import java.util.List;

public class OrderService {
    public Order createOrder(List<OrderItem> items) {
        if (items == null || items.isEmpty()) {
            throw new IllegalArgumentException("No items");
        }
        double total = 0;
        for (OrderItem item : items) {
            total += item.getPrice() * item.getQty();
        }
        if (total < 0) {
            throw new IllegalArgumentException("Invalid total");
        }
        return new Order("ord-1", items, total, "created");
    }
    
    public boolean validateOrder(Order order) {
        if (order == null) return false;
        if (order.getItems() == null || order.getItems().isEmpty()) return false;
        return true;
    }
    
    public Order applyDiscount(Order order, int percent) {
        if (percent < 0 || percent > 100) {
            throw new IllegalArgumentException("Invalid discount");
        }
        double discountAmount = order.getTotal() * (percent / 100.0);
        return new Order(order.getId(), order.getItems(), order.getTotal() - discountAmount, order.getStatus());
    }
}
