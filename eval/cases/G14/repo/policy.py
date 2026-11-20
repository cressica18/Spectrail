import re

COMMON_LIST = {"password123", "qwerty123456", "admin1234567"}

def check_pwned_passwords(password: str) -> bool:
    return password.lower() in COMMON_LIST

def validate_password_complexity(password: str) -> tuple[bool, str]:
    if len(password) < 12:
        return False, "Password must be at least 12 characters"
    has_upper = bool(re.search(r"[A-Z]", password))
    has_lower = bool(re.search(r"[a-z]", password))
    has_digit = bool(re.search(r"\d", password))
    has_symbol = bool(re.search(r"[!@#$%^&*(),.?':{}|<>]", password))
    if not (has_upper and has_lower and has_digit and has_symbol):
        return False, "Must contain uppercase, lowercase, digit, and symbol"
    if check_pwned_passwords(password):
        return False, "Password is too common"
    return True, "Valid"

def send_breach_alert(user_email: str) -> bool:
    return True
