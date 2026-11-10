export interface OrderItem {
  price: number;
  qty: number;
}

export interface Order {
  id: string;
  items: OrderItem[];
  total: number;
  status: string;
  discount?: number;
}

export class OrderService {
  createOrder(items: OrderItem[]): Order {
    if (!items || items.length === 0) {
      throw new Error("No items");
    }
    let total = 0;
    for (let i = 0; i < items.length; i++) {
      total += items[i].price * items[i].qty;
    }
    if (total < 0) {
      throw new Error("Invalid total");
    }
    return { id: "ord-1", items: items, total: total, status: "created" };
  }

  validateOrder(order: Order | null): boolean {
    if (!order) return false;
    if (!order.items || order.items.length === 0) return false;
    return true;
  }

  applyDiscount(order: Order, percent: number): Order {
    if (percent < 0 || percent > 100) {
      throw new Error("Invalid discount");
    }
    const discountAmount = order.total * (percent / 100);
    return { ...order, total: order.total - discountAmount, discount: percent };
  }
}
