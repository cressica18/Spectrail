package com.example;

import java.util.Arrays;
import java.util.Collections;
import org.junit.Test;
import static org.junit.Assert.*;

public class OrderServiceTest {
    private final OrderService service = new OrderService();

    @Test
    public void testCreateOrderTotal() {
        OrderItem item = new OrderItem(10, 2);
        Order order = service.createOrder(Arrays.asList(item));
        assertEquals(20.0, order.getTotal(), 0.001);
        assertEquals("created", order.getStatus());
    }

    @Test
    public void testCreateOrderEmptyThrows() {
        try {
            service.createOrder(Collections.emptyList());
            fail("Should have thrown");
        } catch (IllegalArgumentException e) {
            assertEquals("No items", e.getMessage());
        }
    }

    @Test
    public void testValidateOrderWithItems() {
        OrderItem item = new OrderItem(1, 1);
        Order order = service.createOrder(Arrays.asList(item));
        assertTrue(service.validateOrder(order));
    }

    @Test
    public void testValidateOrderNullIsFalse() {
        assertFalse(service.validateOrder(null));
    }
}
