import { OrderService } from '../src/OrderService';

describe('OrderService', () => {
  let service: OrderService;
  beforeEach(() => {
    service = new OrderService();
  });

  test('create order with items', () => {
    const items = [{ price: 10, qty: 2 }];
    const order = service.createOrder(items);
    expect(order.total).toBe(20);
    expect(order.status).toBe('created');
  });

  test('create order fails with empty items', () => {
    expect(() => service.createOrder([])).toThrow('No items');
  });

  test('validate order', () => {
    const order = { id: '1', items: [{ price: 1, qty: 1 }], total: 1, status: 'created' };
    expect(service.validateOrder(order)).toBe(true);
    expect(service.validateOrder(null)).toBe(false);
  });

  test('apply discount', () => {
    const order = { id: '1', items: [], total: 100, status: 'created' };
    const discounted = service.applyDiscount(order, 10);
    expect(discounted.total).toBe(90);
  });
});
