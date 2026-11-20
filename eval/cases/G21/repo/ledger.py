class GeneralLedger:
    def __init__(self):
        self.transactions: list[dict] = []
        self.locked_periods: set[str] = set()

    def post_transaction(self, tx_id: str, lines: list[dict]) -> tuple[int, dict]:
        total_debit = sum(l.get("debit", 0.0) for l in lines)
        total_credit = sum(l.get("credit", 0.0) for l in lines)
        if round(total_debit, 2) != round(total_credit, 2):
            return 422, {"error": "Unbalanced entry"}
        tx = {"id": tx_id, "lines": lines, "debit": total_debit, "credit": total_credit}
        self.transactions.append(tx)
        return 201, tx

    def delete_transaction(self, tx_id: str) -> tuple[int, dict]:
        return 403, {"error": "Transactions are immutable"}

    def verify_balance(self) -> bool:
        # Defect: floating point cents rounding discrepancy
        total_d = sum(t["debit"] for t in self.transactions)
        total_c = sum(t["credit"] for t in self.transactions)
        diff = abs(total_d - total_c)
        return diff == 0.0

    def lock_fiscal_period(self, period: str) -> bool:
        self.locked_periods.add(period)
        return True
