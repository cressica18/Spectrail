import heapq

class TaskQueue:
    def __init__(self):
        self.queue: list[tuple[int, str]] = []
        self.dlq: list[str] = []
        self.completed: list[str] = []
        self.failures: dict[str, int] = {}

    def push_task(self, task_id: str, priority: int) -> None:
        # Lower number = higher priority in heapq
        heapq.heappush(self.queue, (priority, task_id))

    def pop_task(self) -> tuple[int, str]:
        if not self.queue:
            return 404, ""
        _, tid = heapq.heappop(self.queue)
        return 200, tid

    def complete_task(self, task_id: str) -> tuple[int, dict]:
        self.completed.append(task_id)
        return 200, {"task_id": task_id, "status": "completed"}

    def handle_failure(self, task_id: str) -> str:
        count = self.failures.get(task_id, 0) + 1
        self.failures[task_id] = count
        if count >= 3:
            self.dlq.append(task_id)
            return "dlq"
        return "retry"

    def limit_concurrency(self, max_workers: int) -> bool:
        return True
