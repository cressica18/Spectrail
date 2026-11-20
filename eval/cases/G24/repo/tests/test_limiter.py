import pytest
from bucket import TokenBucket
from headers import build_rate_limit_headers
from middleware import rate_limit_request, CLIENT_USAGE

def test_requests_within_limit_allowed():
    CLIENT_USAGE["10.0.0.1"] = 0
    status, res = rate_limit_request("10.0.0.1", limit=5)
    assert status == 200

def test_exceeding_limit_returns_429():
    CLIENT_USAGE["10.0.0.2"] = 5
    status, res = rate_limit_request("10.0.0.2", limit=5)
    assert status == 429

def test_rate_limit_headers_present():
    status, h = build_rate_limit_headers(remaining=4)
    assert status == 200
    assert "X-RateLimit-Remaining" in h

def test_token_bucket_refills_tokens():
    b = TokenBucket(capacity=10)
    b.consume(5)
    tokens = b.refill()
    assert tokens == 10

def test_whitelist_ip_bypasses_limit():
    CLIENT_USAGE["192.168.1.1"] = 100
    status, res = rate_limit_request("192.168.1.1", limit=5)
    # Whitelisted IP must be allowed even when usage > limit
    assert status == 200
