from dataclasses import FrozenInstanceError
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from typing import cast
from uuid import UUID

import pytest

from urbansim.finance import (
    Account,
    AccountCategory,
    AccountingError,
    EntrySide,
    JournalEntry,
    JournalTransaction,
    Ledger,
    TransactionStatus,
)


EFFECTIVE_AT = datetime(2026, 1, 1, tzinfo=timezone.utc)


def account(identifier: int, category: AccountCategory, name: str) -> Account:
    return Account(UUID(int=identifier), name, category)


def transaction(
    identifier: int,
    entries: list[JournalEntry],
    effective_at: datetime = EFFECTIVE_AT,
) -> JournalTransaction:
    return JournalTransaction(
        transaction_id=UUID(int=identifier),
        description="test transaction",
        entries=entries,
        effective_at=effective_at,
    )


def test_pending_entries_do_not_affect_balances_and_failed_post_is_atomic() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    ledger = Ledger([cash, income])
    pending = transaction(
        10,
        [JournalEntry(cash.account_id, EntrySide.DEBIT, 500)],
    )
    ledger.stage(pending)

    assert ledger.balance_paise(cash.account_id) == 0
    assert dict(ledger.balances_paise()) == {cash.account_id: 0, income.account_id: 0}
    with pytest.raises(AccountingError, match="at least two entries"):
        ledger.post(pending.transaction_id)

    assert ledger.balance_paise(cash.account_id) == 0
    assert ledger.pending_transactions == (pending,)
    assert ledger.posted_transactions == ()


def test_posting_derives_balances_using_each_accounts_normal_side() -> None:
    accounts = [
        account(1, AccountCategory.ASSET, "Cash"),
        account(2, AccountCategory.LIABILITY, "Payable"),
        account(3, AccountCategory.EQUITY, "Capital"),
        account(4, AccountCategory.INCOME, "Sales"),
        account(5, AccountCategory.EXPENSE, "Rent"),
    ]
    ledger = Ledger(accounts)
    entries = [
        JournalEntry(accounts[0].account_id, EntrySide.DEBIT, 150),
        JournalEntry(accounts[4].account_id, EntrySide.DEBIT, 50),
        JournalEntry(accounts[1].account_id, EntrySide.CREDIT, 30),
        JournalEntry(accounts[2].account_id, EntrySide.CREDIT, 20),
        JournalEntry(accounts[3].account_id, EntrySide.CREDIT, 150),
    ]
    pending = transaction(10, entries)
    ledger.stage(pending)
    posted = ledger.post(pending.transaction_id)

    assert posted.status is TransactionStatus.POSTED
    assert [ledger.balance_paise(item.account_id) for item in accounts] == [
        150,
        30,
        20,
        150,
        50,
    ]
    assert posted.debits_paise == posted.credits_paise
    assert dict(ledger.balances_paise()) == {
        item.account_id: ledger.balance_paise(item.account_id) for item in accounts
    }
    ledger.assert_invariants()


def test_posted_journals_and_entries_are_immutable() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    ledger = Ledger([cash, income])
    pending = transaction(
        10,
        [
            JournalEntry(cash.account_id, EntrySide.DEBIT, 100),
            JournalEntry(income.account_id, EntrySide.CREDIT, 100),
        ],
    )
    ledger.stage(pending)
    posted = ledger.post(pending.transaction_id)

    with pytest.raises(FrozenInstanceError):
        setattr(posted, "description", "edited")
    with pytest.raises(FrozenInstanceError):
        setattr(posted.entries[0], "amount_paise", 1)


def test_reversal_is_a_new_posted_transaction_and_restores_balances() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    ledger = Ledger([cash, income])
    original = transaction(
        10,
        [
            JournalEntry(cash.account_id, EntrySide.DEBIT, 250),
            JournalEntry(income.account_id, EntrySide.CREDIT, 250),
        ],
    )
    ledger.stage(original)
    ledger.post(original.transaction_id)
    original_entries = ledger.posted_transactions[0].entries

    reversal = ledger.reverse(
        transaction_id=original.transaction_id,
        reversal_id=UUID(int=11),
        effective_at=EFFECTIVE_AT,
    )

    assert reversal.status is TransactionStatus.POSTED
    assert reversal.reversal_of == original.transaction_id
    assert reversal.entries[0].side is EntrySide.CREDIT
    assert reversal.entries[1].side is EntrySide.DEBIT
    assert ledger.balance_paise(cash.account_id) == 0
    assert ledger.balance_paise(income.account_id) == 0
    assert ledger.posted_transactions[0].entries == original_entries
    ledger.assert_invariants()

    with pytest.raises(AccountingError, match="already has a reversal"):
        ledger.reverse(original.transaction_id, UUID(int=12), EFFECTIVE_AT)


def test_unbalanced_post_remains_pending_without_partial_balances() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    ledger = Ledger([cash, income])
    pending = transaction(
        10,
        [
            JournalEntry(cash.account_id, EntrySide.DEBIT, 100),
            JournalEntry(income.account_id, EntrySide.CREDIT, 99),
        ],
    )
    ledger.stage(pending)

    with pytest.raises(AccountingError, match="debits must equal credits"):
        ledger.post(pending.transaction_id)

    assert ledger.balance_paise(cash.account_id) == 0
    assert ledger.balance_paise(income.account_id) == 0
    assert ledger.pending_transactions == (pending,)


def test_non_integer_and_zero_posted_amounts_are_rejected() -> None:
    account_id = UUID(int=1)
    with pytest.raises(TypeError):
        JournalEntry(account_id, EntrySide.DEBIT, cast(int, 1.5))
    with pytest.raises(ValueError):
        JournalEntry(account_id, EntrySide.DEBIT, 0)


def test_transaction_rejects_naive_effective_date() -> None:
    with pytest.raises(ValueError, match="include a timezone"):
        transaction(10, [], datetime(2026, 1, 1))


def test_transaction_accepts_non_utc_aware_effective_date() -> None:
    offset = timezone(timedelta(hours=5, minutes=30))
    result = transaction(10, [], datetime(2026, 1, 1, tzinfo=offset))

    assert result.effective_at.utcoffset() == timedelta(hours=5, minutes=30)


def test_duplicate_account_id_is_rejected() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")

    with pytest.raises(AccountingError, match="already exists"):
        Ledger([cash, cash])


def test_duplicate_transaction_id_is_rejected() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    ledger = Ledger([cash, income])
    pending = transaction(
        10,
        [
            JournalEntry(cash.account_id, EntrySide.DEBIT, 100),
            JournalEntry(income.account_id, EntrySide.CREDIT, 100),
        ],
    )
    ledger.stage(pending)

    with pytest.raises(AccountingError, match="already exists"):
        ledger.stage(pending)


def test_staging_rejects_unknown_accounts_without_mutation() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    ledger = Ledger([cash])
    pending = transaction(
        10,
        [JournalEntry(UUID(int=99), EntrySide.DEBIT, 100)],
    )

    with pytest.raises(AccountingError, match="unknown account"):
        ledger.stage(pending)

    assert ledger.transactions == ()


def test_accounts_are_restricted_to_inr_paise_in_this_increment() -> None:
    with pytest.raises(ValueError, match="supports INR"):
        Account(UUID(int=1), "Foreign currency", AccountCategory.ASSET, currency="USD")


def test_negative_balance_requires_an_authorised_overdraft() -> None:
    cash = Account(UUID(int=1), "Cash", AccountCategory.ASSET)
    expense = account(2, AccountCategory.EXPENSE, "Rent")
    ledger = Ledger([cash, expense])
    pending = transaction(
        10,
        [
            JournalEntry(expense.account_id, EntrySide.DEBIT, 100),
            JournalEntry(cash.account_id, EntrySide.CREDIT, 100),
        ],
    )
    ledger.stage(pending)

    with pytest.raises(AccountingError, match="authorised overdraft"):
        ledger.post(pending.transaction_id)

    assert ledger.balance_paise(cash.account_id) == 0
    assert ledger.balance_paise(expense.account_id) == 0
    assert ledger.pending_transactions == (pending,)


def test_authorised_overdraft_limit_allows_a_bounded_negative_balance() -> None:
    cash = Account(
        UUID(int=1),
        "Cash",
        AccountCategory.ASSET,
        overdraft_limit_paise=100,
    )
    expense = account(2, AccountCategory.EXPENSE, "Rent")
    ledger = Ledger([cash, expense])
    pending = transaction(
        10,
        [
            JournalEntry(expense.account_id, EntrySide.DEBIT, 100),
            JournalEntry(cash.account_id, EntrySide.CREDIT, 100),
        ],
    )
    ledger.stage(pending)

    ledger.post(pending.transaction_id)

    assert ledger.balance_paise(cash.account_id) == -100
    ledger.assert_invariants()


def test_overdraft_one_paise_beyond_limit_is_rejected_atomically() -> None:
    cash = Account(
        UUID(int=1),
        "Cash",
        AccountCategory.ASSET,
        overdraft_limit_paise=100,
    )
    expense = account(2, AccountCategory.EXPENSE, "Rent")
    ledger = Ledger([cash, expense])
    pending = transaction(
        10,
        [
            JournalEntry(expense.account_id, EntrySide.DEBIT, 101),
            JournalEntry(cash.account_id, EntrySide.CREDIT, 101),
        ],
    )
    ledger.stage(pending)

    with pytest.raises(AccountingError, match="authorised overdraft"):
        ledger.post(pending.transaction_id)

    assert ledger.balance_paise(cash.account_id) == 0
    assert ledger.balance_paise(expense.account_id) == 0
    assert ledger.pending_transactions == (pending,)


def test_failed_reversal_does_not_change_original_posted_journal() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    expense = account(3, AccountCategory.EXPENSE, "Rent")
    ledger = Ledger([cash, income, expense])
    original = transaction(
        10,
        [
            JournalEntry(cash.account_id, EntrySide.DEBIT, 100),
            JournalEntry(income.account_id, EntrySide.CREDIT, 100),
        ],
    )
    spending = transaction(
        11,
        [
            JournalEntry(expense.account_id, EntrySide.DEBIT, 100),
            JournalEntry(cash.account_id, EntrySide.CREDIT, 100),
        ],
    )
    ledger.stage(original)
    ledger.post(original.transaction_id)
    ledger.stage(spending)
    ledger.post(spending.transaction_id)
    posted_before = ledger.posted_transactions
    balances_before = ledger.balances_paise()

    with pytest.raises(AccountingError, match="authorised overdraft"):
        ledger.reverse(original.transaction_id, UUID(int=12), EFFECTIVE_AT)

    assert ledger.posted_transactions == posted_before
    assert ledger.balances_paise() == balances_before
    assert ledger.posted_transactions[0].entries == original.entries


def test_concurrent_duplicate_posting_changes_balance_only_once() -> None:
    cash = account(1, AccountCategory.ASSET, "Cash")
    income = account(2, AccountCategory.INCOME, "Income")
    ledger = Ledger([cash, income])
    pending = transaction(
        10,
        [
            JournalEntry(cash.account_id, EntrySide.DEBIT, 100),
            JournalEntry(income.account_id, EntrySide.CREDIT, 100),
        ],
    )
    ledger.stage(pending)
    barrier = Barrier(2)

    def attempt_post() -> bool:
        barrier.wait()
        try:
            ledger.post(pending.transaction_id)
        except AccountingError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt_post(), range(2)))

    assert results.count(True) == 1
    assert results.count(False) == 1
    assert ledger.balance_paise(cash.account_id) == 100
    assert ledger.balance_paise(income.account_id) == 100
