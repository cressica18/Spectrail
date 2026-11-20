# Subscription Lifecycle & Plan Policy Specification

Acceptance requirements for customer plan upgrades, downgrades, and cancellations.

## REQ-001: Prorated Upgrade Billing
The subscription billing manager must calculate prorated upgrades between plan tiers.
- **REQ-001.C1**: Upgrading from basic to pro plan mid-cycle must charge the prorated difference and return HTTP 200.

## REQ-002: Immediate Subscription Cancellation
The subscription manager must update subscription status to canceled.
- **REQ-002.C1**: Submitting a subscription cancellation request must set account status to canceled and return HTTP 200.

## REQ-003: Grace Period Reactivation
The customer account manager must permit plan reactivation within the grace window.
- **REQ-003.C1**: Reactivating within 30 days must restore active status and return HTTP 200.

## REQ-004: Downgrade Feature Revocation
The feature entitlement engine must revoke enterprise perks upon basic downgrade.
- **REQ-004.C1**: Downgrading an account plan must revoke enterprise SSO and audit log access.

## REQ-005: Cancellation Refund Proration
The billing refund calculator must calculate refund credits for canceled annual terms.
- **REQ-005.C1**: Annual plan cancellation with 6 unused months must credit half the annual fee amount.

## REQ-006: Dunning Payment Retry Schedule
The billing collector must schedule automatic card retries for past due invoices.
- **REQ-006.C1**: Inbound payment failure events must dispatch dunning reminder notifications and return HTTP 202 Accepted.

## REQ-007: User-Friendly Cancellation Experience
The cancellation survey must collect user feedback seamlessly.
- **REQ-007.C1**: The cancellation survey dialog shall present user-friendly options and handle feedback gracefully.
