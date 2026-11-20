from email_channel import EmailChannel

class NotificationDispatcher:
    def __init__(self, channels: list):
        self.channels = channels
        self.backup_email = EmailChannel()

    def broadcast(self, recipient: str, message: str) -> tuple[int, list]:
        results = [ch.send(recipient, message) for ch in self.channels]
        return 200, results

    def send_with_fallback(self, channel, recipient: str, message: str) -> tuple[int, dict]:
        # Defect: on channel failure, immediately returns 500 error instead of falling back to email
        return 500, {"error": "Channel failed"}

    def record_read_receipt(self, message_id: str) -> bool:
        return True
