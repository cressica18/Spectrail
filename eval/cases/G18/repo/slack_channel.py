from base import NotificationChannel

class SlackChannel(NotificationChannel):
    def send(self, recipient: str, message: str) -> tuple[int, dict]:
        blocks = [{"type": "section", "text": message}]
        return 200, {"channel": "slack", "blocks": blocks}
