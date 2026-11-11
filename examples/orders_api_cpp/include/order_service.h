#ifndef ORDER_SERVICE_H
#define ORDER_SERVICE_H

#include "order.h"
#include <vector>
#include <string>

namespace orders {
    
class OrderService {
public:
    OrderService();
    virtual ~OrderService();
    
    Order createOrder(const std::vector<OrderItem>& items);
    bool validateOrder(const Order* order) const;
    Order applyDiscount(const Order& order, int percent);
    
    template<typename T>
    T calculateTotal(const std::vector<T>& items);
    
private:
    std::string serviceId;
};

} // namespace orders

#endif // ORDER_SERVICE_H
