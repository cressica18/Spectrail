#ifndef ORDER_ITEM_H
#define ORDER_ITEM_H

namespace orders {

class OrderItem {
public:
    OrderItem(double price, int qty);
    double getPrice() const;
    int getQty() const;
    
private:
    double price;
    int qty;
};

} // namespace orders

#endif // ORDER_ITEM_H
