from base import NotificationChannel

class EmailChannel(NotificationChannel):
    def send(self, recipient: str, message: str) -> tuple[int, dict]:
        return 200, {"channel": "email", "to": recipient, "delivered": True}
