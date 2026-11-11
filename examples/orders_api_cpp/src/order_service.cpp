#include "../include/order_service.h"
#include <stdexcept>

namespace orders {

OrderService::OrderService() : serviceId("svc-1") {}
OrderService::~OrderService() {}

Order OrderService::createOrder(const std::vector<OrderItem>& items) {
    if (items.empty()) {
        throw std::invalid_argument("No items");
    }
    double total = 0;
    for (const auto& item : items) {
        total += item.getPrice() * item.getQty();
    }
    if (total < 0) {
        throw std::invalid_argument("Invalid total");
    }
    return Order("ord-1", items, total, "created");
}

bool OrderService::validateOrder(const Order* order) const {
    if (order == nullptr) return false;
    if (order->getItems().empty()) return false;
    return true;
}

Order OrderService::applyDiscount(const Order& order, int percent) {
    if (percent < 0 || percent > 100) {
        throw std::invalid_argument("Invalid discount");
    }
    double discountAmount = order.getTotal() * (percent / 100.0);
    return Order(order.getId(), order.getItems(), order.getTotal() - discountAmount, order.getStatus());
}

template<typename T>
T OrderService::calculateTotal(const std::vector<T>& items) {
    T total = 0;
    for (const auto& item : items) {
        total += item.getPrice() * item.getQty();
    }
    return total;
}

} // namespace orders
