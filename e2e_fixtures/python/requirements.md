# Order Service Requirements

## REQ-001 Order Creation
The system shall create an order from a list of items and compute the total
as the sum of price * quantity for each item. The order status shall be
"created".

- C1: create_order returns an order with total equal to sum(price * qty).
- C2: create_order sets status to "created".
- C3: create_order raises ValueError when the item list is empty.

## REQ-002 Order Validation
The system shall validate that an order has a non-empty item list.

- C4: validate_order returns True for an order with items.
- C5: validate_order returns False for None.

## REQ-003 Discount Application (unverified)
The system shall apply a percentage discount to an order total.

- C6: applyDiscount reduces the total by the given percentage.
- C7: applyDiscount raises ValueError when percent is outside [0, 100].
