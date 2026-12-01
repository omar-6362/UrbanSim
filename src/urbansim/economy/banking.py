"""Configured firm banking operations over the existing Ledger boundary."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from fractions import Fraction
from typing import Callable
from uuid import UUID, uuid5

from urbansim.economy.model import (
    DomainEventRecord, EconomyState, InterestRoundingRecord, LoanContract,
    LoanInstallment, LoanStatus,
)
from urbansim.finance import EntrySide, JournalEntry, JournalTransaction, Ledger


class BankingError(ValueError):
    """A banking request violates its configured terms or account contract."""


@dataclass(frozen=True, slots=True)
class BankingConfig:
    """Explicit synthetic banking parameters; policy values have no defaults.

    Affordability is the first installment compared with the configured share
    of current firm cash and deposits less contracted monthly payroll. Lending
    must also meet the configured M1 reserve-to-deposit safeguard. Repayment
    weights are supplied per loan so this module does not assume a schedule.
    """

    firm_credit_limit_paise: int
    annual_interest_rate_basis_points: int
    maturity_months: int
    repayment_day_of_month: int
    day_count_basis: int
    affordability_share_basis_points: int
    minimum_reserve_ratio_basis_points: int
    default_after_missed_installments: int
    accrue_interest_after_default: bool
    initial_reserves_paise: int = 0
    reserve_opening_source: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "firm_credit_limit_paise", "annual_interest_rate_basis_points",
            "maturity_months", "repayment_day_of_month", "day_count_basis",
            "affordability_share_basis_points", "minimum_reserve_ratio_basis_points",
            "default_after_missed_installments", "initial_reserves_paise",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
            if value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.firm_credit_limit_paise <= 0 or self.maturity_months <= 0:
            raise ValueError("firm credit limit and maturity must be positive")
        if self.default_after_missed_installments <= 0:
            raise ValueError("default threshold must be positive")
        if self.repayment_day_of_month not in range(1, 29):
            raise ValueError("repayment day must be between 1 and 28")
        if self.day_count_basis not in (360, 365):
            raise ValueError("day_count_basis must be 360 or 365")
        if not 1 <= self.affordability_share_basis_points <= 10_000:
            raise ValueError("affordability share must be between 1 and 10000 basis points")
        if self.minimum_reserve_ratio_basis_points > 10_000:
            raise ValueError("reserve ratio cannot exceed 10000 basis points")
        if not isinstance(self.accrue_interest_after_default, bool):
            raise TypeError("accrue_interest_after_default must be a bool")
        if self.initial_reserves_paise and self.reserve_opening_source != "bank_equity":
            raise ValueError("positive opening reserves require explicit bank_equity funding")
        if self.reserve_opening_source not in (None, "bank_equity"):
            raise ValueError("reserve_opening_source must be None or 'bank_equity'")
        if not self.initial_reserves_paise and self.reserve_opening_source is not None:
            raise ValueError("a reserve opening source is only valid with positive opening reserves")


@dataclass(frozen=True, slots=True)
class BankPosition:
    reserves_paise: int
    deposit_liabilities_paise: int
    loan_assets_paise: int
    interest_receivable_paise: int
    equity_paise: int
    interest_income_paise: int
    total_assets_paise: int
    total_liabilities_and_equity_paise: int
    solvent: bool
    reserve_ratio_satisfied: bool


@dataclass(frozen=True, slots=True)
class BankingEventPlan:
    event_id: UUID
    event_type: str
    effective_at: datetime
    fingerprint: str
    prepare: Callable[[EconomyState], EconomyState]
    transaction: JournalTransaction | None
    validate: Callable[[EconomyState], str | None]


def bank_position(state: EconomyState, ledger: Ledger, config: BankingConfig) -> BankPosition:
    bank = state.bank
    if bank is None or bank.interest_receivable_account_id is None:
        raise BankingError("banking requires initialized M3 bank interest accounts")
    reserves = ledger.balance_paise(bank.reserve_asset_account_id)
    deposits = sum(ledger.balance_paise(item.bank_liability_account_id)
                   for item in state.deposit_accounts.values())
    loans = ledger.balance_paise(bank.loan_asset_account_id)
    interest_receivable = ledger.balance_paise(bank.interest_receivable_account_id)
    bank_debt = (
        ledger.balance_paise(bank.government_debt_asset_account_id)
        if bank.government_debt_asset_account_id is not None else 0
    )
    equity = ledger.balance_paise(bank.equity_account_id)
    income = ledger.balance_paise(bank.interest_income_account_id)
    if bank.government_debt_interest_income_account_id is not None:
        income += ledger.balance_paise(bank.government_debt_interest_income_account_id)
    assets = reserves + loans + interest_receivable + bank_debt
    liabilities_equity = deposits + equity + income
    return BankPosition(
        reserves, deposits, loans, interest_receivable, equity, income,
        assets, liabilities_equity, assets >= deposits,
        reserves * 10_000 >= deposits * config.minimum_reserve_ratio_basis_points,
    )


def installment_schedule(
    principal_paise: int,
    weights: tuple[int, ...],
    originated_at: datetime,
    config: BankingConfig,
) -> tuple[LoanInstallment, ...]:
    """Split integer principal by caller weights with stable largest remainders."""
    weights = tuple(weights)
    if len(weights) != config.maturity_months:
        raise BankingError("repayment weights must have one value per configured maturity month")
    if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in weights):
        raise TypeError("repayment weights must be non-negative integers")
    total_weight = sum(weights)
    if total_weight <= 0:
        raise ValueError("repayment weights must have a positive total")
    divisions = [divmod(principal_paise * value, total_weight) for value in weights]
    amounts = [base for base, _ in divisions]
    remaining = principal_paise - sum(amounts)
    for index in sorted(range(len(weights)), key=lambda i: (-divisions[i][1], i))[:remaining]:
        amounts[index] += 1

    month_index = originated_at.year * 12 + originated_at.month
    installments = []
    for offset, amount in enumerate(amounts, 1):
        year, month0 = divmod(month_index + offset - 1, 12)
        due = originated_at.replace(
            year=year, month=month0 + 1, day=config.repayment_day_of_month,
            hour=0, minute=0, second=0, microsecond=0,
        )
        installments.append(LoanInstallment(due, amount))
    return tuple(installments)


def _interest(principal: int, rate_bps: int, elapsed_days: int, basis: int) -> tuple[int, int, int]:
    numerator = principal * rate_bps * elapsed_days
    denominator = 10_000 * basis
    return round(Fraction(numerator, denominator)), numerator, denominator


def _firm_deposit(state: EconomyState, firm_id: UUID):
    return next((item for item in state.deposit_accounts.values()
                 if item.depositor.party_type.value == "firm"
                 and item.depositor.party_id == firm_id), None)


def _child_id(event_id: UUID, role: str) -> UUID:
    return uuid5(event_id, f"urbansim:banking:{role}")


def _event(event_id: UUID, kind: str, at: datetime, parties: tuple[UUID, ...],
           amount: int = 0, transaction_id: UUID | None = None) -> DomainEventRecord:
    month = at.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return DomainEventRecord(event_id, kind, month, parties, amount_paise=amount,
                             transaction_id=transaction_id)


def plan_firm_loan(
    state: EconomyState,
    ledger: Ledger,
    config: BankingConfig,
    loan_id: UUID,
    firm_id: UUID,
    principal_paise: int,
    repayment_weights: tuple[int, ...],
    originated_at: datetime,
    event_id: UUID,
    transaction_id: UUID,
    fingerprint: str,
) -> BankingEventPlan:
    """Plan a firm-only origination; commit remains the caller's event boundary."""
    firm = state.firms.get(firm_id)
    bank = state.bank
    deposit = _firm_deposit(state, firm_id)
    if firm is None:
        raise BankingError("only an existing firm can request a bank loan")
    if bank is None or bank.interest_receivable_account_id is None:
        raise BankingError("banking accounts are not initialized")
    if deposit is None or firm.loan_liability_account_id is None:
        raise BankingError("firm deposit and loan accounts are not initialized")
    if any(not isinstance(item, UUID) for item in (loan_id, firm_id, event_id, transaction_id)):
        raise TypeError("loan, firm, event, and transaction identifiers must be UUIDs")
    if isinstance(principal_paise, bool) or not isinstance(principal_paise, int) or principal_paise <= 0:
        raise ValueError("loan principal must be positive integer paise")
    if not isinstance(originated_at, datetime) or originated_at.tzinfo is None or originated_at.utcoffset() is None:
        raise ValueError("loan origination time must be timezone-aware")
    installments = installment_schedule(principal_paise, repayment_weights, originated_at, config)
    loan = LoanContract(
        loan_id, firm_id, principal_paise, principal_paise, 0, 0, 0,
        config.annual_interest_rate_basis_points, config.day_count_basis,
        installments, 0, originated_at, originated_at,
    )
    outstanding = principal_paise
    maximum_payment = 0
    last_at = originated_at
    for installment in installments:
        period_interest, _, _ = _interest(
            outstanding, config.annual_interest_rate_basis_points,
            (installment.due_at - last_at).days, config.day_count_basis,
        )
        maximum_payment = max(maximum_payment, installment.principal_paise + period_interest)
        outstanding -= installment.principal_paise
        last_at = installment.due_at
    origination_event = _event(event_id, "loan_origination", originated_at,
                               (firm_id, bank.bank_id), principal_paise, transaction_id)
    transaction = JournalTransaction(
        transaction_id, "Firm loan origination creates a bank deposit", (
            JournalEntry(bank.loan_asset_account_id, EntrySide.DEBIT, principal_paise),
            JournalEntry(deposit.bank_liability_account_id, EntrySide.CREDIT, principal_paise),
            JournalEntry(deposit.depositor_asset_account_id, EntrySide.DEBIT, principal_paise),
            JournalEntry(firm.loan_liability_account_id, EntrySide.CREDIT, principal_paise),
        ), originated_at,
    )

    def prepare(old: EconomyState) -> EconomyState:
        old.loans[loan_id] = loan
        old.events.append(origination_event)
        return old

    def validate(current: EconomyState) -> str | None:
        if loan_id in current.loans:
            return "loan ID already exists"
        debt = sum(item.principal_outstanding_paise for item in current.loans.values()
                   if item.firm_id == firm_id and item.status in (LoanStatus.ACTIVE, LoanStatus.DEFAULTED))
        if debt + principal_paise > config.firm_credit_limit_paise:
            return "firm credit limit would be exceeded"
        position = bank_position(current, ledger, config)
        deposits_after = position.deposit_liabilities_paise + principal_paise
        if position.reserves_paise * 10_000 < deposits_after * config.minimum_reserve_ratio_basis_points:
            return "configured reserve-to-deposit safeguard would be violated"
        payroll = sum(item.wage_paise_per_month for item in current.active_employments()
                      if item.firm_id == firm_id)
        available = (ledger.balance_paise(firm.cash_account_id)
                     + ledger.balance_paise(deposit.depositor_asset_account_id) - payroll)
        affordable = available * config.affordability_share_basis_points // 10_000
        if available < 0 or maximum_payment > affordable:
            return "first scheduled payment exceeds configured firm affordability"
        if not position.solvent:
            return "bank is not solvent under its configured balance sheet"
        return None

    return BankingEventPlan(event_id, "loan_origination", originated_at, fingerprint,
                            prepare, transaction, validate)


def _rounding_record(loan: LoanContract, at: datetime, record_id: UUID,
                     amount: int, numerator: int, denominator: int) -> InterestRoundingRecord:
    return InterestRoundingRecord(
        record_id, loan.loan_id, at, numerator, denominator, amount,
        amount * denominator - numerator,
    )


def plan_installment(
    state: EconomyState,
    ledger: Ledger,
    config: BankingConfig,
    loan_id: UUID,
    event_id: UUID,
    transaction_id: UUID,
    fingerprint: str,
) -> BankingEventPlan | None:
    loan = state.loans[loan_id]
    if loan.status is not LoanStatus.ACTIVE or loan.next_installment_index >= len(loan.installments):
        return None
    installment = loan.installments[loan.next_installment_index]
    bank, firm = state.bank, state.firms[loan.firm_id]
    deposit = _firm_deposit(state, firm.firm_id)
    if bank is None or deposit is None or firm.interest_payable_account_id is None:
        raise BankingError("loan account relationships are incomplete")
    days = (installment.due_at - loan.last_accrued_at).days
    accrued, numerator, denominator = _interest(
        loan.principal_outstanding_paise, loan.annual_interest_rate_basis_points,
        days, loan.day_count_basis,
    )
    rounding_id = _child_id(event_id, "interest-rounding")
    rounding = _rounding_record(loan, installment.due_at, rounding_id,
                                accrued, numerator, denominator)
    interest_due = loan.accrued_interest_paise + accrued
    principal_due = loan.principal_arrears_paise + installment.principal_paise
    amount_due = interest_due + principal_due
    can_pay = ledger.balance_paise(deposit.depositor_asset_account_id) >= amount_due
    principal_paid, interest_paid = (principal_due, interest_due) if can_pay else (0, 0)
    principal_after = loan.principal_outstanding_paise - principal_paid
    missed = loan.missed_installments + (0 if can_pay else 1)
    defaulted = not can_pay and (
        missed >= config.default_after_missed_installments
        or loan.next_installment_index + 1 == len(loan.installments)
    )
    status = (LoanStatus.DEFAULTED if defaulted else
              LoanStatus.PAID if can_pay and principal_after == 0 else LoanStatus.ACTIVE)
    updated_loan = replace(
        loan,
        principal_outstanding_paise=principal_after,
        principal_arrears_paise=0 if can_pay else principal_due,
        accrued_interest_paise=0 if can_pay else interest_due,
        interest_arrears_paise=0 if can_pay else interest_due,
        next_installment_index=loan.next_installment_index + 1,
        last_accrued_at=installment.due_at,
        missed_installments=missed,
        status=status,
        principal_paid_paise=loan.principal_paid_paise + principal_paid,
        interest_paid_paise=loan.interest_paid_paise + interest_paid,
    )
    event_records = []
    if accrued:
        event_records.append(_event(rounding_id, "interest_accrual", installment.due_at,
                                    (loan.firm_id, loan.loan_id), accrued, transaction_id))
    if can_pay:
        event_records.append(_event(event_id, "loan_payment", installment.due_at,
                                    (loan.firm_id, loan.loan_id), amount_due,
                                    transaction_id if amount_due else None))
    else:
        event_records.append(_event(event_id, "missed_payment", installment.due_at,
                                    (loan.firm_id, loan.loan_id), amount_due,
                                    transaction_id if accrued else None))
    if defaulted:
        event_records.append(_event(_child_id(event_id, "default"), "loan_default", installment.due_at,
                                    (loan.firm_id, loan.loan_id), loan.principal_outstanding_paise))

    entries = []
    if accrued:
        entries.extend((
            JournalEntry(bank.interest_receivable_account_id, EntrySide.DEBIT, accrued),
            JournalEntry(bank.interest_income_account_id, EntrySide.CREDIT, accrued),
            JournalEntry(firm.interest_expense_account_id, EntrySide.DEBIT, accrued),
            JournalEntry(firm.interest_payable_account_id, EntrySide.CREDIT, accrued),
        ))
    total_paid = principal_paid + interest_paid
    if total_paid:
        entries.extend((
            JournalEntry(deposit.bank_liability_account_id, EntrySide.DEBIT, total_paid),
            JournalEntry(deposit.depositor_asset_account_id, EntrySide.CREDIT, total_paid),
        ))
        if principal_paid:
            entries.extend((JournalEntry(bank.loan_asset_account_id, EntrySide.CREDIT, principal_paid),
                            JournalEntry(firm.loan_liability_account_id, EntrySide.DEBIT, principal_paid)))
        if interest_paid:
            entries.extend((JournalEntry(bank.interest_receivable_account_id, EntrySide.CREDIT, interest_paid),
                            JournalEntry(firm.interest_payable_account_id, EntrySide.DEBIT, interest_paid)))
    transaction = JournalTransaction(transaction_id, "Scheduled firm loan installment",
                                     tuple(entries), installment.due_at) if entries else None

    def prepare(old: EconomyState) -> EconomyState:
        old.loans[loan_id] = updated_loan
        old.events.extend(event_records)
        if accrued:
            old.interest_rounding_records.append(rounding)
        return old

    def validate(current: EconomyState) -> str | None:
        if current.loans.get(loan_id) != loan:
            return "loan changed after installment was planned"
        if can_pay and ledger.balance_paise(deposit.depositor_asset_account_id) < amount_due:
            return "firm deposit no longer covers the scheduled installment"
        return None

    return BankingEventPlan(event_id, "loan_installment", installment.due_at,
                            fingerprint, prepare, transaction, validate)


def plan_default_interest(
    state: EconomyState,
    config: BankingConfig,
    loan_id: UUID,
    at: datetime,
    event_id: UUID,
    transaction_id: UUID,
    fingerprint: str,
) -> BankingEventPlan | None:
    loan = state.loans[loan_id]
    if (loan.status is not LoanStatus.DEFAULTED or not config.accrue_interest_after_default
            or at <= loan.last_accrued_at):
        return None
    bank, firm = state.bank, state.firms[loan.firm_id]
    days = (at - loan.last_accrued_at).days
    amount, numerator, denominator = _interest(
        loan.principal_outstanding_paise, loan.annual_interest_rate_basis_points,
        days, loan.day_count_basis,
    )
    rounding_id = _child_id(event_id, "interest-rounding")
    rounding = _rounding_record(loan, at, rounding_id, amount, numerator, denominator)
    updated_loan = replace(
        loan, accrued_interest_paise=loan.accrued_interest_paise + amount,
        interest_arrears_paise=loan.interest_arrears_paise + amount, last_accrued_at=at,
    )
    entries = () if amount == 0 else (
        JournalEntry(bank.interest_receivable_account_id, EntrySide.DEBIT, amount),
        JournalEntry(bank.interest_income_account_id, EntrySide.CREDIT, amount),
        JournalEntry(firm.interest_expense_account_id, EntrySide.DEBIT, amount),
        JournalEntry(firm.interest_payable_account_id, EntrySide.CREDIT, amount),
    )
    transaction = JournalTransaction(transaction_id, "Defaulted loan interest accrual",
                                     entries, at) if entries else None
    event = _event(event_id, "interest_accrual_after_default", at,
                   (loan.firm_id, loan_id), amount, transaction_id if transaction else None)

    def prepare(old: EconomyState) -> EconomyState:
        old.loans[loan_id] = updated_loan
        old.events.append(event)
        if amount:
            old.interest_rounding_records.append(rounding)
        return old

    def validate(current: EconomyState) -> str | None:
        return None if current.loans.get(loan_id) == loan else "loan changed before accrual"

    return BankingEventPlan(event_id, "default_interest_accrual", at, fingerprint,
                            prepare, transaction, validate)


def plan_recovery(
    state: EconomyState,
    ledger: Ledger,
    loan_id: UUID,
    recovery_id: UUID,
    principal_paise: int,
    interest_paise: int,
    at: datetime,
    event_id: UUID,
    transaction_id: UUID,
    fingerprint: str,
) -> BankingEventPlan:
    loan = state.loans.get(loan_id)
    if loan is None or loan.status is not LoanStatus.DEFAULTED:
        raise BankingError("recovery requires a defaulted loan")
    for name, amount in (("principal_paise", principal_paise), ("interest_paise", interest_paise)):
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
            raise ValueError(f"{name} must be non-negative integer paise")
    total = principal_paise + interest_paise
    if total <= 0:
        raise ValueError("recovery amount must be positive")
    if principal_paise > loan.principal_outstanding_paise or interest_paise > loan.accrued_interest_paise:
        raise ValueError("recovery exceeds outstanding principal or accrued interest")
    firm, bank = state.firms[loan.firm_id], state.bank
    deposit = _firm_deposit(state, firm.firm_id)
    entries = [
        JournalEntry(deposit.bank_liability_account_id, EntrySide.DEBIT, total),
        JournalEntry(deposit.depositor_asset_account_id, EntrySide.CREDIT, total),
    ]
    if principal_paise:
        entries.extend((JournalEntry(bank.loan_asset_account_id, EntrySide.CREDIT, principal_paise),
                        JournalEntry(firm.loan_liability_account_id, EntrySide.DEBIT, principal_paise)))
    if interest_paise:
        entries.extend((JournalEntry(bank.interest_receivable_account_id, EntrySide.CREDIT, interest_paise),
                        JournalEntry(firm.interest_payable_account_id, EntrySide.DEBIT, interest_paise)))
    transaction = JournalTransaction(transaction_id, "Explicit defaulted loan recovery",
                                     tuple(entries), at)
    principal_left = loan.principal_outstanding_paise - principal_paise
    interest_left = loan.accrued_interest_paise - interest_paise
    status = LoanStatus.RECOVERED if principal_left == interest_left == 0 else LoanStatus.DEFAULTED
    updated_loan = replace(
        loan, principal_outstanding_paise=principal_left,
        principal_arrears_paise=max(0, loan.principal_arrears_paise - principal_paise),
        accrued_interest_paise=interest_left,
        interest_arrears_paise=max(0, loan.interest_arrears_paise - interest_paise), status=status,
        principal_paid_paise=loan.principal_paid_paise + principal_paise,
        interest_paid_paise=loan.interest_paid_paise + interest_paise,
    )
    event = _event(event_id, "loan_recovery", at, (firm.firm_id, loan_id), total, transaction_id)

    def prepare(old: EconomyState) -> EconomyState:
        old.loans[loan_id] = updated_loan
        old.events.append(event)
        return old

    def validate(current: EconomyState) -> str | None:
        if current.loans.get(loan_id) != loan:
            return "loan changed before recovery"
        if ledger.balance_paise(deposit.depositor_asset_account_id) < total:
            return "firm deposit does not cover the recovery amount"
        return None

    return BankingEventPlan(event_id, "loan_recovery", at, fingerprint,
                            prepare, transaction, validate)
