# Data Pipeline & Ingestion Specification

Acceptance requirements for batch data validation, timestamp parsing, and record quarantine.

## REQ-001: Mandatory Field Validation
The record schema validator must reject records missing required name and email keys.
- **REQ-001.C1**: Inbound payload missing mandatory fields must return HTTP 422 Unprocessable Entity.

## REQ-002: ISO Timestamp Normalization
The timestamp normalizer must parse ISO 8601 datetimes to UTC unix epoch seconds.
- **REQ-002.C1**: Parsing valid ISO 8601 timestamp must return integer epoch timestamp and return HTTP 200.

## REQ-003: Currency Cent Normalization
The currency parser must normalize decimal dollar strings into integer cents.
- **REQ-003.C1**: Parsing dollar amounts like 49.95 must return 4995 integer cents.

## REQ-004: Invalid Record Quarantine
The pipeline batch processor must quarantine invalid rows without failing clean records.
- **REQ-004.C1**: Processing batches with invalid entries must route bad rows to quarantine and return HTTP 200.

## REQ-005: Negative Quantity Rejection
The batch validator must reject line items with negative quantities.
- **REQ-005.C1**: When an ingested record contains a negative quantity, quarantine count must be 1.

## REQ-006: Schema Drift Detection
The schema manager must detect newly introduced unrecognized columns.
- **REQ-006.C1**: Inbound CSV records with unknown columns must record audit log warnings.

## REQ-007: Pipeline Ingestion Throughput
The ingestion transformer must process high-volume files efficiently.
- **REQ-007.C1**: The data pipeline shall process records seamlessly and perform robustly on dirty inputs.
