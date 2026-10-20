# Requirements Specification: Warehouse Dispatch and Settlement (G06)

## REQ-001: Carrier Package Dispatch
The warehouse subsystem shall dispatch packages to assigned shipping carriers.
- REQ-001.C1: Package dispatch operation transitions parcel status to carrier shipment.

## REQ-002: Invoice Settlement Confirmation
The billing subsystem shall confirm customer invoices are marked settled upon successful funds transfer.
- REQ-002.C1: Settling invoice verifies payment received flag is set to true.

## REQ-003: Dispatch Audit Trail Recording
The compliance engine shall persist an immutable audit trail entry upon package dispatch.
- REQ-003.C1: Dispatching package creates a verifiable audit record.

## REQ-004: Unsettled Dispatch Prevention
The dispatch manager shall prohibit package release if the corresponding invoice remains unsettled.
- REQ-004.C1: Dispatch request for unsettled order is rejected with status 400.
