"""Small Ledger-backed wage-tax operations for the optional M3 government."""

from __future__ import annotations

from dataclasses import replace

from urbansim.economy.model import EconomyState, GovernmentTaxLiability
from urbansim.finance import EntrySide, JournalEntry, JournalTransaction


def wage_tax_paise(gross_wage_paise: int, rate_basis_points: int) -> int:
    if isinstance(gross_wage_paise, bool) or not isinstance(gross_wage_paise, int) or gross_wage_paise < 0:
        raise ValueError("gross wage must be non-negative integer paise")
    if isinstance(rate_basis_points, bool) or not isinstance(rate_basis_points, int) or not 0 <= rate_basis_points <= 10_000:
        raise ValueError("wage tax rate must be between 0 and 10000 basis points")
    return gross_wage_paise * rate_basis_points // 10_000


def assessment_transaction(state: EconomyState, person_id, amount: int, transaction_id, at):
    person, government = state.individuals[person_id], state.government
    if government is None or government.tax_receivable_account_id is None:
        raise ValueError("government tax accounts are not initialized")
    if person.tax_expense_account_id is None or person.tax_payable_account_id is None:
        raise ValueError("individual tax accounts are not initialized")
    return JournalTransaction(transaction_id, "Wage tax assessment", (
        JournalEntry(person.tax_expense_account_id, EntrySide.DEBIT, amount),
        JournalEntry(person.tax_payable_account_id, EntrySide.CREDIT, amount),
        JournalEntry(government.tax_receivable_account_id, EntrySide.DEBIT, amount),
        JournalEntry(government.wage_tax_income_account_id, EntrySide.CREDIT, amount),
    ), at)


def collection_transaction(state: EconomyState, person_id, amount: int, transaction_id, at):
    person, government = state.individuals[person_id], state.government
    if government is None or government.cash_account_id is None or government.tax_receivable_account_id is None:
        raise ValueError("government tax cash accounts are not initialized")
    if person.tax_payable_account_id is None:
        raise ValueError("individual tax payable account is not initialized")
    return JournalTransaction(transaction_id, "Wage tax collection", (
        JournalEntry(person.tax_payable_account_id, EntrySide.DEBIT, amount),
        JournalEntry(person.cash_account_id, EntrySide.CREDIT, amount),
        JournalEntry(government.cash_account_id, EntrySide.DEBIT, amount),
        JournalEntry(government.tax_receivable_account_id, EntrySide.CREDIT, amount),
    ), at)


def update_liability(state: EconomyState, person_id, assessed=0, collected=0) -> EconomyState:
    current = state.government_tax_liabilities.get(person_id, GovernmentTaxLiability(person_id, 0))
    records = dict(state.government_tax_liabilities)
    records[person_id] = replace(current, assessed_paise=current.assessed_paise + assessed,
                                 collected_paise=current.collected_paise + collected)
    return replace(state, government_tax_liabilities=records)
