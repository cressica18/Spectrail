#include <gtest/gtest.h>
#include "../include/order_service.h"
#include <vector>

using namespace orders;

TEST(OrderServiceTest, CreateOrderWithItems) {
    OrderService service;
    std::vector<OrderItem> items;
    items.push_back(OrderItem(10.0, 2));
    Order order = service.createOrder(items);
    EXPECT_EQ(order.getTotal(), 20.0);
    EXPECT_EQ(order.getStatus(), "created");
}

TEST(OrderServiceTest, CreateOrderFailsWithEmptyItems) {
    OrderService service;
    std::vector<OrderItem> items;
    EXPECT_THROW(service.createOrder(items), std::invalid_argument);
}

TEST(OrderServiceTest, ValidateOrder) {
    OrderService service;
    std::vector<OrderItem> items;
    items.push_back(OrderItem(1.0, 1));
    Order order = service.createOrder(items);
    EXPECT_TRUE(service.validateOrder(&order));
    EXPECT_FALSE(service.validateOrder(nullptr));
}

TEST(OrderServiceTest, ApplyDiscount) {
    OrderService service;
    std::vector<OrderItem> items;
    items.push_back(OrderItem(100.0, 1));
    Order order = service.createOrder(items);
    Order discounted = service.applyDiscount(order, 10);
    EXPECT_EQ(discounted.getTotal(), 90.0);
}
