from dataclasses import replace

import pytest

from urbansim.economy import EconomyConfig, MinimalEconomySimulation
from urbansim.economy.accounting_contracts import FinancialContractError, validate_m3_financial_contracts
from urbansim.economy.banking import BankingConfig
from urbansim.economy.model import GovernmentConfig, FinancialPartyReference, FinancialPartyType
from uuid import UUID
from urbansim.finance import EntrySide


def make_simulation(rate=1_000):
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1, initial_individual_cash_paise=500_000,
                     initial_firm_cash_paise=5_000_000)
    return MinimalEconomySimulation(config, wage_tax_rate_basis_points=rate)


def test_wage_tax_assessment_collection_and_reconciliation():
    sim = make_simulation()
    sim.run_month()
    events = [item for item in sim.state.events if item.event_type.startswith("wage-tax-")]
    wages = [item for item in sim.state.events if item.event_type == "wage"]
    assert len(events) == 2 * len(wages)
    assert sum(item.amount_paise for item in events if item.event_type == "wage-tax-assessment") == 20_000 * len(wages)
    assert sum(item.amount_paise for item in events if item.event_type == "wage-tax-collection") == 20_000 * len(wages)
    assert all(item.outstanding_paise == 0 for item in sim.state.government_tax_liabilities.values())
    sim.ledger.assert_invariants()


def test_m2_disabled_wage_tax_is_absent():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    sim = MinimalEconomySimulation(config)
    sim.run_month()
    assert not sim.state.government_tax_liabilities
    assert not [item for item in sim.state.events if item.event_type.startswith("wage-tax-")]


def test_procurement_and_transfers_use_government_cash_as_distinct_flows():
    sim = make_simulation()
    sim.run_month()
    firm = next(iter(sim.state.firms.values()))
    household = next(iter(sim.state.households.values()))
    gov = sim.state.government
    firm_before = sim.ledger.balance_paise(firm.cash_account_id)
    household_before = sim.ledger.balance_paise(household.cash_account_id)
    sales_before = sum(e.event_type == "sale" for e in sim.state.events)
    assert sim.procure_firm(firm.firm_id, 1_000).status.value == "committed"
    assert sim.transfer_to_household(household.household_id, 500).status.value == "committed"
    assert sim.ledger.balance_paise(gov.cash_account_id) == 20_000 - 1_500
    assert sim.ledger.balance_paise(firm.cash_account_id) == firm_before + 1_000
    assert sim.ledger.balance_paise(household.cash_account_id) == household_before + 500
    assert sim.ledger.balance_paise(gov.purchases_expense_account_id) == 1_000
    assert sim.ledger.balance_paise(gov.transfers_expense_account_id) == 500
    assert sum(e.event_type == "sale" for e in sim.state.events) == sales_before


def test_government_spending_rejects_insufficient_cash_without_partial_post():
    sim = make_simulation()
    sim.run_month()
    firm = next(iter(sim.state.firms.values()))
    gov = sim.state.government
    before = sim.ledger.balance_paise(firm.cash_account_id)
    outcome = sim.procure_firm(firm.firm_id, 10**9)
    assert outcome.status.value == "rejected"
    assert sim.ledger.balance_paise(firm.cash_account_id) == before
    sim.ledger.assert_invariants()


def test_government_borrowing_and_scheduled_principal_interest_service_reconcile():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=2)
    fiscal = GovernmentConfig(borrowing_limit_paise=50_000,
                              annual_debt_interest_basis_points=1_200,
                              monthly_principal_repayment_paise=5_000)
    sim = MinimalEconomySimulation(config, government_config=fiscal)
    lender = next(iter(sim.state.individuals.values()))
    holding_id = UUID(int=951)
    issue = sim.issue_government_debt(
        holding_id, FinancialPartyReference(FinancialPartyType.INDIVIDUAL, lender.individual_id), 20_000
    )
    assert issue.status.value == "committed"
    assert sim.ledger.balance_paise(sim.state.government.debt_liability_account_id) == 20_000
    assert sim.ledger.balance_paise(lender.government_debt_asset_account_id) == 20_000
    sim.run_month()
    assert sim.ledger.balance_paise(sim.state.government.debt_liability_account_id) == 15_000
    assert sim.ledger.balance_paise(lender.government_debt_asset_account_id) == 15_000
    assert sim.ledger.balance_paise(sim.state.government.interest_expense_account_id) > 0
    actual = sim.state.government_actuals[config.start_month]
    assert actual.borrowing_paise == 20_000
    assert actual.principal_repaid_paise == 5_000
    assert actual.interest_paid_paise == 200
    assert actual.fiscal_balance_paise == -200
    assert (actual.opening_debt_paise + actual.borrowing_paise
            - actual.principal_repaid_paise == actual.closing_debt_paise == 15_000)
    sim.ledger.assert_invariants()


def test_representative_bank_can_lend_reserves_and_receive_debt_service():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    banking = BankingConfig(
        firm_credit_limit_paise=100_000, annual_interest_rate_basis_points=0,
        maturity_months=12, repayment_day_of_month=1, day_count_basis=365,
        affordability_share_basis_points=10_000, minimum_reserve_ratio_basis_points=0,
        default_after_missed_installments=3, accrue_interest_after_default=False,
        initial_reserves_paise=30_000, reserve_opening_source="bank_equity",
    )
    government = GovernmentConfig(
        borrowing_limit_paise=50_000, annual_debt_interest_basis_points=1_200,
        monthly_principal_repayment_paise=5_000,
    )
    sim = MinimalEconomySimulation(config, banking_config=banking, government_config=government)
    bank = sim.state.bank
    issue = sim.issue_government_debt(
        UUID(int=952), FinancialPartyReference(FinancialPartyType.BANK, bank.bank_id), 20_000,
    )
    assert issue.status.value == "committed"
    assert sim.ledger.balance_paise(bank.reserve_asset_account_id) == 10_000
    sim.run_month()
    assert sim.ledger.balance_paise(bank.reserve_asset_account_id) == 15_200
    assert sim.ledger.balance_paise(bank.government_debt_asset_account_id) == 15_000
    assert sim.ledger.balance_paise(bank.government_debt_interest_income_account_id) == 200
    sim._assert_invariants(sim.state)


def test_multiple_debt_issues_to_one_holder_share_asset_without_double_counting():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    government = GovernmentConfig(
        borrowing_limit_paise=50_000, annual_debt_interest_basis_points=1_200,
        monthly_principal_repayment_paise=5_000,
    )
    sim = MinimalEconomySimulation(config, government_config=government)
    lender = next(iter(sim.state.individuals.values()))
    holder = FinancialPartyReference(FinancialPartyType.INDIVIDUAL, lender.individual_id)
    first_id, second_id = UUID(int=959), UUID(int=960)
    sim.issue_government_debt(first_id, holder, 10_000)
    sim.issue_government_debt(second_id, holder, 10_000)
    sim.run_month()
    assert sim.state.government_debt_holdings[first_id].principal_outstanding_paise == 5_000
    assert sim.state.government_debt_holdings[second_id].principal_outstanding_paise == 5_000
    assert sim.ledger.balance_paise(lender.government_debt_asset_account_id) == 10_000
    assert sim.ledger.balance_paise(sim.state.government.debt_liability_account_id) == 10_000
    sim._assert_invariants(sim.state)


def test_borrowing_limits_and_lender_cash_reject_without_posting():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    government = GovernmentConfig(borrowing_limit_paise=10_000)
    sim = MinimalEconomySimulation(config, government_config=government)
    lender = next(iter(sim.state.individuals.values()))
    holder = FinancialPartyReference(FinancialPartyType.INDIVIDUAL, lender.individual_id)
    sim.issue_government_debt(UUID(int=953), holder, 10_000)
    before_transactions = sim.ledger.posted_transactions
    before_cash = sim.ledger.balance_paise(sim.state.government.cash_account_id)
    with pytest.raises(ValueError, match="borrowing limit"):
        sim.issue_government_debt(UUID(int=954), holder, 1)
    assert sim.ledger.posted_transactions == before_transactions
    assert sim.ledger.balance_paise(sim.state.government.cash_account_id) == before_cash

    poor_sim = MinimalEconomySimulation(
        config, government_config=GovernmentConfig(borrowing_limit_paise=10**9),
    )
    poor_lender = next(iter(poor_sim.state.individuals.values()))
    with pytest.raises(ValueError, match="insufficient cash or reserves"):
        poor_sim.issue_government_debt(
            UUID(int=955),
            FinancialPartyReference(FinancialPartyType.INDIVIDUAL, poor_lender.individual_id),
            10**9,
        )
    assert not poor_sim.state.government_debt_holdings
    assert poor_sim.ledger.balance_paise(poor_sim.state.government.debt_liability_account_id) == 0


def test_insufficient_government_cash_defers_whole_debt_service_without_partial_posting():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    government = GovernmentConfig(
        annual_budget_paise=100_000, borrowing_limit_paise=50_000,
        annual_debt_interest_basis_points=1_200,
        monthly_principal_repayment_paise=5_000,
    )
    sim = MinimalEconomySimulation(config, government_config=government)
    lender = next(iter(sim.state.individuals.values()))
    holder = FinancialPartyReference(FinancialPartyType.INDIVIDUAL, lender.individual_id)
    sim.issue_government_debt(UUID(int=956), holder, 5_000)
    household = next(iter(sim.state.households.values()))
    assert sim.transfer_to_household(household.household_id, 5_000).status.value == "committed"
    sim.run_month()
    assert sim.ledger.balance_paise(sim.state.government.debt_liability_account_id) == 5_000
    assert sim.state.government_debt_holdings[UUID(int=956)].principal_outstanding_paise == 5_000
    assert not [event for event in sim.state.events
                if event.event_type in {"government-principal-repayment", "government-interest-payment"}]
    assert not [transaction for transaction in sim.ledger.posted_transactions
                if transaction.description == "Government principal and interest service"]
    actual = sim.state.government_actuals[config.start_month]
    assert actual.closing_debt_paise == 5_000
    sim._assert_invariants(sim.state)


def test_failed_debt_issue_posting_is_atomic_and_retryable(monkeypatch):
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    sim = MinimalEconomySimulation(
        config, government_config=GovernmentConfig(borrowing_limit_paise=50_000),
    )
    lender = next(iter(sim.state.individuals.values()))
    holder = FinancialPartyReference(FinancialPartyType.INDIVIDUAL, lender.individual_id)
    starting_cash = sim.ledger.balance_paise(lender.cash_account_id)
    original_post = sim.ledger.post
    calls = 0

    def fail_first_post(transaction_id):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("injected Ledger posting failure")
        return original_post(transaction_id)

    monkeypatch.setattr(sim.ledger, "post", fail_first_post)
    holding_id = UUID(int=957)
    assert sim.issue_government_debt(holding_id, holder, 10_000) is None
    assert not sim.state.government_debt_holdings
    assert sim.ledger.balance_paise(lender.cash_account_id) == starting_cash
    assert sim.ledger.balance_paise(sim.state.government.debt_liability_account_id) == 0
    outcomes = sim.retry_failed_events()
    assert len(outcomes) == 1 and outcomes[0].status.value == "committed"
    assert sim.ledger.balance_paise(sim.state.government.debt_liability_account_id) == 10_000
    assert sim.state.government_debt_holdings[holding_id].principal_outstanding_paise == 10_000


def test_identical_government_runs_match_state_ledger_history_closes_and_rng_metadata():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=2, seed=7788)
    government = GovernmentConfig(
        wage_tax_rate_basis_points=1_000, annual_budget_paise=100_000,
        monthly_transfer_per_household_paise=100,
        borrowing_limit_paise=50_000, annual_debt_interest_basis_points=1_200,
        monthly_principal_repayment_paise=2_000,
    )
    first = MinimalEconomySimulation(config, government_config=government)
    second = MinimalEconomySimulation(config, government_config=government)
    holder_id = next(iter(first.state.individuals))
    reference = FinancialPartyReference(FinancialPartyType.INDIVIDUAL, holder_id)
    holding_id = UUID(int=958)
    assert first.issue_government_debt(holding_id, reference, 10_000).status.value == "committed"
    assert second.issue_government_debt(holding_id, reference, 10_000).status.value == "committed"
    first_run, second_run = first.run(), second.run()
    assert first_run.metrics == second_run.metrics
    assert first_run.final_state == second_run.final_state
    assert first_run.posted_transactions == second_run.posted_transactions
    assert first_run.event_history == second_run.event_history
    assert len(first_run.closes) == len(second_run.closes)
    for first_close, second_close in zip(first_run.closes, second_run.closes):
        assert first_close.month == second_close.month
        assert first_close.events_processed == second_close.events_processed
        assert first_close.metadata == second_close.metadata
        assert first_close.snapshot.timestamp == second_close.snapshot.timestamp
        assert first_close.snapshot.stage == second_close.snapshot.stage
        assert first_close.snapshot.state == second_close.snapshot.state


def test_annual_budget_does_not_count_closed_months_twice():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=2)
    government = GovernmentConfig(
        wage_tax_rate_basis_points=1_000,
        annual_budget_paise=2_000,
        monthly_transfer_per_household_paise=500,
    )
    sim = MinimalEconomySimulation(config, government_config=government)
    sim.run()
    actuals = tuple(sim.state.government_actuals.values())
    assert len(actuals) == 2
    assert sum(item.transfers_paise for item in actuals) == 2_000
    assert sum(item.fiscal_balance_paise for item in actuals) == sum(
        item.tax_revenue_paise - item.purchases_paise - item.transfers_paise
        - item.interest_paid_paise for item in actuals
    )


def test_budget_rejection_is_an_event_outcome_and_does_not_abort_other_households():
    config = replace(EconomyConfig(), population=6, firm_count=1, positions_per_firm=1,
                     household_size=3, months=1)
    government = GovernmentConfig(
        annual_budget_paise=0,
        monthly_transfer_per_household_paise=100,
    )
    sim = MinimalEconomySimulation(config, government_config=government)
    _, metrics = sim.run_month()
    rejected = [failure for failure in sim.event_failures
                if failure.event_type == "government-transfer"]
    assert len(rejected) == len(sim.state.households)
    assert all(item.status.value == "rejected" for item in rejected)
    assert metrics.rejected_events >= len(sim.state.households)
    assert not [event for event in sim.state.events if event.event_type == "government-transfer"]


def test_monthly_fiscal_actuals_are_checked_against_recorded_ledger_flows():
    sim = make_simulation()
    sim.run_month()
    validate_m3_financial_contracts(sim.state, sim.ledger)
    month, actual = next(iter(sim.state.government_actuals.items()))
    invalid = replace(actual, fiscal_balance_paise=actual.fiscal_balance_paise + 1)
    invalid_state = replace(sim.state, government_actuals={month: invalid})
    with pytest.raises(FinancialContractError, match="fiscal balance"):
        validate_m3_financial_contracts(invalid_state, sim.ledger)
