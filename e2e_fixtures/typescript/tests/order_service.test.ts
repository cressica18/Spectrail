import { createOrder, validateOrder, applyDiscount } from "../src/order_service";

describe("Order Service", () => {
  test("create order computes total and status", () => {
    const items = [{ price: 10, qty: 2 }, { price: 5, qty: 3 }];
    const order = createOrder(items);
    expect(order.total).toBe(35);
    expect(order.status).toBe("created");
  });

  test("create order throws on empty items", () => {
    expect(() => createOrder([])).toThrow("No items");
  });

  test("validate order with items returns true", () => {
    const order = { id: "1", items: [{ price: 1, qty: 1 }], total: 1, status: "created" };
    expect(validateOrder(order)).toBe(true);
  });

  test("validate order null returns false", () => {
    expect(validateOrder(null)).toBe(false);
  });
});
