# Requirements Specification: Commerce Utilities Service (G08)

## REQ-001: Order Discount Calculation
The system shall calculate customer discounts based on promotional tier.
- REQ-001.C1: Calling apply_discount computes discounted subtotal.

## REQ-002: Customer Invoice Generation
The billing system shall format customer invoices with line items and totals.
- REQ-002.C1: Calling generate_invoice outputs formatted invoice record.

## REQ-003: Payment Gateway Callback
The gateway handler shall verify incoming webhooks from external payment providers.
- REQ-003.C1: Calling process_callback acknowledges webhook payload.
