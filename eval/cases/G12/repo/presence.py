import time

class PresenceTracker:
    def __init__(self):
        self.presence: dict[str, dict] = {}

    def update_presence(self, user_id: str) -> dict:
        self.presence[user_id] = {"status": "online", "last_seen": time.time()}
        return self.presence[user_id]
