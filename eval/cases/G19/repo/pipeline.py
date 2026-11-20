from schema import validate_record

def process_batch(records: list[dict]) -> tuple[int, dict]:
    valid = []
    quarantine = []
    for r in records:
        status, _ = validate_record(r)
        if status != 200:
            quarantine.append(r)
        # Defect: forgets to check for negative quantity
        else:
            valid.append(r)
    return 200, {"valid": valid, "quarantine": quarantine}
