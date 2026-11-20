import time
import pytest
from store import TokenStore
from service import OAuthService

def test_issue_token_pair_success():
    store = TokenStore()
    svc = OAuthService(store)
    status, res = svc.issue_tokens("alice")
    assert status == 200
    assert "access_token" in res

def test_refresh_token_rotation():
    store = TokenStore()
    svc = OAuthService(store)
    status, res = svc.issue_tokens("bob")
    old_ref = res["refresh_token"]
    status2, res2 = svc.refresh_tokens(old_ref)
    assert status2 == 200
    assert store.is_revoked(old_ref) is True

def test_revoked_token_in_store():
    store = TokenStore()
    store.revoke("bad_tok")
    assert store.is_revoked("bad_tok") is True

def test_expired_refresh_token_fails():
    store = TokenStore()
    svc = OAuthService(store)
    svc.token_expiry["exp_tok"] = time.time() - 100
    status, res = svc.refresh_tokens("exp_tok")
    assert status == 401

def test_reused_refresh_token_revokes_sibling_token():
    store = TokenStore()
    svc = OAuthService(store)
    _, res = svc.issue_tokens("charlie")
    ref = res["refresh_token"]
    acc = res["access_token"]
    store.revoke(ref)
    svc.refresh_tokens(ref)
    assert store.is_revoked(acc) is True
