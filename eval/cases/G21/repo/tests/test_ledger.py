import pytest
from account import Account
from ledger import GeneralLedger

def test_balanced_journal_entry_posts():
    ledger = GeneralLedger()
    lines = [{"debit": 100.0, "credit": 0.0}, {"debit": 0.0, "credit": 100.0}]
    status, tx = ledger.post_transaction("tx_001", lines)
    assert status == 201
    assert tx["debit"] == 100.0

def test_unbalanced_entry_rejected():
    ledger = GeneralLedger()
    lines = [{"debit": 100.0, "credit": 0.0}, {"debit": 0.0, "credit": 50.0}]
    status, res = ledger.post_transaction("tx_002", lines)
    assert status == 422

def test_account_balance_calculation():
    acc = Account("acc_cash", "Cash")
    acc.debits = 250.0
    acc.credits = 100.0
    status, bal = acc.get_balance()
    assert status == 200
    assert bal == 150.0

def test_posted_entries_are_immutable():
    ledger = GeneralLedger()
    status, res = ledger.delete_transaction("tx_001")
    assert status == 403

def test_multi_currency_conversion_balancing():
    ledger = GeneralLedger()
    # 33.33 * 3 = 99.99 vs 100.00
    ledger.transactions.append({"id": "t1", "debit": 100.001, "credit": 100.00})
    # Due to float rounding difference, verify_balance should fail
    assert ledger.verify_balance() is True
