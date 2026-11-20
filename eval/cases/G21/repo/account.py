class Account:
    def __init__(self, account_id: str, name: str):
        self.account_id = account_id
        self.name = name
        self.debits: float = 0.0
        self.credits: float = 0.0

    def get_balance(self) -> tuple[int, float]:
        return 200, round(self.debits - self.credits, 2)
