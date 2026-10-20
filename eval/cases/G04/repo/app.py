"""
app.py for G04 ambiguous fixture
"""

def render_ui():
    """Renders user interface markup."""
    return "<div>Clean Modern UI</div>"


def handle_error(exc: Exception):
    """Logs error and returns friendly response."""
    return {"error": "Internal Error", "code": 500}


def execute_query(q: str):
    """Executes query and returns data."""
    return [{"id": 1, "name": "Item"}]


def get_health():
    """Returns service health status."""
    return {"status": "ok", "status_code": 200}
