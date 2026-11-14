#ifndef ORDER_SERVICE_H
#define ORDER_SERVICE_H

#include "order.h"
#include <vector>
#include <string>

namespace orders {

class OrderService {
public:
    OrderService();
    ~OrderService();
    Order createOrder(const std::vector<OrderItem>& items);
    bool validateOrder(const Order* order) const;
    Order applyDiscount(const Order& order, int percent);

private:
    std::string serviceId;
};

} // namespace orders

#endif // ORDER_SERVICE_H
