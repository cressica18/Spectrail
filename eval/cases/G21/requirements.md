# Double-Entry General Ledger Specification

Acceptance requirements for journal entries, balance verification, and accounting immutability.

## REQ-001: Balanced Journal Entry Posting
The general ledger must post balanced journal transactions where debits equal credits.
- **REQ-001.C1**: Inbound journal entry where debits equal credits must record transaction and return HTTP 201 Created.

## REQ-002: Unbalanced Transaction Rejection
The accounting controller must reject unbalanced journal entries.
- **REQ-002.C1**: Submitting unbalanced journal entries must be rejected with HTTP 422 Unprocessable Entity.

## REQ-003: Account Balance Calculation
The account balance calculator must sum debit and credit movements.
- **REQ-003.C1**: Querying account balance must calculate net debits minus credits and return HTTP 200.

## REQ-004: Posted Entry Immutability
The ledger database must prevent modification or deletion of posted entries.
- **REQ-004.C1**: Attempting to delete a posted transaction must return HTTP 403 Forbidden.

## REQ-005: Multi-Currency Rounding Balance
The currency conversion engine must maintain zero ledger imbalance on converted entries.
- **REQ-005.C1**: Multi-currency converted entries must preserve ledger balance verify_balance true.

## REQ-006: Fiscal Quarter Close Lock
The accounting auditor must lock periods upon fiscal close.
- **REQ-006.C1**: Fiscal quarter close executions must record audit log confirmations of period lock.

## REQ-007: High-Frequency Audit Trail
The financial audit trail must log ledger changes rapidly.
- **REQ-007.C1**: The financial audit trail shall respond quickly and record transactions seamlessly.
