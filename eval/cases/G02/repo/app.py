"""
app.py for G02 exec_modes fixture
"""

def legacy_batch_operation():
    """Archive cleanup task."""
    return {"archived": True}


def sync_data(session):
    """Database sync task requiring a valid session."""
    return {"synced": True}


def calculate_metric(base, factor):
    """Calculate metric by adding base and factor. Raises TypeError if factor is wrong type."""
    return base + factor


def execute_slow():
    """Simulates a task exceeding execution time limit."""
    raise TimeoutError("Test execution exceeded 15.0s time limit")


def ping():
    """Health check ping."""
    return "pong"
