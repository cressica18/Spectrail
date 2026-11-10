package com.example;

import java.util.Arrays;
import java.util.Collections;
import org.junit.Test;
import static org.junit.Assert.*;

public class OrderServiceTest {
    private OrderService service = new OrderService();
    
    @Test
    public void testCreateOrderWithItems() {
        OrderItem item = new OrderItem(10, 2);
        Order order = service.createOrder(Arrays.asList(item));
        assertEquals(20.0, order.getTotal(), 0.001);
        assertEquals("created", order.getStatus());
    }
    
    @Test
    public void testCreateOrderFailsWithEmptyItems() {
        try {
            service.createOrder(Collections.emptyList());
            fail("Should have thrown exception");
        } catch (IllegalArgumentException e) {
            assertEquals("No items", e.getMessage());
        }
    }
    
    @Test
    public void testValidateOrder() {
        OrderItem item = new OrderItem(1, 1);
        Order order = service.createOrder(Arrays.asList(item));
        assertTrue(service.validateOrder(order));
        assertFalse(service.validateOrder(null));
    }
    
    @Test
    public void testApplyDiscount() {
        OrderItem item = new OrderItem(100, 1);
        Order order = service.createOrder(Arrays.asList(item));
        Order discounted = service.applyDiscount(order, 10);
        assertEquals(90.0, discounted.getTotal(), 0.001);
    }
}
