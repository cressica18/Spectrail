ACCOUNTS: dict[str, str] = {"acc_001": "active", "acc_002": "canceled"}

def cancel_subscription(acc_id: str) -> tuple[int, dict]:
    ACCOUNTS[acc_id] = "canceled"
    return 200, {"account_id": acc_id, "status": "canceled"}

def reactivate_subscription(acc_id: str, days_since_cancel: int) -> tuple[int, dict]:
    if days_since_cancel <= 30:
        ACCOUNTS[acc_id] = "active"
        return 200, {"account_id": acc_id, "status": "active"}
    return 400, {"error": "Grace period expired"}
