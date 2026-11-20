import time
from store import TokenStore

class OAuthService:
    def __init__(self, store: TokenStore):
        self.store = store
        self.token_expiry: dict[str, float] = {}

    def issue_tokens(self, user_id: str) -> tuple[int, dict]:
        acc = f"acc_{user_id}_{int(time.time())}"
        ref = f"ref_{user_id}_{int(time.time())}"
        self.token_expiry[ref] = time.time() + 86400
        self.store.families[ref] = [acc, ref]
        return 200, {"access_token": acc, "refresh_token": ref}

    def refresh_tokens(self, old_refresh: str) -> tuple[int, dict]:
        if self.store.is_revoked(old_refresh):
            # Replay attack!
            # Defect: revokes old_refresh but forgets to revoke sibling access tokens in family
            return 401, {"error": "Replay detected"}
        if time.time() > self.token_expiry.get(old_refresh, 0):
            return 401, {"error": "Expired refresh token"}
        self.store.revoke(old_refresh)
        new_acc = f"acc_rot_{int(time.time())}"
        new_ref = f"ref_rot_{int(time.time())}"
        self.token_expiry[new_ref] = time.time() + 86400
        return 200, {"access_token": new_acc, "refresh_token": new_ref}
