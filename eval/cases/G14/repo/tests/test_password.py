import pytest
from hasher import hash_password, verify_password
from policy import validate_password_complexity, check_pwned_passwords
from rate_limit import record_attempt

def test_password_minimum_length_enforced():
    valid, msg = validate_password_complexity("Short1!")
    assert valid is False
    assert "at least 12 characters" in msg

def test_password_character_sets_required():
    valid, msg = validate_password_complexity("lowercaseonly123")
    assert valid is False
    assert "symbol" in msg

def test_common_passwords_rejected():
    assert check_pwned_passwords("password123") is True

def test_hash_and_verify_password():
    salt, digest = hash_password("SecurePassword123!")
    assert verify_password("SecurePassword123!", salt, digest) is True
    assert verify_password("WrongPassword123!", salt, digest) is False

def test_max_login_attempts_locks_account():
    username = "attacker_1"
    for _ in range(4):
        assert record_attempt(username, success=False) is False
    # 5th attempt locks
    assert record_attempt(username, success=False) is True
