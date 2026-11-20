from datetime import datetime, timezone

def parse_timestamp(iso_str: str) -> tuple[int, int]:
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return 200, int(dt.timestamp())

def normalize_currency(dollar_val: float) -> int:
    return int(round(dollar_val * 100))
