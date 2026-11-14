# Order Service Requirements (Java)

## REQ-001 Order Creation
The system shall create an order from a list of items and compute the total
as the sum of price * quantity for each item. The order status shall be
"created".

- C1: createOrder returns an order with total equal to sum(price * qty).
- C2: createOrder sets status to "created".
- C3: createOrder throws IllegalArgumentException when the item list is empty.

## REQ-002 Order Validation
The system shall validate that an order has a non-empty item list.

- C4: validateOrder returns true for an order with items.
- C5: validateOrder returns false for null.

## REQ-003 Discount Application (unverified)
The system shall apply a percentage discount to an order total.

- C6: applyDiscount reduces the total by the given percentage.
- C7: applyDiscount throws IllegalArgumentException when percent is outside [0, 100].
