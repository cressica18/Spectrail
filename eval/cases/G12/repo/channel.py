class ChannelManager:
    def __init__(self):
        self.channels: dict[str, dict] = {}
        self.archive_log: list[dict] = []

    def create_channel(self, name: str, topic: str = "") -> tuple[int, dict]:
        if not name:
            return 400, {"error": "Name required"}
        cid = f"chan_{len(self.channels) + 1}"
        record = {"id": cid, "name": name, "topic": topic, "messages": []}
        self.channels[cid] = record
        return 201, record

    def archive_channel(self, channel_id: str) -> bool:
        if channel_id in self.channels:
            data = self.channels.pop(channel_id)
            self.archive_log.append(data)
            return True
        return False
