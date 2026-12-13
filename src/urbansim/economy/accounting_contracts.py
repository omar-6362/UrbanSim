"""Validation for shared M3 account relationships and opening journals.

This module checks references and account roles only. The Ledger remains the
authority for posting, balanced-entry validation, and account balances.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Iterable
from uuid import UUID

from urbansim.economy.model import (
    EconomyState,
    FinancialPartyReference,
    FinancialPartyType,
    OpeningBalanceRecord,
)
from urbansim.finance.ledger import AccountCategory, AccountingError, Ledger, TransactionStatus


class FinancialContractError(ValueError):
    """A shared financial relationship does not match its Ledger accounts."""


def validate_opening_balance_records(
    ledger: Ledger,
    records: Iterable[OpeningBalanceRecord],
) -> None:
    """Reconcile opening-balance references to complete posted Ledger journals.

    Each referenced journal must be posted and Ledger-valid. Records must name
    every account touched by that opening journal and state its signed normal-
    side balance change. The Ledger itself validates that journal debits equal
    credits and remains the source of account balances.
    """

    records = tuple(records)
    if any(not isinstance(record, OpeningBalanceRecord) for record in records):
        raise TypeError("records must contain OpeningBalanceRecord values")
    keys = [(record.transaction_id, record.account_id) for record in records]
    if len(set(keys)) != len(keys):
        raise FinancialContractError("opening balance records cannot repeat a transaction account")

    ledger.assert_invariants()
    posted = {
        transaction.transaction_id: transaction
        for transaction in ledger.posted_transactions
    }
    grouped: dict[UUID, list[OpeningBalanceRecord]] = defaultdict(list)
    for record in records:
        grouped[record.transaction_id].append(record)

    for transaction_id, positions in grouped.items():
        transaction = posted.get(transaction_id)
        if transaction is None or transaction.status is not TransactionStatus.POSTED:
            raise FinancialContractError(
                f"opening transaction {transaction_id} must be posted in the Ledger"
            )
        account_ids = {entry.account_id for entry in transaction.entries}
        recorded_ids = {position.account_id for position in positions}
        if account_ids != recorded_ids:
            raise FinancialContractError(
                "opening balance records must cover every account in the journal"
            )
        for position in positions:
            account = ledger.get_account(position.account_id)
            if account is None:
                raise FinancialContractError(f"unknown opening account {position.account_id}")
            normal_change = sum(
                entry.amount_paise * (1 if entry.side is account.normal_side else -1)
                for entry in transaction.entries
                if entry.account_id == position.account_id
            )
            if position.amount_paise != normal_change:
                raise FinancialContractError(
                    f"opening balance for account {position.account_id} does not match its journal"
                )


def _require_category(
    ledger: Ledger,
    account_id: UUID,
    category: AccountCategory,
    role: str,
) -> None:
    account = ledger.get_account(account_id)
    if account is None:
        raise FinancialContractError(f"{role} references unknown account {account_id}")
    if account.category is not category:
        raise FinancialContractError(
            f"{role} must reference a {category.value} account"
        )


def _party_exists(state: EconomyState, party: FinancialPartyReference) -> bool:
    collections = {
        FinancialPartyType.INDIVIDUAL: state.individuals,
        FinancialPartyType.HOUSEHOLD: state.households,
        FinancialPartyType.FIRM: state.firms,
    }
    if party.party_type in collections:
        return party.party_id in collections[party.party_type]
    if party.party_type is FinancialPartyType.BANK:
        return state.bank is not None and state.bank.bank_id == party.party_id
    if party.party_type is FinancialPartyType.GOVERNMENT:
        return state.government is not None and state.government.government_id == party.party_id
    if party.party_type is FinancialPartyType.EXTERNAL_SECTOR:
        return state.external_sector is not None and state.external_sector.external_sector_id == party.party_id
    return False


def validate_m3_financial_contracts(state: EconomyState, ledger: Ledger) -> None:
    """Check configured M3 parties, account roles, and claim links.

    Empty M3 records are valid, preserving the M2-only configuration. These
    checks do not post transactions or infer any account balance.
    """

    ledger.assert_invariants()
    balances = ledger.balances_paise()

    def balance_paise(account_id: UUID) -> int:
        if account_id not in balances:
            raise AccountingError(f"unknown account {account_id}")
        return balances[account_id]


    posted_transactions = {
        transaction.transaction_id: transaction
        for transaction in ledger.posted_transactions
    }
    if state.bank is not None:
        _require_category(ledger, state.bank.reserve_asset_account_id, AccountCategory.ASSET, "bank reserves")
        _require_category(ledger, state.bank.loan_asset_account_id, AccountCategory.ASSET, "bank loans")
        _require_category(ledger, state.bank.equity_account_id, AccountCategory.EQUITY, "bank equity")
        if len({state.bank.reserve_asset_account_id, state.bank.loan_asset_account_id,
                state.bank.equity_account_id}) != 3:
            raise FinancialContractError("bank balance-sheet accounts must be distinct")
        if state.bank.interest_receivable_account_id is not None:
            _require_category(ledger, state.bank.interest_receivable_account_id,
                              AccountCategory.ASSET, "bank interest receivable")
            _require_category(ledger, state.bank.interest_income_account_id,
                              AccountCategory.INCOME, "bank interest income")
        if state.bank.government_debt_asset_account_id is not None:
            _require_category(ledger, state.bank.government_debt_asset_account_id,
                              AccountCategory.ASSET, "bank government debt")
            _require_category(ledger, state.bank.government_debt_interest_income_account_id,
                              AccountCategory.INCOME, "bank government debt interest income")

    cash_accounts = {
        FinancialPartyType.INDIVIDUAL: {
            item.individual_id: item.cash_account_id for item in state.individuals.values()
        },
        FinancialPartyType.HOUSEHOLD: {
            item.household_id: item.cash_account_id for item in state.households.values()
        },
        FinancialPartyType.FIRM: {
            item.firm_id: item.cash_account_id for item in state.firms.values()
        },
    }
    cash_account_ids = {account_id for owners in cash_accounts.values() for account_id in owners.values()}
    for person_id, person in state.individuals.items():
        if (person.tax_payable_account_id is None) != (person.tax_expense_account_id is None):
            raise FinancialContractError("individual tax accounts must be configured together")
        if person.tax_payable_account_id is not None:
            _require_category(ledger, person.tax_payable_account_id, AccountCategory.LIABILITY,
                              "individual tax payable")
            _require_category(ledger, person.tax_expense_account_id, AccountCategory.EXPENSE,
                              "individual tax expense")
            liability = state.government_tax_liabilities.get(person_id)
            outstanding = 0 if liability is None else liability.outstanding_paise
            if balance_paise(person.tax_payable_account_id) != outstanding:
                raise FinancialContractError("individual tax payable does not reconcile to assessment records")
        if person.government_debt_asset_account_id is not None:
            _require_category(ledger, person.government_debt_asset_account_id,
                              AccountCategory.ASSET, "individual government debt")
            _require_category(ledger, person.government_debt_interest_income_account_id,
                              AccountCategory.INCOME, "individual government debt interest income")
    for household in state.households.values():
        if household.government_debt_asset_account_id is not None:
            _require_category(ledger, household.government_debt_asset_account_id,
                              AccountCategory.ASSET, "household government debt")
            _require_category(ledger, household.government_debt_interest_income_account_id,
                              AccountCategory.INCOME, "household government debt interest income")
    deposit_asset_ids: set[UUID] = set()
    deposit_liability_ids: set[UUID] = set()
    for key, deposit in state.deposit_accounts.items():
        if key != deposit.deposit_id:
            raise FinancialContractError("deposit_accounts must be keyed by deposit_id")
        if state.bank is None or deposit.bank_id != state.bank.bank_id:
            raise FinancialContractError("deposit account must reference the representative bank")
        if not _party_exists(state, deposit.depositor):
            raise FinancialContractError("deposit account references an unknown depositor")
        holder_cash_account = cash_accounts.get(deposit.depositor.party_type, {}).get(
            deposit.depositor.party_id
        )
        if holder_cash_account == deposit.depositor_asset_account_id:
            raise FinancialContractError("cash and bank deposit assets must use separate accounts")
        if deposit.depositor_asset_account_id in cash_account_ids:
            raise FinancialContractError("bank deposit assets cannot reuse any M2 cash account")
        if (deposit.depositor_asset_account_id in deposit_asset_ids
                or deposit.bank_liability_account_id in deposit_liability_ids):
            raise FinancialContractError(
                "each deposit relationship requires distinct asset and liability accounts"
            )
        deposit_asset_ids.add(deposit.depositor_asset_account_id)
        deposit_liability_ids.add(deposit.bank_liability_account_id)
        _require_category(ledger, deposit.depositor_asset_account_id, AccountCategory.ASSET,
                          "depositor deposit asset")
        _require_category(ledger, deposit.bank_liability_account_id, AccountCategory.LIABILITY,
                          "bank deposit liability")
        if balance_paise(deposit.depositor_asset_account_id) != balance_paise(
            deposit.bank_liability_account_id
        ):
            raise FinancialContractError("depositor asset must reconcile to its bank liability")

    for firm_id, firm in state.firms.items():
        if firm.firm_id != firm_id:
            raise FinancialContractError("firms must be keyed by firm_id")
        if firm.loan_liability_account_id is not None:
            _require_category(ledger, firm.loan_liability_account_id,
                              AccountCategory.LIABILITY, "firm loan liability")
            _require_category(ledger, firm.interest_payable_account_id,
                              AccountCategory.LIABILITY, "firm interest payable")
            _require_category(ledger, firm.interest_expense_account_id,
                              AccountCategory.EXPENSE, "firm interest expense")
            if len({firm.loan_liability_account_id, firm.interest_payable_account_id,
                    firm.interest_expense_account_id}) != 3:
                raise FinancialContractError("firm banking accounts must be distinct")
        if firm.government_debt_asset_account_id is not None:
            _require_category(ledger, firm.government_debt_asset_account_id,
                              AccountCategory.ASSET, "firm government debt")
            _require_category(ledger, firm.government_debt_interest_income_account_id,
                              AccountCategory.INCOME, "firm government debt interest income")

    if state.bank is not None:
        bank_accounts = {
            state.bank.reserve_asset_account_id,
            state.bank.loan_asset_account_id,
            state.bank.equity_account_id,
        }
        if state.bank.interest_receivable_account_id is not None:
            bank_accounts.update((state.bank.interest_receivable_account_id,
                                  state.bank.interest_income_account_id))
        if state.bank.government_debt_asset_account_id is not None:
            bank_accounts.update((state.bank.government_debt_asset_account_id,
                                  state.bank.government_debt_interest_income_account_id))
        if bank_accounts & (deposit_asset_ids | deposit_liability_ids):
            raise FinancialContractError("bank and deposit relationship accounts must be distinct")

    deposit_account_ids = deposit_asset_ids | deposit_liability_ids
    bank_account_ids = set() if state.bank is None else {
        state.bank.reserve_asset_account_id,
        state.bank.loan_asset_account_id,
        state.bank.equity_account_id,
    }
    if state.bank is not None and state.bank.interest_receivable_account_id is not None:
        bank_account_ids.update((state.bank.interest_receivable_account_id,
                                 state.bank.interest_income_account_id))
    if state.bank is not None and state.bank.government_debt_asset_account_id is not None:
        bank_account_ids.update((state.bank.government_debt_asset_account_id,
                                 state.bank.government_debt_interest_income_account_id))
    for firm in state.firms.values():
        if firm.loan_liability_account_id is None:
            continue
        firm_bank_accounts = {
            firm.loan_liability_account_id,
            firm.interest_payable_account_id,
            firm.interest_expense_account_id,
        }
        firm_base_accounts = {
            firm.cash_account_id,
            firm.opening_equity_account_id,
            firm.wage_expense_account_id,
            firm.sales_income_account_id,
        }
        if firm_bank_accounts & firm_base_accounts:
            raise FinancialContractError("firm banking accounts must be distinct from operating accounts")
        if firm_bank_accounts & (deposit_account_ids | bank_account_ids):
            raise FinancialContractError("firm banking accounts must be distinct from bank and deposit accounts")

    principal_by_firm: dict[UUID, int] = {}
    interest_by_firm: dict[UUID, int] = {}
    recognized_interest = 0
    for loan_id, loan in state.loans.items():
        if loan_id != loan.loan_id or loan.firm_id not in state.firms:
            raise FinancialContractError("loan must be keyed by loan_id and reference an existing firm")
        recognized_interest += loan.accrued_interest_paise + loan.interest_paid_paise
        principal_by_firm[loan.firm_id] = (
            principal_by_firm.get(loan.firm_id, 0) + loan.principal_outstanding_paise
        )
        interest_by_firm[loan.firm_id] = (
            interest_by_firm.get(loan.firm_id, 0) + loan.accrued_interest_paise
        )
    if state.bank is not None:
        if balance_paise(state.bank.loan_asset_account_id) != sum(principal_by_firm.values()):
            raise FinancialContractError("bank loan assets must reconcile to contract principal")
        total_interest = sum(interest_by_firm.values())
        if state.bank.interest_receivable_account_id is None:
            if total_interest:
                raise FinancialContractError("accrued loans require bank interest accounts")
        elif balance_paise(state.bank.interest_receivable_account_id) != total_interest:
            raise FinancialContractError("bank interest receivable must reconcile to loan accruals")
        elif balance_paise(state.bank.interest_income_account_id) != recognized_interest:
            raise FinancialContractError(
                "bank interest income must reconcile to accrued and paid loan interest"
            )
    for firm_id, firm in state.firms.items():
        principal = principal_by_firm.get(firm_id, 0)
        interest = interest_by_firm.get(firm_id, 0)
        if firm.loan_liability_account_id is None:
            if principal or interest:
                raise FinancialContractError("firm loans require firm liability and interest accounts")
            continue
        if balance_paise(firm.loan_liability_account_id) != principal:
            raise FinancialContractError("firm loan liabilities must reconcile to contract principal")
        if balance_paise(firm.interest_payable_account_id) != interest:
            raise FinancialContractError("firm interest payable must reconcile to accrued interest")

    government = state.government
    if government is not None:
        if not any(
            deposit.deposit_id == government.treasury_deposit_id
            and deposit.depositor == FinancialPartyReference(
                FinancialPartyType.GOVERNMENT, government.government_id
            )
            for deposit in state.deposit_accounts.values()
        ):
            raise FinancialContractError("government treasury must reference its deposit account")
        _require_category(ledger, government.wage_tax_income_account_id, AccountCategory.INCOME,
                          "government wage-tax revenue")
        if government.tax_receivable_account_id is not None:
            _require_category(ledger, government.tax_receivable_account_id, AccountCategory.ASSET,
                              "government tax receivable")
        if government.cash_account_id is not None:
            _require_category(ledger, government.cash_account_id, AccountCategory.ASSET,
                              "government cash")
        _require_category(ledger, government.purchases_expense_account_id, AccountCategory.EXPENSE,
                          "government purchases")
        _require_category(ledger, government.transfers_expense_account_id, AccountCategory.EXPENSE,
                          "government transfers")
        _require_category(ledger, government.debt_liability_account_id, AccountCategory.LIABILITY,
                          "government debt")
        _require_category(ledger, government.interest_expense_account_id, AccountCategory.EXPENSE,
                          "government interest")
        assessed = sum(item.assessed_paise for item in state.government_tax_liabilities.values())
        collected = sum(item.collected_paise for item in state.government_tax_liabilities.values())
        outstanding = assessed - collected
        if assessed != collected + outstanding or outstanding < 0:
            raise FinancialContractError("government tax assessment roll-forward is invalid")
        if government.tax_receivable_account_id is not None and balance_paise(
            government.tax_receivable_account_id
        ) != outstanding:
            raise FinancialContractError("government tax receivable does not reconcile to outstanding tax")
        if balance_paise(government.wage_tax_income_account_id) != assessed:
            raise FinancialContractError("government wage-tax revenue does not reconcile to assessed tax")

    debt_asset_by_party: dict[FinancialPartyReference, UUID] = {}
    if state.bank is not None:
        debt_asset_by_party[FinancialPartyReference(FinancialPartyType.BANK, state.bank.bank_id)] = (
            state.bank.government_debt_asset_account_id
        )
    debt_asset_by_party.update({
        FinancialPartyReference(FinancialPartyType.INDIVIDUAL, item.individual_id):
            item.government_debt_asset_account_id
        for item in state.individuals.values()
    })
    debt_asset_by_party.update({
        FinancialPartyReference(FinancialPartyType.HOUSEHOLD, item.household_id):
            item.government_debt_asset_account_id
        for item in state.households.values()
    })
    debt_asset_by_party.update({
        FinancialPartyReference(FinancialPartyType.FIRM, item.firm_id):
            item.government_debt_asset_account_id
        for item in state.firms.values()
    })
    principal_by_asset: dict[UUID, int] = defaultdict(int)
    debt_asset_owners: dict[UUID, FinancialPartyReference] = {}
    total_outstanding_debt = 0
    for key, holding in state.government_debt_holdings.items():
        if key != holding.holding_id:
            raise FinancialContractError("government_debt_holdings must be keyed by holding_id")
        if government is None or holding.government_id != government.government_id:
            raise FinancialContractError("debt holding must reference the consolidated government")
        if not _party_exists(state, holding.holder):
            raise FinancialContractError("debt holding references an unknown holder")
        if holding.government_liability_account_id != government.debt_liability_account_id:
            raise FinancialContractError("debt holding must link to the government's debt liability")
        if holding.principal_outstanding_paise < 0:
            raise FinancialContractError("government debt principal cannot be negative")
        if debt_asset_by_party.get(holding.holder) != holding.holder_asset_account_id:
            raise FinancialContractError("debt holding must use its holder's configured asset account")
        _require_category(ledger, holding.holder_asset_account_id, AccountCategory.ASSET,
                          "government debt holding asset")
        previous_owner = debt_asset_owners.setdefault(holding.holder_asset_account_id, holding.holder)
        if previous_owner != holding.holder:
            raise FinancialContractError("government debt asset accounts cannot be shared by different holders")
        principal_by_asset[holding.holder_asset_account_id] += holding.principal_outstanding_paise
        total_outstanding_debt += holding.principal_outstanding_paise

    if government is not None:
        debt_asset_accounts = list(principal_by_asset)
        if set(debt_asset_accounts) & (deposit_asset_ids | cash_account_ids):
            raise FinancialContractError("government debt assets require accounts separate from cash and deposits")
        if state.bank is not None and set(debt_asset_accounts) & {
            state.bank.reserve_asset_account_id, state.bank.loan_asset_account_id,
            state.bank.equity_account_id,
        }:
            raise FinancialContractError("government debt assets require accounts separate from other bank accounts")
        holder_debt_total = sum(balance_paise(account_id) for account_id in debt_asset_accounts)
        if any(balance_paise(account_id) != principal for account_id, principal in principal_by_asset.items()):
            raise FinancialContractError("government debt holder assets must reconcile to issued less repaid principal")
        if (holder_debt_total != balance_paise(government.debt_liability_account_id)
                or total_outstanding_debt != holder_debt_total):
            raise FinancialContractError("government debt holder assets must reconcile to its liability")

        events_by_month: dict[datetime, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        tax_by_person: dict[UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for event in state.events:
            if event.event_type in {
                "wage-tax-assessment", "wage-tax-collection", "government-procurement",
                "government-transfer", "government-borrowing",
                "government-principal-repayment", "government-interest-payment",
            }:
                events_by_month[event.month][event.event_type] += event.amount_paise
                transaction = posted_transactions.get(event.transaction_id)
                if event.transaction_id is None or transaction is None:
                    raise FinancialContractError(
                        f"government event {event.event_id} must reference a posted Ledger transaction"
                    )
            if event.event_type in {"wage-tax-assessment", "wage-tax-collection"} and event.entity_ids:
                tax_by_person[event.entity_ids[0]][event.event_type] += event.amount_paise
        for person_id, liability in state.government_tax_liabilities.items():
            if person_id != liability.individual_id or person_id not in state.individuals:
                raise FinancialContractError("government tax liability must reference its taxpayer")
            recorded = tax_by_person[person_id]
            if (recorded["wage-tax-assessment"] != liability.assessed_paise
                    or recorded["wage-tax-collection"] != liability.collected_paise):
                raise FinancialContractError("tax liability must reconcile to assessment and collection events")

        previous_actual = None
        for month, actual in sorted(state.government_actuals.items()):
            if actual.month != month:
                raise FinancialContractError("government actuals must be keyed by their month")
            flows = events_by_month[month]
            expected = (
                actual.tax_assessed_paise == flows["wage-tax-assessment"]
                and actual.tax_collected_paise == flows["wage-tax-collection"]
                and actual.purchases_paise == flows["government-procurement"]
                and actual.transfers_paise == flows["government-transfer"]
                and actual.borrowing_paise == flows["government-borrowing"]
                and actual.principal_repaid_paise == flows["government-principal-repayment"]
                and actual.interest_paid_paise == flows["government-interest-payment"]
            )
            if not expected:
                raise FinancialContractError("government monthly actuals do not reconcile to Ledger event records")
            expected_fiscal = (actual.tax_revenue_paise - actual.purchases_paise
                               - actual.transfers_paise - actual.interest_paid_paise)
            if actual.fiscal_balance_paise != expected_fiscal:
                raise FinancialContractError("government fiscal balance does not reconcile to revenue and expenditure")
            if actual.opening_debt_paise + actual.borrowing_paise - actual.principal_repaid_paise != actual.closing_debt_paise:
                raise FinancialContractError("government debt roll-forward does not reconcile")
            if previous_actual is not None and actual.opening_debt_paise != previous_actual.closing_debt_paise:
                raise FinancialContractError("government monthly debt opening does not match prior closing debt")
            previous_actual = actual
        if previous_actual is not None and previous_actual.closing_debt_paise != balance_paise(
            government.debt_liability_account_id
        ):
            raise FinancialContractError("latest government closing debt does not reconcile to the Ledger")

        totals = defaultdict(int)
        for event in state.events:
            totals[event.event_type] += event.amount_paise
        for account_id, event_type, label in (
            (government.purchases_expense_account_id, "government-procurement", "procurement expense"),
            (government.transfers_expense_account_id, "government-transfer", "transfer expense"),
            (government.interest_expense_account_id, "government-interest-payment", "interest expense"),
        ):
            if balance_paise(account_id) != totals[event_type]:
                raise FinancialContractError(f"government {label} does not reconcile to Ledger postings")
        if government.cash_account_id is not None:
            opening_cash = sum(
                record.amount_paise for record in state.opening_balances
                if record.account_id == government.cash_account_id
            )
            expected_cash = (
                opening_cash + totals["wage-tax-collection"] + totals["government-borrowing"]
                - totals["government-procurement"] - totals["government-transfer"]
                - totals["government-principal-repayment"] - totals["government-interest-payment"]
            )
            if expected_cash < 0 or balance_paise(government.cash_account_id) != expected_cash:
                raise FinancialContractError("government cash does not reconcile to receipts and payments")

    if state.bank is not None:
        bank_held_debt = (
            balance_paise(state.bank.government_debt_asset_account_id)
            if state.bank.government_debt_asset_account_id is not None else 0
        )
        bank_assets = (
            balance_paise(state.bank.reserve_asset_account_id)
            + balance_paise(state.bank.loan_asset_account_id)
            + bank_held_debt
            + (balance_paise(state.bank.interest_receivable_account_id)
               if state.bank.interest_receivable_account_id is not None else 0)
        )
        bank_deposit_liabilities = sum(
            balance_paise(item.bank_liability_account_id)
            for item in state.deposit_accounts.values()
        )
        bank_earnings = (
            balance_paise(state.bank.interest_income_account_id)
            if state.bank.interest_income_account_id is not None else 0
        ) + (balance_paise(state.bank.government_debt_interest_income_account_id)
             if state.bank.government_debt_interest_income_account_id is not None else 0)
        if bank_assets != bank_deposit_liabilities + balance_paise(
            state.bank.equity_account_id
        ) + bank_earnings:
            raise FinancialContractError("representative bank assets must equal liabilities plus equity")

    if state.external_sector is not None:
        missing_accounts = set(state.external_sector.account_ids) - set(ledger.accounts)
        if missing_accounts:
            raise FinancialContractError(
                f"external sector references unknown accounts {sorted(map(str, missing_accounts))}"
            )

    validate_opening_balance_records(ledger, state.opening_balances)
