from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID

import pytest

from urbansim.economy import (
    ConsolidatedGovernment,
    DepositAccount,
    EconomyState,
    ExternalSector,
    FinancialContractError,
    FinancialPartyReference,
    FinancialPartyType,
    GovernmentDebtHolding,
    Firm,
    LoanContract,
    LoanInstallment,
    LoanStatus,
    MinimalEconomySimulation,
    OpeningBalanceRecord,
    RepresentativeBank,
    initialize_economy,
    validate_m3_financial_contracts,
    validate_opening_balance_records,
)
from urbansim.economy.model import EconomyConfig, EmploymentStatus, Individual, SyntheticProvenance
from urbansim.finance import (
    Account,
    AccountCategory,
    AccountingError,
    EntrySide,
    JournalEntry,
    JournalTransaction,
    Ledger,
)


def uid(value: int) -> UUID:
    return UUID(int=value)


def test_default_m2_initialization_has_no_m3_records_or_opening_money():
    initial = initialize_economy(EconomyConfig())

    assert initial.state.bank is None
    assert initial.state.deposit_accounts == {}
    assert initial.state.government is None
    assert initial.state.government_debt_holdings == {}
    assert initial.state.external_sector is None
    assert initial.state.opening_balances == []
    assert len(initial.ledger.posted_transactions) == 1
    assert len(initial.ledger.accounts) == 5 * 100 + 3 * 25 + 4 * 10


def test_optional_m3_foundation_creates_zero_balance_relationships_deterministically():
    config = replace(EconomyConfig(), population=3, firm_count=1, household_size=2, months=1)
    first = initialize_economy(config, include_m3_foundation=True)
    second = initialize_economy(config, include_m3_foundation=True)

    state = first.state
    assert state.bank is not None
    assert state.government is not None
    assert state.external_sector is not None
    assert len(state.deposit_accounts) == 3 + 2 + 1 + 1
    assert not state.government_debt_holdings
    assert not state.opening_balances
    assert len(first.ledger.posted_transactions) == 1
    assert len(first.ledger.accounts) == len(second.ledger.accounts)
    assert tuple(first.ledger.accounts) == tuple(second.ledger.accounts)
    assert tuple(state.deposit_accounts) == tuple(second.state.deposit_accounts)
    assert all(
        first.ledger.balance_paise(account_id) == 0
        for deposit in state.deposit_accounts.values()
        for account_id in (deposit.depositor_asset_account_id, deposit.bank_liability_account_id)
    )
    cash_account_ids = {
        item.individual_id: item.cash_account_id for item in state.individuals.values()
    }
    cash_account_ids.update({
        item.household_id: item.cash_account_id for item in state.households.values()
    })
    cash_account_ids.update({item.firm_id: item.cash_account_id for item in state.firms.values()})
    assert all(
        deposit.depositor_asset_account_id != cash_account_ids.get(deposit.depositor.party_id)
        for deposit in state.deposit_accounts.values()
    )
    validate_m3_financial_contracts(state, first.ledger)


def test_optional_foundation_is_snapshot_visible_without_changing_m2_flows():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    m2 = MinimalEconomySimulation(config)
    m3 = MinimalEconomySimulation(config, include_m3_foundation=True)

    m2_close, m2_metrics = m2.run_month()
    m3_close, m3_metrics = m3.run_month()

    assert replace(m3_metrics, metadata=m2_metrics.metadata) == m2_metrics
    assert m2.ledger.posted_transactions == m3.ledger.posted_transactions
    assert m2.scheduler.history == m3.scheduler.history
    assert "m3_financial_records" not in m2_close.snapshot.state
    assert "m3_financial_records" in m3_close.snapshot.state
    assert m2_close.metadata.configuration_fingerprint != m3_close.metadata.configuration_fingerprint


def test_shared_financial_records_reconcile_deposits_debt_and_bank_balance_sheet():
    provenance = SyntheticProvenance(10)
    state = EconomyState()
    person_id = uid(1)
    state.individuals[person_id] = Individual(
        person_id, "general", 1000, 1, 1, 1, uid(10), uid(11), uid(12), uid(13),
        EmploymentStatus.UNEMPLOYED, provenance,
        government_debt_asset_account_id=uid(51),
        government_debt_interest_income_account_id=uid(52),
    )
    bank = RepresentativeBank(uid(2), uid(20), uid(21), uid(22), provenance)
    state.bank = bank
    firm_id = uid(4)
    state.firms[firm_id] = Firm(
        firm_id, uid(5), 1, 1, 1, uid(73), uid(74), uid(75), uid(76), (), (), provenance,
        uid(70), uid(71), uid(72),
    )
    person_deposit = DepositAccount(
        uid(30), bank.bank_id,
        FinancialPartyReference(FinancialPartyType.FIRM, firm_id),
        uid(31), uid(32), provenance,
    )
    state.deposit_accounts[person_deposit.deposit_id] = person_deposit
    state.government = ConsolidatedGovernment(
        uid(3), uid(40), uid(41), uid(42), uid(43), uid(44), uid(45), provenance,
    )
    treasury_deposit = DepositAccount(
        uid(40), bank.bank_id,
        FinancialPartyReference(FinancialPartyType.GOVERNMENT, state.government.government_id),
        uid(46), uid(47), provenance,
    )
    state.deposit_accounts[treasury_deposit.deposit_id] = treasury_deposit
    holding = GovernmentDebtHolding(
        uid(50), state.government.government_id,
        FinancialPartyReference(FinancialPartyType.INDIVIDUAL, person_id),
        uid(51), state.government.debt_liability_account_id, provenance,
        principal_issued_paise=40,
    )
    state.government_debt_holdings[holding.holding_id] = holding
    loan = LoanContract(
        uid(83), firm_id, 100, 100, 0, 0, 0, 500, 365,
        (LoanInstallment(datetime(2026, 2, 1, tzinfo=timezone.utc), 100),),
        0, datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    state.loans[loan.loan_id] = loan
    state.external_sector = ExternalSector(uid(60), provenance)

    categories = {
        uid(10): AccountCategory.ASSET, uid(11): AccountCategory.INCOME,
        uid(12): AccountCategory.EXPENSE, uid(13): AccountCategory.EXPENSE,
        uid(20): AccountCategory.ASSET, uid(21): AccountCategory.ASSET,
        uid(22): AccountCategory.EQUITY,
        uid(31): AccountCategory.ASSET, uid(32): AccountCategory.LIABILITY,
        uid(41): AccountCategory.INCOME, uid(42): AccountCategory.EXPENSE,
        uid(43): AccountCategory.EXPENSE, uid(44): AccountCategory.LIABILITY,
        uid(45): AccountCategory.EXPENSE,
        uid(46): AccountCategory.ASSET, uid(47): AccountCategory.LIABILITY,
        uid(51): AccountCategory.ASSET,
        uid(52): AccountCategory.INCOME,
        uid(70): AccountCategory.LIABILITY, uid(71): AccountCategory.LIABILITY,
        uid(72): AccountCategory.EXPENSE, uid(73): AccountCategory.ASSET,
        uid(74): AccountCategory.EQUITY, uid(75): AccountCategory.EXPENSE,
        uid(76): AccountCategory.INCOME,
    }
    ledger = Ledger(Account(account_id, str(account_id), category)
                    for account_id, category in categories.items())
    loan_origination = JournalTransaction(
        uid(80), "Loan-created deposit accounting contract",
        (JournalEntry(uid(21), EntrySide.DEBIT, 100),
         JournalEntry(uid(31), EntrySide.DEBIT, 100),
         JournalEntry(uid(32), EntrySide.CREDIT, 100),
         JournalEntry(uid(70), EntrySide.CREDIT, 100)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    reserve_funding = JournalTransaction(
        uid(81), "Configured reserve and equity opening position",
        (JournalEntry(uid(20), EntrySide.DEBIT, 80),
         JournalEntry(uid(22), EntrySide.CREDIT, 80)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    debt_issue = JournalTransaction(
        uid(82), "Configured government debt position",
        (JournalEntry(uid(51), EntrySide.DEBIT, 40),
         JournalEntry(uid(44), EntrySide.CREDIT, 40)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    for transaction in (loan_origination, reserve_funding, debt_issue):
        ledger.stage(transaction)
        ledger.post(transaction.transaction_id)

    validate_m3_financial_contracts(state, ledger)
    assert ledger.balance_paise(uid(31)) == ledger.balance_paise(uid(32)) == 100
    assert ledger.balance_paise(uid(51)) == ledger.balance_paise(uid(44)) == 40

    original_firm = state.firms[firm_id]
    state.firms[firm_id] = replace(original_firm, interest_payable_account_id=uid(32))
    with pytest.raises(FinancialContractError, match="distinct from bank and deposit accounts"):
        validate_m3_financial_contracts(state, ledger)
    state.firms[firm_id] = original_firm

    other_equity = Account(uid(90), "Unrelated equity", AccountCategory.EQUITY)
    ledger.add_account(other_equity)
    mismatch = JournalTransaction(
        uid(91), "Deliberately unmatched debt-holder claim",
        (JournalEntry(uid(51), EntrySide.DEBIT, 1),
         JournalEntry(uid(90), EntrySide.CREDIT, 1)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    ledger.stage(mismatch)
    ledger.post(mismatch.transaction_id)
    with pytest.raises(FinancialContractError, match="holder assets must reconcile"):
        validate_m3_financial_contracts(state, ledger)


def test_cash_and_deposit_accounts_must_be_distinct():
    state = EconomyState()
    person_id = uid(1)
    state.individuals[person_id] = Individual(
        person_id, "general", 1000, 1, 1, 1, uid(10), uid(11), uid(12), uid(13),
        EmploymentStatus.UNEMPLOYED, SyntheticProvenance(1),
    )
    state.bank = RepresentativeBank(uid(2), uid(20), uid(21), uid(22))
    deposit = DepositAccount(
        uid(30), state.bank.bank_id,
        FinancialPartyReference(FinancialPartyType.INDIVIDUAL, person_id),
        uid(10), uid(32),
    )
    state.deposit_accounts[deposit.deposit_id] = deposit
    categories = {
        uid(10): AccountCategory.ASSET, uid(11): AccountCategory.INCOME,
        uid(12): AccountCategory.EXPENSE, uid(13): AccountCategory.EXPENSE,
        uid(20): AccountCategory.ASSET, uid(21): AccountCategory.ASSET,
        uid(22): AccountCategory.EQUITY, uid(32): AccountCategory.LIABILITY,
    }
    ledger = Ledger(Account(account_id, str(account_id), category)
                    for account_id, category in categories.items())

    with pytest.raises(FinancialContractError, match="cash and bank deposit"):
        validate_m3_financial_contracts(state, ledger)


def test_government_debt_holding_must_use_the_named_holders_debt_account():
    config = replace(EconomyConfig(), population=2, firm_count=1, household_size=2, months=1)
    initial = initialize_economy(config, include_m3_foundation=True)
    state = initial.state
    person = next(iter(state.individuals.values()))
    government = state.government
    holding = GovernmentDebtHolding(
        uid(120), government.government_id,
        FinancialPartyReference(FinancialPartyType.INDIVIDUAL, person.individual_id),
        person.cash_account_id, government.debt_liability_account_id,
        principal_issued_paise=1,
    )
    state.government_debt_holdings[holding.holding_id] = holding
    with pytest.raises(FinancialContractError, match="holder's configured asset account"):
        validate_m3_financial_contracts(state, initial.ledger)


def test_bank_interest_accounts_cannot_alias_balance_sheet_accounts():
    with pytest.raises(ValueError, match="interest accounts must be distinct"):
        RepresentativeBank(uid(2), uid(20), uid(21), uid(22),
                           interest_receivable_account_id=uid(21),
                           interest_income_account_id=uid(23))


def test_deposit_and_bank_balance_sheet_mismatches_are_rejected():
    person_id = uid(1)
    state = EconomyState()
    state.individuals[person_id] = Individual(
        person_id, "general", 1000, 1, 1, 1, uid(10), uid(11), uid(12), uid(13),
        EmploymentStatus.UNEMPLOYED, SyntheticProvenance(1),
    )
    state.bank = RepresentativeBank(uid(2), uid(20), uid(21), uid(22))
    deposit = DepositAccount(
        uid(30), state.bank.bank_id,
        FinancialPartyReference(FinancialPartyType.INDIVIDUAL, person_id), uid(31), uid(32),
    )
    state.deposit_accounts[deposit.deposit_id] = deposit
    categories = {
        uid(10): AccountCategory.ASSET, uid(11): AccountCategory.INCOME,
        uid(12): AccountCategory.EXPENSE, uid(13): AccountCategory.EXPENSE,
        uid(20): AccountCategory.ASSET, uid(21): AccountCategory.ASSET,
        uid(22): AccountCategory.EQUITY, uid(31): AccountCategory.ASSET,
        uid(32): AccountCategory.LIABILITY, uid(33): AccountCategory.EQUITY,
    }
    accounts = [Account(account_id, str(account_id), category)
                for account_id, category in categories.items()]
    ledger = Ledger(accounts)
    unpaired_deposit = JournalTransaction(
        uid(34), "Unpaired depositor asset",
        (JournalEntry(uid(31), EntrySide.DEBIT, 10),
         JournalEntry(uid(33), EntrySide.CREDIT, 10)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    ledger.stage(unpaired_deposit)
    ledger.post(unpaired_deposit.transaction_id)
    with pytest.raises(FinancialContractError, match="depositor asset must reconcile"):
        validate_m3_financial_contracts(state, ledger)

    bank_only = EconomyState(bank=state.bank)
    bank_only_ledger = Ledger(accounts)
    unbalanced_bank = JournalTransaction(
        uid(35), "Bank asset without bank funding",
        (JournalEntry(uid(20), EntrySide.DEBIT, 10),
         JournalEntry(uid(33), EntrySide.CREDIT, 10)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    bank_only_ledger.stage(unbalanced_bank)
    bank_only_ledger.post(unbalanced_bank.transaction_id)
    with pytest.raises(FinancialContractError, match="assets must equal liabilities plus equity"):
        validate_m3_financial_contracts(bank_only, bank_only_ledger)


def test_opening_balance_records_require_complete_balanced_posted_journal():
    asset = Account(uid(1), "Opening asset", AccountCategory.ASSET)
    equity = Account(uid(2), "Opening equity", AccountCategory.EQUITY)
    ledger = Ledger((asset, equity))
    transaction = JournalTransaction(
        uid(3), "Configured opening positions",
        (JournalEntry(asset.account_id, EntrySide.DEBIT, 250),
         JournalEntry(equity.account_id, EntrySide.CREDIT, 250)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    ledger.stage(transaction)
    ledger.post(transaction.transaction_id)
    records = (
        OpeningBalanceRecord(transaction.transaction_id, asset.account_id, 250),
        OpeningBalanceRecord(transaction.transaction_id, equity.account_id, 250),
    )

    validate_opening_balance_records(ledger, records)
    assert ledger.balance_paise(asset.account_id) == 250
    assert ledger.balance_paise(equity.account_id) == 250

    with pytest.raises(FinancialContractError, match="cover every account"):
        validate_opening_balance_records(ledger, records[:1])
    with pytest.raises(FinancialContractError, match="does not match"):
        validate_opening_balance_records(
            ledger,
            (OpeningBalanceRecord(transaction.transaction_id, asset.account_id, 251), records[1]),
        )


def test_unbalanced_or_unposted_opening_journal_is_not_accepted():
    asset = Account(uid(1), "Opening asset", AccountCategory.ASSET)
    equity = Account(uid(2), "Opening equity", AccountCategory.EQUITY)
    ledger = Ledger((asset, equity))
    unbalanced = JournalTransaction(
        uid(3), "Invalid opening positions",
        (JournalEntry(asset.account_id, EntrySide.DEBIT, 250),
         JournalEntry(equity.account_id, EntrySide.CREDIT, 200)),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    ledger.stage(unbalanced)
    with pytest.raises(AccountingError, match="unbalanced"):
        ledger.post(unbalanced.transaction_id)
    with pytest.raises(FinancialContractError, match="must be posted"):
        validate_opening_balance_records(
            ledger,
            (OpeningBalanceRecord(unbalanced.transaction_id, asset.account_id, 250),),
        )
