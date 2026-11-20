class SlidingWindow:
    def __init__(self):
        self.tiers: dict[str, int] = {"basic": 60, "enterprise": 600}

    def set_tier_quota(self, tier: str, rpm: int) -> bool:
        self.tiers[tier] = rpm
        return True
