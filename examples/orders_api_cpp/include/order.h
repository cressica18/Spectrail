#ifndef ORDER_H
#define ORDER_H

#include "order_item.h"
#include <vector>
#include <string>

namespace orders {

class Order {
public:
    Order(const std::string& id, const std::vector<OrderItem>& items, double total, const std::string& status);
    virtual ~Order();
    
    std::string getId() const;
    const std::vector<OrderItem>& getItems() const;
    double getTotal() const;
    std::string getStatus() const;
    
private:
    std::string id;
    std::vector<OrderItem> items;
    double total;
    std::string status;
};

} // namespace orders

#endif // ORDER_H
