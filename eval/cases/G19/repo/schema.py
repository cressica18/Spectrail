REQUIRED_FIELDS = {"name", "email"}

def validate_record(record: dict) -> tuple[int, dict]:
    missing = REQUIRED_FIELDS - set(record.keys())
    if missing:
        return 422, {"error": f"Missing: {missing}"}
    return 200, {"valid": True}

def detect_header_drift(headers: list[str]) -> bool:
    return True
