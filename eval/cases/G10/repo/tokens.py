import time

FAILED_ATTEMPTS: dict[str, int] = {}

def verify_token(token: str) -> dict | None:
    if not token or not token.startswith("tok_"):
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    user_id, role, exp_str = parts[0].removeprefix("tok_"), parts[1], parts[2]
    try:
        exp_time = float(exp_str)
        if time.time() > exp_time:
            return None
    except ValueError:
        return None
    return {"user_id": user_id, "role": role, "exp": exp_time}

def record_failed_attempt(username: str) -> bool:
    count = FAILED_ATTEMPTS.get(username, 0) + 1
    FAILED_ATTEMPTS[username] = count
    return count >= 5
