class NotificationChannel:
    def send(self, recipient: str, message: str) -> tuple[int, dict]:
        raise NotImplementedError
