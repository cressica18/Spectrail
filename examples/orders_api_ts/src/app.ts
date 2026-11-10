import { OrderService, OrderItem } from './OrderService';

export function processOrder(items: OrderItem[]) {
  const service = new OrderService();
  const order = service.createOrder(items);
  return { success: true, order: order };
}
