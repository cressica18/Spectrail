import hashlib
import os

def hash_password(password: str, salt: bytes | None = None) -> tuple[bytes, str]:
    salt = salt or os.urandom(16)
    digest = hashlib.sha256(salt + password.encode()).hexdigest()
    return salt, digest

def verify_password(password: str, salt: bytes, expected_hash: str) -> bool:
    _, digest = hash_password(password, salt=salt)
    return digest == expected_hash
