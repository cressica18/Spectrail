import pytest
from schema import validate_record
from cleaner import parse_timestamp, normalize_currency
from pipeline import process_batch

def test_missing_required_fields_rejected():
    status, res = validate_record({"name": "Alice"})
    assert status == 422

def test_iso8601_timestamp_parsed_to_utc():
    status, epoch = parse_timestamp("2026-01-01T00:00:00Z")
    assert status == 200
    assert epoch > 0

def test_currency_normalized_to_cents():
    cents = normalize_currency(49.95)
    assert cents == 4995

def test_invalid_records_quarantined():
    batch = [{"name": "Alice", "email": "a@test.com"}, {"name": "Bad"}]
    status, res = process_batch(batch)
    assert status == 200
    assert len(res["valid"]) == 1
    assert len(res["quarantine"]) == 1

def test_negative_quantity_quarantined():
    batch = [{"name": "Bob", "email": "b@test.com", "quantity": -5}]
    status, res = process_batch(batch)
    # Expected negative quantity to be placed in quarantine
    assert len(res["quarantine"]) == 1
