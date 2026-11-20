class TokenStore:
    def __init__(self):
        self.revoked_tokens: set[str] = set()
        self.families: dict[str, list[str]] = {}

    def is_revoked(self, token_id: str) -> bool:
        return token_id in self.revoked_tokens

    def revoke(self, token_id: str) -> None:
        self.revoked_tokens.add(token_id)

    def bind_device_fingerprint(self, token_id: str, fp: str) -> bool:
        return True
