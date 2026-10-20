"""
app.py for G03 weak_tests fixture
"""

USERS_DB = {}
INVENTORY = {"items": 100}
ORDERS = {}


def generate_token(user_id: str) -> dict:
    return {"token": f"signed_token_for_{user_id}", "user_id": user_id}


def health_check() -> dict:
    return {"status": "ok", "status_code": 200}


def register_user(data: dict) -> dict:
    user_id = data.get("username", "user1")
    USERS_DB[user_id] = data
    return {"status": "created", "status_code": 201, "user_id": user_id}


def calculate_tax(subtotal: float) -> float:
    return subtotal * 0.10


def generate_mfa_key(user_id: str) -> str:
    return f"mfa_secret_{user_id}"


def generate_backup_codes(user_id: str) -> list[str]:
    return [f"code-{i}" for i in range(5)]


def cancel_order(order_id: str) -> dict:
    ORDERS[order_id] = "cancelled"
    INVENTORY["items"] += 1
    return {"status": "cancelled", "released": True}


def fulfill_order(order_id: str) -> dict:
    # Defect: does not check if order is cancelled; fulfills anyway!
    ORDERS[order_id] = "fulfilled"
    return {"status": "fulfilled", "status_code": 200}
