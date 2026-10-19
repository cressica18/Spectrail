# Orders API Specification

This document defines the acceptance requirements for the Orders API service.

## REQ-001: Order Creation
The system must allow clients to create new orders with valid item details.
- **REQ-001.C1**: POST `/orders` with a non-empty item name, positive quantity, and positive unit price must create an order with status `created` and return HTTP 201 Created.
- **REQ-001.C2**: The response must include `total_price` calculated accurately as `quantity * unit_price`.

## REQ-002: Unpaid Order Shipping Rejection
The system must ensure that only paid orders can be shipped.
- **REQ-002.C1**: POST `/orders/{order_id}/ship` for an unpaid order must be rejected with HTTP 400 Bad Request and detail `Order must be paid before shipping`.

## REQ-003: Quantity Validation
The system must validate order quantities upon creation.
- **REQ-003.C1**: POST `/orders` with quantity less than or equal to 0 must be rejected with HTTP 422 Unprocessable Entity.

## REQ-004: Missing Order Handling
The system must handle queries for non-existent orders cleanly.
- **REQ-004.C1**: GET `/orders/{order_id}` with an unknown `order_id` must return HTTP 404 Not Found with detail `Order not found`.

## REQ-005: Shipping Audit Logging
The system must maintain an audit trail for fulfillment events.
- **REQ-005.C1**: When an order is shipped, an audit log record must be stored with event `order_shipped` and the associated `order_id`.

## REQ-006: System Responsiveness
The system must maintain performance and handle loads gracefully.
- **REQ-006.C1**: The service should respond quickly and handle concurrent requests gracefully under peak conditions.
