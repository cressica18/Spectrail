# Requirements Specification: Core Security and Billing Services (G03)

## REQ-001: Token Generation Integrity
The system shall generate cryptographically signed tokens containing user claims.
- REQ-001.C1: Calling generate_token returns a structured token dictionary with claims.

## REQ-002: User Registration Endpoint
The API endpoint /api/v1/users shall register new users and return HTTP 201.
- REQ-002.C1: POST /api/v1/users creates the user record and responds with status code 201.

## REQ-003: Tax Calculation Standard
The tax calculation engine shall apply a 10% rate to subtotal amounts.
- REQ-003.C1: Calling calculate_tax with subtotal 100 returns tax amount 10.0.

## REQ-004: Multi-factor Setup Workflow
The security service shall support multi-factor authentication enrollment.
- REQ-004.C1: Generate secret MFA key for user account.
- REQ-004.C2: Deliver initial backup verification codes to user.

## REQ-005: Order Cancellation Policy
The order system shall enforce strict cancellation constraints.
- REQ-005.C1: Order cancellation successfully releases held inventory units.
- REQ-005.C2: Cancelled orders are rejected if fulfillment is subsequently attempted.
