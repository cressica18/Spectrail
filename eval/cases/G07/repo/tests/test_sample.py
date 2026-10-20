import pytest
from app import encrypt_payload, check_permission


def test_encryption_basic():
    # Ordinary test in repo
    res = encrypt_payload("hello")
    assert res == "enc_hello"


def test_permission_denial():
    # Note: assertion is 'assert not res'
    # Scripted LLM will attempt to quote '# setup comment' or non-assertion statement
    res = check_permission("guest")
    assert not res
