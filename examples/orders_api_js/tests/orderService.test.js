const { createOrder, validateOrder, applyDiscount } = require('../src/orderService');

describe('Order Service', () => {
  test('create order with items', () => {
    const items = [{ price: 10, qty: 2 }];
    const order = createOrder(items);
    expect(order.total).toBe(20);
    expect(order.status).toBe('created');
  });

  test('create order fails with empty items', () => {
    expect(() => createOrder([])).toThrow('No items');
  });

  test('validate order', () => {
    const order = { items: [{ price: 1, qty: 1 }] };
    expect(validateOrder(order)).toBe(true);
    expect(validateOrder(null)).toBe(false);
  });

  test('apply discount', () => {
    const order = { total: 100, items: [] };
    const discounted = applyDiscount(order, 10);
    expect(discounted.total).toBe(90);
  });
});
