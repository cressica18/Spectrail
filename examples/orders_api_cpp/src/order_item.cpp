#include "../include/order_item.h"

namespace orders {

OrderItem::OrderItem(double price, int qty) : price(price), qty(qty) {}

double OrderItem::getPrice() const {
    return price;
}

int OrderItem::getQty() const {
    return qty;
}

} // namespace orders
