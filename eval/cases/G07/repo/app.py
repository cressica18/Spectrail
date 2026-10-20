"""
app.py for G07 adversarial_llm fixture
"""

def encrypt_payload(data: str) -> str:
    return f"enc_{data}"


def check_permission(user: str) -> bool:
    # Comments and non-assertion lines to test quote rejection
    # setup comment: unauthorized users are blocked
    return user == "admin"


def process_data(raw: dict) -> dict:
    return {"normalized": True, **raw}


def export_file(filename: str) -> str:
    return f"export/{filename}"
