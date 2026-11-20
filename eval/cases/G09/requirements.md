# Shopping Cart & Tiered Discounts Specification

Acceptance requirements for the e-commerce shopping cart and discount pricing engine.

## REQ-001: Subtotal Calculation
The shopping cart must calculate the total price of all items before discounts.
- **REQ-001.C1**: Calculating subtotal for multiple cart items must sum the product of item quantity and unit price.

## REQ-002: Tiered Subtotal Discount
The discount engine must apply volume discounts based on cart subtotal thresholds.
- **REQ-002.C1**: When cart subtotal exceeds 100.0, a 10 percent tiered discount rate must be applied.

## REQ-003: Compound Coupon Stacking
The pricing engine must stack valid promotional coupon codes with tiered discounts up to a cap.
- **REQ-003.C1**: When coupon code SAVE15 is applied to a tiered cart, total discount percentage must be capped at 30 percent.

## REQ-004: Empty Cart Pricing
The system must safely calculate pricing for empty shopping carts.
- **REQ-004.C1**: An empty cart must produce a subtotal of 0.0 and final price of 0.0.

## REQ-005: Luxury Item Tax Surcharge
The system must assess a 10 percent luxury surcharge on high-value items exceeding 750.0.
- **REQ-005.C1**: Luxury items exceeding 750.0 unit price must incur a 10 percent luxury tax surcharge.

## REQ-006: Free Shipping Coupon
The system must waive delivery shipping fee when promotional code FREESHIP is supplied.
- **REQ-006.C1**: Applying promo code FREESHIP must reduce shipping cost to 0.0 on qualified orders.

## REQ-007: Checkout Responsiveness
The checkout calculation process must meet performance expectations.
- **REQ-007.C1**: The shopping cart checkout calculation must respond quickly and handle concurrent shoppers gracefully.
