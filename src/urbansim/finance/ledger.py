"""Immutable journal records and an in-memory, atomic INR ledger."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from threading import RLock
from itertools import islice
from types import MappingProxyType
from typing import Iterable, Mapping
from uuid import UUID


class AccountingError(ValueError):
    """Raised when a journal operation violates an accounting rule."""


class EntrySide(Enum):
    DEBIT = "debit"
    CREDIT = "credit"


class AccountCategory(Enum):
    ASSET = "asset"
    LIABILITY = "liability"
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"

    @property
    def normal_side(self) -> EntrySide:
        if self in (AccountCategory.ASSET, AccountCategory.EXPENSE):
            return EntrySide.DEBIT
        return EntrySide.CREDIT


class TransactionStatus(Enum):
    PENDING = "pending"
    POSTED = "posted"


@dataclass(frozen=True, slots=True)
class Account:
    account_id: UUID
    name: str
    category: AccountCategory
    currency: str = "INR"
    overdraft_limit_paise: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.account_id, UUID):
            raise TypeError("account_id must be a UUID")
        if not isinstance(self.name, str):
            raise TypeError("name must be a string")
        if not self.name.strip():
            raise ValueError("account name cannot be empty")
        if not isinstance(self.category, AccountCategory):
            raise TypeError("category must be an AccountCategory")
        if self.currency != "INR":
            raise ValueError("this ledger increment supports INR accounts measured in paise")
        if isinstance(self.overdraft_limit_paise, bool) or not isinstance(self.overdraft_limit_paise, int):
            raise TypeError("overdraft_limit_paise must be an integer")
        if self.overdraft_limit_paise < 0:
            raise ValueError("overdraft_limit_paise cannot be negative")

    @property
    def normal_side(self) -> EntrySide:
        return self.category.normal_side


@dataclass(frozen=True, slots=True)
class JournalEntry:
    account_id: UUID
    side: EntrySide
    amount_paise: int

    def __post_init__(self) -> None:
        if not isinstance(self.account_id, UUID):
            raise TypeError("account_id must be a UUID")
        if not isinstance(self.side, EntrySide):
            raise TypeError("side must be an EntrySide")
        if isinstance(self.amount_paise, bool) or not isinstance(self.amount_paise, int):
            raise TypeError("amount_paise must be an integer")
        if self.amount_paise <= 0:
            raise ValueError("journal entry amounts must be positive")


@dataclass(frozen=True, slots=True)
class JournalTransaction:
    transaction_id: UUID
    description: str
    entries: tuple[JournalEntry, ...]
    effective_at: datetime
    status: TransactionStatus = TransactionStatus.PENDING
    reversal_of: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.transaction_id, UUID):
            raise TypeError("transaction_id must be a UUID")
        if not isinstance(self.description, str):
            raise TypeError("description must be a string")
        if not self.description.strip():
            raise ValueError("transaction description cannot be empty")
        object.__setattr__(self, "entries", tuple(self.entries))
        if any(not isinstance(entry, JournalEntry) for entry in self.entries):
            raise TypeError("entries must contain JournalEntry values")
        if not isinstance(self.effective_at, datetime):
            raise TypeError("effective_at must be a datetime")
        if self.effective_at.tzinfo is None or self.effective_at.utcoffset() is None:
            raise ValueError("effective_at must include a timezone")
        if not isinstance(self.status, TransactionStatus):
            raise TypeError("status must be a TransactionStatus")
        if self.reversal_of is not None and not isinstance(self.reversal_of, UUID):
            raise TypeError("reversal_of must be a UUID or None")

    @property
    def debits_paise(self) -> int:
        return sum(
            entry.amount_paise
            for entry in self.entries
            if entry.side is EntrySide.DEBIT
        )

    @property
    def credits_paise(self) -> int:
        return sum(
            entry.amount_paise
            for entry in self.entries
            if entry.side is EntrySide.CREDIT
        )


class Ledger:
    """Store pending and posted records while deriving balances from postings."""

    def __init__(self, accounts: Iterable[Account] = ()) -> None:
        self._lock = RLock()
        self._accounts: dict[UUID, Account] = {}
        self._transactions: dict[UUID, JournalTransaction] = {}
        self._balances: dict[UUID, int] = {}
        for account in accounts:
            self.add_account(account)

    @property
    def accounts(self) -> Mapping[UUID, Account]:
        with self._lock:
            return MappingProxyType(self._accounts.copy())

    def get_account(self, account_id: UUID) -> Account | None:
        with self._lock:
            return self._accounts.get(account_id)

    def account_page(self, offset: int, limit: int) -> tuple[Account, ...]:
        """Return a bounded read-only slice in account registration order."""
        with self._lock:
            return tuple(islice(self._accounts.values(), offset, offset + limit))

    def posted_page(self, offset: int, limit: int, *, reversal_of: UUID | None = None,
                    account_id: UUID | None = None) -> tuple[JournalTransaction, ...]:
        """Return a bounded newest-first page without snapshotting the whole ledger."""
        with self._lock:
            match = (tx for tx in reversed(self._transactions.values())
                     if tx.status is TransactionStatus.POSTED
                     and (reversal_of is None or tx.reversal_of == reversal_of)
                     and (account_id is None or any(entry.account_id == account_id for entry in tx.entries)))
            return tuple(islice(match, offset, offset + limit))

    @property
    def transactions(self) -> tuple[JournalTransaction, ...]:
        with self._lock:
            return tuple(self._transactions.values())

    def get_transaction(self, transaction_id: UUID) -> JournalTransaction | None:
        with self._lock:
            return self._transactions.get(transaction_id)

    @property
    def posted_transactions(self) -> tuple[JournalTransaction, ...]:
        with self._lock:
            return tuple(
                transaction
                for transaction in self._transactions.values()
                if transaction.status is TransactionStatus.POSTED
            )

    @property
    def pending_transactions(self) -> tuple[JournalTransaction, ...]:
        with self._lock:
            return tuple(
                transaction
                for transaction in self._transactions.values()
                if transaction.status is TransactionStatus.PENDING
            )

    def add_account(self, account: Account) -> None:
        if not isinstance(account, Account):
            raise TypeError("account must be an Account")
        with self._lock:
            if account.account_id in self._accounts:
                raise AccountingError(f"account {account.account_id} already exists")
            self._accounts[account.account_id] = account
            self._balances[account.account_id] = 0

    def stage(self, transaction: JournalTransaction) -> None:
        """Record a pending transaction without changing any account balance."""
        if not isinstance(transaction, JournalTransaction):
            raise TypeError("transaction must be a JournalTransaction")
        with self._lock:
            if transaction.status is not TransactionStatus.PENDING:
                raise AccountingError("only pending transactions can be staged")
            if transaction.transaction_id in self._transactions:
                raise AccountingError(f"transaction {transaction.transaction_id} already exists")
            self._validate_accounts(transaction)
            self._transactions[transaction.transaction_id] = transaction

    def post(self, transaction_id: UUID) -> JournalTransaction:
        """Validate every journal leg, then publish the posted record atomically."""
        with self._lock:
            transaction = self._transactions.get(transaction_id)
            if transaction is None or transaction.status is not TransactionStatus.PENDING:
                raise AccountingError("a staged pending transaction is required for posting")
            self._validate_postable(transaction)
            posted = replace(transaction, status=TransactionStatus.POSTED)
            self._record_posted(posted)
            return posted

    def reverse(
        self,
        transaction_id: UUID,
        reversal_id: UUID,
        effective_at: datetime,
        description: str | None = None,
    ) -> JournalTransaction:
        """Post a new, linked transaction with every original side reversed."""
        with self._lock:
            original = self._transactions.get(transaction_id)
            if original is None or original.status is not TransactionStatus.POSTED:
                raise AccountingError("only a posted transaction can be reversed")
            if any(item.reversal_of == transaction_id for item in self._transactions.values()):
                raise AccountingError("the transaction already has a reversal")
            if reversal_id in self._transactions:
                raise AccountingError(f"transaction {reversal_id} already exists")

            opposite_side = {
                EntrySide.DEBIT: EntrySide.CREDIT,
                EntrySide.CREDIT: EntrySide.DEBIT,
            }
            reversal = JournalTransaction(
                transaction_id=reversal_id,
                description=description or f"Reversal of {transaction_id}",
                entries=tuple(
                    JournalEntry(
                        account_id=entry.account_id,
                        side=opposite_side[entry.side],
                        amount_paise=entry.amount_paise,
                    )
                    for entry in original.entries
                ),
                effective_at=effective_at,
                status=TransactionStatus.POSTED,
                reversal_of=transaction_id,
            )
            self._validate_postable(reversal)
            self._record_posted(reversal)
            return reversal

    def _record_posted(self, transaction: JournalTransaction) -> None:
        """Publish a validated journal and its derived balances under the Ledger lock."""
        self._transactions[transaction.transaction_id] = transaction
        for entry in transaction.entries:
            normal_side = self._accounts[entry.account_id].normal_side
            self._balances[entry.account_id] += entry.amount_paise if entry.side is normal_side else -entry.amount_paise

    def balance_paise(self, account_id: UUID) -> int:
        with self._lock:
            if account_id not in self._balances:
                raise AccountingError(f"unknown account {account_id}")
            return self._balances[account_id]

    def balances_paise(self) -> Mapping[UUID, int]:
        with self._lock:
            return MappingProxyType(self._balances.copy())

    def assert_invariants(self) -> None:
        """Raise AccountingError if any stored journal violates ledger rules."""
        with self._lock:
            reversed_ids: set[UUID] = set()
            balances = dict.fromkeys(self._accounts, 0)
            for transaction in self._transactions.values():
                self._validate_accounts(transaction)
                if transaction.status is TransactionStatus.POSTED:
                    self._validate_postable(transaction, check_account_limits=False)
                    for entry in transaction.entries:
                        normal_side = self._accounts[entry.account_id].normal_side
                        balances[entry.account_id] += entry.amount_paise if entry.side is normal_side else -entry.amount_paise
                if transaction.reversal_of is not None:
                    original = self._transactions.get(transaction.reversal_of)
                    if original is None or original.status is not TransactionStatus.POSTED:
                        raise AccountingError("a reversal must reference a posted transaction")
                    if transaction.reversal_of in reversed_ids:
                        raise AccountingError("a transaction has multiple reversals")
                    reversed_ids.add(transaction.reversal_of)
            if balances != self._balances:
                raise AccountingError("derived balances do not match posted journals")
            for account_id, balance in balances.items():
                if balance < -self._accounts[account_id].overdraft_limit_paise:
                    raise AccountingError(
                        f"account {account_id} exceeds its authorised overdraft"
                    )

    def _validate_accounts(self, transaction: JournalTransaction) -> None:
        for entry in transaction.entries:
            if entry.account_id not in self._accounts:
                raise AccountingError(f"unknown account {entry.account_id}")
            if self._accounts[entry.account_id].currency != "INR":
                raise AccountingError("all journal entries must use INR")

    def _validate_postable(
        self,
        transaction: JournalTransaction,
        *,
        check_account_limits: bool = True,
    ) -> None:
        self._validate_accounts(transaction)
        if len(transaction.entries) < 2:
            raise AccountingError("a posted transaction requires at least two entries")
        if transaction.debits_paise != transaction.credits_paise:
            raise AccountingError(
                "unbalanced transaction: debits must equal credits in integer paise"
            )
        if check_account_limits:
            changes: dict[UUID, int] = {}
            for entry in transaction.entries:
                account = self._accounts[entry.account_id]
                change = (
                    entry.amount_paise
                    if entry.side is account.normal_side
                    else -entry.amount_paise
                )
                changes[entry.account_id] = changes.get(entry.account_id, 0) + change
            for account_id, change in changes.items():
                account = self._accounts[account_id]
                if self.balance_paise(account_id) + change < -account.overdraft_limit_paise:
                    raise AccountingError(
                        f"posting would exceed the authorised overdraft for account {account_id}"
                    )
        if transaction.reversal_of is not None:
            original = self._transactions.get(transaction.reversal_of)
            if original is None or original.status is not TransactionStatus.POSTED:
                raise AccountingError("a reversal must reference a posted transaction")
            if any(
                item.transaction_id != transaction.transaction_id
                and item.reversal_of == transaction.reversal_of
                for item in self._transactions.values()
            ):
                raise AccountingError("the transaction already has a reversal")
