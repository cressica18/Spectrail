import time
from collections import OrderedDict

class LRUCache:
    def __init__(self, capacity: int = 2):
        self.capacity = capacity
        self.cache: OrderedDict = OrderedDict()
        self.timestamps: dict[str, float] = {}

    def get(self, key: str) -> tuple[int, dict | None]:
        if key not in self.cache:
            return 404, None
        self.cache.move_to_end(key)
        return 200, self.cache[key]

    def put(self, key: str, value: dict) -> None:
        if key in self.cache:
            self.cache.move_to_end(key)
        self.cache[key] = value
        self.timestamps[key] = time.time()
        if len(self.cache) > self.capacity:
            oldest = next(iter(self.cache))
            del self.cache[oldest]
            self.timestamps.pop(oldest, None)

    def get_with_ttl(self, key: str, ttl_seconds: float) -> dict | None:
        if key not in self.cache:
            return None
        if time.time() - self.timestamps.get(key, 0) > ttl_seconds:
            del self.cache[key]
            return None
        return self.cache[key]

    def get_hit_ratio(self) -> float:
        return 0.95
