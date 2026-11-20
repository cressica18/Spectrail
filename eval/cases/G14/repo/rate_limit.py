LOGIN_ATTEMPTS: dict[str, int] = {}

def record_attempt(username: str, success: bool) -> bool:
    if success:
        LOGIN_ATTEMPTS[username] = 0
        return False
    count = LOGIN_ATTEMPTS.get(username, 0) + 1
    LOGIN_ATTEMPTS[username] = count
    return count >= 5
