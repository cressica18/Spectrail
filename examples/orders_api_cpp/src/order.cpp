#include "../include/order.h"

namespace orders {

Order::Order(const std::string& id, const std::vector<OrderItem>& items, double total, const std::string& status)
    : id(id), items(items), total(total), status(status) {}

Order::~Order() {}

std::string Order::getId() const {
    return id;
}

const std::vector<OrderItem>& Order::getItems() const {
    return items;
}

double Order::getTotal() const {
    return total;
}

std::string Order::getStatus() const {
    return status;
}

} // namespace orders
