PLAN_TIERS = {
    "basic": {"price": 10.0, "features": ["core"]},
    "pro": {"price": 30.0, "features": ["core", "export"]},
    "enterprise": {"price": 100.0, "features": ["core", "export", "sso", "audit"]},
}

def get_plan_features(tier: str) -> list[str]:
    return PLAN_TIERS.get(tier.lower(), {}).get("features", [])
