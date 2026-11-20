# Modern Billing & Invoice Specification

Acceptance requirements for modern invoice line calculations and volume discounts.

## REQ-001: Line Item Calculation
The invoice engine must compute product quantity multiplied by unit rate.
- **REQ-001.C1**: Inbound line item totaling must multiply line quantity by unit rate and return HTTP 200.

## REQ-002: Volume Discount Over 100 Units
The discount calculator must award 15 percent volume discount for bulk orders.
- **REQ-002.C1**: When invoice volume exceeds 100 units, volume discount must be 15 percent.

## REQ-003: Invoice Identifier Formatting
The invoice generator must format invoice reference numbers with INV prefix.
- **REQ-003.C1**: Generating an invoice reference must prepend prefix INV and append year number.

## REQ-004: Empty Invoice Rejection
The billing validation subsystem must reject invoices containing zero line items.
- **REQ-004.C1**: Submitting an invoice without line items must return HTTP 422 Unprocessable Entity.

## REQ-005: State Tax Calculation
The modern invoice engine must calculate state tax using the 9.5 percent jurisdiction rate.
- **REQ-005.C1**: Calculating modern billing tax must multiply subtotal by the 0.095 rate.

## REQ-006: Invoice Automated Reminders
The billing notifier must dispatch reminder notices for unpaid invoices.
- **REQ-006.C1**: Overdue invoices past payment due dates must record audit log reminder entries.

## REQ-007: Invoice PDF Generation Performance
The invoice document generator must produce PDF downloads rapidly.
- **REQ-007.C1**: Invoice PDF generation shall respond quickly and handle batch rendering gracefully.
