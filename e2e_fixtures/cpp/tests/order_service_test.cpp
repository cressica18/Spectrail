#include <gtest/gtest.h>
#include "../include/order_service.h"
#include <vector>

using namespace orders;

TEST(OrderServiceTest, CreateOrderTotal) {
    OrderService service;
    std::vector<OrderItem> items;
    items.push_back(OrderItem(10.0, 2));
    items.push_back(OrderItem(5.0, 3));
    Order order = service.createOrder(items);
    EXPECT_EQ(order.getTotal(), 35.0);
    EXPECT_EQ(order.getStatus(), "created");
}

TEST(OrderServiceTest, CreateOrderEmptyThrows) {
    OrderService service;
    std::vector<OrderItem> items;
    EXPECT_THROW(service.createOrder(items), std::invalid_argument);
}

TEST(OrderServiceTest, ValidateOrderWithItems) {
    OrderService service;
    std::vector<OrderItem> items;
    items.push_back(OrderItem(1.0, 1));
    Order order = service.createOrder(items);
    EXPECT_TRUE(service.validateOrder(&order));
    EXPECT_FALSE(service.validateOrder(nullptr));
}
