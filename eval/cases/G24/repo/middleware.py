WHITELIST = {"192.168.1.1"}
CLIENT_USAGE: dict[str, int] = {}

def rate_limit_request(ip: str, limit: int = 5) -> tuple[int, dict]:
    # Defect: checks whitelist before stripping port/formatting or check inverted
    # Whitelisted IPs should return 200, but code below always increments and checks limit
    usage = CLIENT_USAGE.get(ip, 0) + 1
    CLIENT_USAGE[ip] = usage
    if usage > limit:
        return 429, {"error": "Too Many Requests"}
    return 200, {"status": "ok"}
