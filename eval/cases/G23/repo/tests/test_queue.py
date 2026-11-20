import pytest
from backoff import calculate_exponential_backoff
from queue_mgr import TaskQueue

def test_priority_task_ordering():
    q = TaskQueue()
    q.push_task("normal_job", priority=10)
    q.push_task("urgent_job", priority=1)
    status, tid = q.pop_task()
    assert status == 200
    assert tid == "urgent_job"

def test_exponential_backoff_attempt_three():
    delay = calculate_exponential_backoff(3, base=1.0)
    assert delay == 8.0

def test_max_retries_moves_to_dlq():
    q = TaskQueue()
    q.handle_failure("task_42")
    q.handle_failure("task_42")
    state = q.handle_failure("task_42")
    assert state == "dlq"
    assert "task_42" in q.dlq

def test_successful_task_completed():
    q = TaskQueue()
    status, res = q.complete_task("task_99")
    assert status == 200
    assert res["status"] == "completed"

def test_randomized_jitter_in_backoff():
    # Attempt 3: base is 8.0; with jitter it must not equal exactly 8.0
    delay = calculate_exponential_backoff(3, base=1.0)
    assert delay != 8.0
