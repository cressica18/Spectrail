from base import NotificationChannel

class SMSChannel(NotificationChannel):
    def send(self, recipient: str, message: str) -> tuple[int, dict]:
        truncated = message[:160]
        return 200, {"channel": "sms", "to": recipient, "body": truncated}
