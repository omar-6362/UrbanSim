from dataclasses import replace
from uuid import UUID

import pytest

from urbansim.economy import (
    BankingConfig,
    BankingError,
    EconomyConfig,
    EconomyInvariantError,
    LoanStatus,
    MinimalEconomySimulation,
)
from urbansim.simulation.event_transaction import EconomicEventStatus


def config(**changes):
    return replace(
        BankingConfig(
            firm_credit_limit_paise=20_000,
            annual_interest_rate_basis_points=365,
            maturity_months=2,
            repayment_day_of_month=1,
            day_count_basis=365,
            affordability_share_basis_points=10_000,
            minimum_reserve_ratio_basis_points=0,
            default_after_missed_installments=1,
            accrue_interest_after_default=False,
        ),
        **changes,
    )


def economy_config(**changes):
    values = {
        "population": 6, "firm_count": 1, "positions_per_firm": 1,
        "household_size": 3, "months": 3,
    }
    values.update(changes)
    return replace(EconomyConfig(), **values)


def simulation(banking=None, **economy_changes):
    return MinimalEconomySimulation(
        economy_config(**economy_changes),
        banking_config=banking or config(),
    )


def only_firm(sim):
    return next(iter(sim.state.firms.values()))


def test_firm_loan_creates_matched_bank_loan_and_deposit_positions():
    sim = simulation(config(initial_reserves_paise=1_000, reserve_opening_source="bank_equity"))
    firm = only_firm(sim)
    outcome = sim.originate_firm_loan(UUID(int=700), firm.firm_id, 20_000, (1, 1))

    assert outcome.status is EconomicEventStatus.COMMITTED
    loan = sim.state.loans[UUID(int=700)]
    deposit = next(item for item in sim.state.deposit_accounts.values()
                   if item.depositor.party_id == firm.firm_id)
    assert sim.ledger.balance_paise(sim.state.bank.loan_asset_account_id) == 20_000
    assert sim.ledger.balance_paise(firm.loan_liability_account_id) == 20_000
    assert sim.ledger.balance_paise(deposit.depositor_asset_account_id) == 20_000
    assert sim.ledger.balance_paise(deposit.bank_liability_account_id) == 20_000
    assert [item.principal_paise for item in loan.installments] == [10_000, 10_000]
    assert sim.bank_position.reserve_ratio_satisfied
    assert sim.bank_position.solvent
    assert sim.ledger.balance_paise(sim.state.bank.reserve_asset_account_id) == 1_000
    assert len(sim.state.opening_balances) == 2


def test_positive_reserve_opening_requires_explicit_equity_counterpart():
    with pytest.raises(ValueError, match="explicit bank_equity"):
        config(initial_reserves_paise=1_000)


def test_lending_rejects_non_firms_credit_limit_affordability_and_reserve_floor():
    sim = simulation()
    household_id = next(iter(sim.state.households))
    with pytest.raises(BankingError, match="existing firm"):
        sim.originate_firm_loan(UUID(int=701), household_id, 1_000, (1, 1))

    firm = only_firm(sim)
    over_limit = sim.originate_firm_loan(UUID(int=702), firm.firm_id, 20_001, (1, 1))
    assert over_limit.status is EconomicEventStatus.REJECTED
    assert "credit limit" in over_limit.reason

    low_capacity = simulation(config(affordability_share_basis_points=1))
    rejected = low_capacity.originate_firm_loan(
        UUID(int=703), only_firm(low_capacity).firm_id, 20_000, (1, 1)
    )
    assert rejected.status is EconomicEventStatus.REJECTED
    assert "affordability" in rejected.reason

    reserve_guard = simulation(config(
        minimum_reserve_ratio_basis_points=10_000,
        initial_reserves_paise=1_000,
        reserve_opening_source="bank_equity",
    ))
    rejected = reserve_guard.originate_firm_loan(
        UUID(int=704), only_firm(reserve_guard).firm_id, 20_000, (1, 1)
    )
    assert rejected.status is EconomicEventStatus.REJECTED
    assert "reserve-to-deposit" in rejected.reason


def test_existing_monthly_payroll_is_reserved_when_checking_loan_affordability():
    sim = simulation(
        config(), initial_firm_cash_paise=4_000, wage_offer_paise=2_000,
        minimum_wage_paise=1_500, maximum_wage_paise=1_500,
        production_capacity_per_firm=0,
    )
    sim.run_month()
    firm = only_firm(sim)
    assert any(job.firm_id == firm.firm_id for job in sim.state.active_employments())
    assert sim.ledger.balance_paise(firm.cash_account_id) == 2_000

    outcome = sim.originate_firm_loan(UUID(int=712), firm.firm_id, 2_000, (1, 1))

    assert outcome.status is EconomicEventStatus.REJECTED
    assert "affordability" in outcome.reason
    assert not sim.state.loans


def test_monthly_payment_accrues_interest_and_posts_principal_and_interest_separately():
    sim = simulation()
    firm = only_firm(sim)
    sim.originate_firm_loan(UUID(int=705), firm.firm_id, 20_000, (1, 1))
    sim.run_month()  # January: no installment is due.
    sim.run_month()  # February: first scheduled payment.

    loan = sim.state.loans[UUID(int=705)]
    assert loan.principal_outstanding_paise == 10_000
    assert loan.principal_paid_paise == 10_000
    assert loan.interest_paid_paise == 62
    assert loan.accrued_interest_paise == 0
    assert len(sim.state.interest_rounding_records) == 1
    rounding = sim.state.interest_rounding_records[0]
    assert rounding.unrounded_denominator == 3_650_000
    assert rounding.rounded_paise == 62
    assert rounding.rounding_difference_numerator == (
        rounding.rounded_paise * rounding.unrounded_denominator
        - rounding.unrounded_numerator
    )
    assert sim.ledger.balance_paise(sim.state.bank.loan_asset_account_id) == 10_000
    assert sim.ledger.balance_paise(firm.loan_liability_account_id) == 10_000
    assert sim.ledger.balance_paise(sim.state.bank.interest_receivable_account_id) == 0
    assert sim.ledger.balance_paise(firm.interest_payable_account_id) == 0
    assert sim.ledger.balance_paise(sim.state.bank.interest_income_account_id) == 62
    assert sim.ledger.assert_invariants() is None


def test_missed_payment_creates_arrears_default_and_explicit_recovery():
    sim = simulation()
    firm = only_firm(sim)
    loan_id = UUID(int=706)
    sim.originate_firm_loan(loan_id, firm.firm_id, 20_000, (1, 1))
    sim.run_month()
    sim.run_month()
    sim.run_month()

    loan = sim.state.loans[loan_id]
    assert loan.status is LoanStatus.DEFAULTED
    assert loan.principal_arrears_paise == 10_000
    assert loan.interest_arrears_paise > 0
    assert any(item.event_type == "missed_payment" for item in sim.state.events)
    assert any(item.event_type == "loan_default" for item in sim.state.events)

    recovery = sim.recover_defaulted_loan(loan_id, UUID(int=707), 9_900,
                                          loan.accrued_interest_paise)
    assert recovery.status is EconomicEventStatus.COMMITTED
    assert sim.state.loans[loan_id].principal_outstanding_paise == 100
    assert sim.state.loans[loan_id].principal_paid_paise == 19_900
    assert sim.state.loans[loan_id].interest_paid_paise == (
        loan.interest_paid_paise + loan.accrued_interest_paise
    )
    assert sim.state.loans[loan_id].status is LoanStatus.DEFAULTED
    assert any(item.event_type == "loan_recovery" for item in sim.state.events)
    sim.ledger.assert_invariants()


def test_configured_interest_continues_after_default_as_separate_accrual():
    sim = simulation(config(accrue_interest_after_default=True), months=4)
    firm = only_firm(sim)
    loan_id = UUID(int=710)
    sim.originate_firm_loan(loan_id, firm.firm_id, 20_000, (1, 1))
    for _ in range(4):
        sim.run_month()

    loan = sim.state.loans[loan_id]
    assert loan.status is LoanStatus.DEFAULTED
    assert loan.accrued_interest_paise > 0
    assert sim.ledger.balance_paise(sim.state.bank.interest_receivable_account_id) == (
        loan.accrued_interest_paise
    )
    assert any(item.event_type == "interest_accrual_after_default" for item in sim.state.events)


def test_failed_installment_post_preserves_balances_and_month_can_resume_after_retry():
    sim = simulation()
    firm = only_firm(sim)
    loan_id = UUID(int=711)
    sim.originate_firm_loan(loan_id, firm.firm_id, 20_000, (1, 1))
    sim.run_month()
    deposit = next(item for item in sim.state.deposit_accounts.values()
                   if item.depositor.party_id == firm.firm_id)
    deposit_before = sim.ledger.balance_paise(deposit.depositor_asset_account_id)
    old_post = sim.ledger.post
    failed_once = False

    def fail_installment(transaction_id):
        nonlocal failed_once
        transaction = next(item for item in sim.ledger.transactions
                           if item.transaction_id == transaction_id)
        if transaction.description == "Scheduled firm loan installment" and not failed_once:
            failed_once = True
            raise RuntimeError("injected scheduled payment post failure")
        return old_post(transaction_id)

    sim.ledger.post = fail_installment
    with pytest.raises(EconomyInvariantError, match="failed event"):
        sim.run_month()
    sim.ledger.post = old_post
    assert sim.state.loans[loan_id].principal_outstanding_paise == 20_000
    assert sim.ledger.balance_paise(deposit.depositor_asset_account_id) == deposit_before
    assert sim.ledger.balance_paise(sim.state.bank.loan_asset_account_id) == 20_000

    retried = sim.retry_failed_events()
    assert len(retried) == 1 and retried[0].status is EconomicEventStatus.COMMITTED
    close, _ = sim.run_month()
    assert close.month.month == 2
    assert sim.state.loans[loan_id].principal_outstanding_paise == 10_000
    sim.ledger.assert_invariants()


def test_failed_origination_post_has_no_partial_effect_and_is_retryable():
    sim = simulation()
    firm = only_firm(sim)
    loan_id = UUID(int=708)
    old_post = sim.ledger.post
    fail_once = True

    def fail_post(transaction_id):
        nonlocal fail_once
        if fail_once:
            fail_once = False
            raise RuntimeError("injected loan post failure")
        return old_post(transaction_id)

    sim.ledger.post = fail_post
    failed = sim.originate_firm_loan(loan_id, firm.firm_id, 20_000, (1, 1))
    assert failed is None
    assert loan_id not in sim.state.loans
    assert sim.ledger.balance_paise(sim.state.bank.loan_asset_account_id) == 0
    assert sim.ledger.balance_paise(firm.loan_liability_account_id) == 0
    assert sim.retryable_event_ids

    outcomes = sim.retry_failed_events()
    assert len(outcomes) == 1
    assert outcomes[0].status is EconomicEventStatus.COMMITTED
    assert loan_id in sim.state.loans
    assert sim.ledger.balance_paise(sim.state.bank.loan_asset_account_id) == 20_000


def test_identically_seeded_banking_runs_match_complete_loan_results():
    banking = config(initial_reserves_paise=500, reserve_opening_source="bank_equity")
    economic = economy_config(seed=71)
    first = MinimalEconomySimulation(economic, banking_config=banking)
    second = MinimalEconomySimulation(economic, banking_config=banking)
    firm_id = only_firm(first).firm_id
    loan_id = UUID(int=709)
    assert only_firm(second).firm_id == firm_id
    first.originate_firm_loan(loan_id, firm_id, 20_000, (1, 1))
    second.originate_firm_loan(loan_id, firm_id, 20_000, (1, 1))
    first_run = first.run()
    second_run = second.run()

    assert first_run.final_state == second_run.final_state
    assert first_run.posted_transactions == second_run.posted_transactions
    assert first_run.event_history == second_run.event_history
    assert first_run.metrics == second_run.metrics
    assert tuple(item.metadata for item in first_run.closes) == tuple(
        item.metadata for item in second_run.closes
    )
