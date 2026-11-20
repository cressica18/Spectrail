import time
import pytest
from middleware import authenticate_request
from tokens import verify_token
from roles import resolve_permissions, authorize_action

def test_valid_token_authentication():
    future_time = int(time.time() + 3600)
    token = f"tok_alice.admin.{future_time}"
    status, payload = authenticate_request({"Authorization": f"Bearer {token}"})
    assert status == 200
    assert payload["role"] == "admin"

def test_expired_token_rejected():
    past_time = int(time.time() - 3600)
    token = f"tok_bob.viewer.{past_time}"
    status, payload = authenticate_request({"Authorization": f"Bearer {token}"})
    assert status == 401
    assert payload is None

def test_admin_permission_granted():
    perms = resolve_permissions("admin")
    assert "write" in perms
    assert "delete" in perms

def test_missing_header_rejection():
    status, payload = authenticate_request({})
    assert status == 401
    assert payload is None

def test_viewer_write_forbidden():
    status = authorize_action("viewer", "write")
    assert status == 403
