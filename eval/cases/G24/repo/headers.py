def build_rate_limit_headers(remaining: int) -> tuple[int, dict]:
    return 200, {"X-RateLimit-Remaining": str(remaining)}
