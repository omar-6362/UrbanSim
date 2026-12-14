from dataclasses import replace
from datetime import datetime, timezone
import random
from uuid import UUID

import pytest

from urbansim.economy import (
    EconomyConfig,
    EconomyInvariantError,
    MinimalEconomySimulation,
    initialize_economy,
)
from urbansim.economy.labour import match_applications, submit_applications
from urbansim.economy.market import proportional_allocation
from urbansim.economy.model import CONFIG_VERSION, DynamicPriceConfig, GovernmentConfig, PriceObservation
from urbansim.economy.model import ExpenseSharingArrangement, MemberExpenseShare
from urbansim.economy.production import output_units
from urbansim.simulation.event_transaction import EconomicEventStatus


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def small_config(**changes):
    base = replace(EconomyConfig(), population=30, firm_count=4, positions_per_firm=3,
                   household_size=3, months=2, start_month=START)
    return replace(base, **changes)


def test_default_initialisation_has_seeded_provenance_and_equity_funded_cash():
    config = EconomyConfig()
    initial = initialize_economy(config)
    state = initial.state
    assert len(state.individuals) == 100
    assert len(state.firms) == 10
    assert len(state.households) == 25
    assert len(state.vacancies) == 50
    assert all(person.provenance.seed == config.seed for person in state.individuals.values())
    assert all(firm.provenance.config_version == CONFIG_VERSION
               for firm in state.firms.values())
    initial.ledger.assert_invariants()
    assert len(initial.ledger.posted_transactions) == 1
    assert len(initial.account_provenance) == len(initial.ledger.accounts)
    assert all(quantity == 0 for quantity in state.inventory_units.values())
    cash_total = sum(
        initial.ledger.balance_paise(person.cash_account_id)
        for person in state.individuals.values()
    )
    cash_total += sum(initial.ledger.balance_paise(firm.cash_account_id) for firm in state.firms.values())
    assert cash_total == (
        config.population * config.initial_individual_cash_paise
        + config.firm_count * config.initial_firm_cash_paise
    )


def test_household_membership_does_not_pool_cash_and_contributions_are_explicit():
    config = small_config(monthly_household_contribution_paise=10_000)
    simulation = MinimalEconomySimulation(config)
    opening = simulation.state
    assert len(opening.active_memberships(config.start_month)) == config.population
    assert all(household.provenance.source == "synthetic" for household in opening.households.values())
    assert all(simulation.ledger.balance_paise(household.cash_account_id) == 0
               for household in opening.households.values())

    close, metrics = simulation.run_month()
    state = simulation.state
    assert close.metadata.configuration_version
    assert metrics.configuration_version == close.metadata.configuration_version
    assert sum(item.contributions_paise for item in metrics.households) == (
        config.population * config.monthly_household_contribution_paise
    )
    assert sum(simulation.ledger.balance_paise(item.cash_account_id)
               for item in state.households.values()) == (
        config.population * config.monthly_household_contribution_paise
    )
    assert metrics.households[0].shared_expenses_paise == 0


def test_expense_sharing_requires_explicit_complete_member_weights():
    first, second = UUID(int=1), UUID(int=2)
    with pytest.raises(ValueError, match="sum to 10000"):
        ExpenseSharingArrangement(UUID(int=3), UUID(int=4), "rent", (
            MemberExpenseShare(first, 5_000), MemberExpenseShare(second, 4_000),
        ))
    arrangement = ExpenseSharingArrangement(UUID(int=3), UUID(int=4), "rent", (
        MemberExpenseShare(first, 6_000), MemberExpenseShare(second, 4_000),
    ))
    assert sum(item.share_basis_points for item in arrangement.member_shares) == 10_000


def test_labour_applications_obey_skill_wage_and_hour_eligibility():
    initial = initialize_economy(small_config())
    applications = submit_applications(initial.state, random.Random(5))
    assert applications
    for item in applications:
        person = initial.state.individuals[item.individual_id]
        vacancy = initial.state.vacancies[item.vacancy_id]
        assert item.accepted_offer == (vacancy.wage_offer_paise >= person.reservation_wage_paise)
        assert item.skill_match
        assert person.skill_category == vacancy.required_skill
        assert person.hours_available_per_month >= vacancy.hours_per_month
    matches = match_applications(initial.state, applications, START, random.Random(6))
    assert len({item.individual_id for item in matches}) == len(matches)
    assert len({item.vacancy_id for item in matches}) == len(matches)


def test_affordable_firm_can_hire_and_settle_the_contracted_wage():
    config = small_config(
        population=6, firm_count=1, positions_per_firm=1, household_size=3,
        initial_firm_cash_paise=2_000, wage_offer_paise=2_000,
        minimum_wage_paise=1_500, maximum_wage_paise=1_500,
    )
    simulation = MinimalEconomySimulation(config)

    _, metrics = simulation.run_month()

    firm = next(iter(simulation.state.firms.values()))
    assert metrics.employed == 1
    wage_events = [event for event in simulation.state.events if event.event_type == "wage"]
    assert len(wage_events) == 1
    assert simulation.ledger.balance_paise(firm.cash_account_id) >= 0
    assert all(event.transaction_id in {tx.transaction_id for tx in simulation.ledger.posted_transactions}
               for event in wage_events)


def test_firm_cannot_hire_when_it_cannot_fund_one_month_of_wages():
    config = small_config(
        population=6, firm_count=1, positions_per_firm=1, household_size=3,
        initial_firm_cash_paise=1_999, wage_offer_paise=2_000,
        minimum_wage_paise=1_500, maximum_wage_paise=1_500,
    )
    simulation = MinimalEconomySimulation(config)

    _, metrics = simulation.run_month()

    assert metrics.employed == 0
    assert not simulation.state.active_employments()
    assert not [event for event in simulation.state.events if event.event_type == "wage"]


def test_competing_hires_cannot_exceed_available_firm_payroll():
    config = small_config(
        population=9, firm_count=1, positions_per_firm=3, household_size=3,
        initial_firm_cash_paise=4_000, wage_offer_paise=2_000,
        minimum_wage_paise=1_500, maximum_wage_paise=1_500,
    )
    simulation = MinimalEconomySimulation(config)

    _, metrics = simulation.run_month()

    firm = next(iter(simulation.state.firms.values()))
    jobs = [job for job in simulation.state.active_employments() if job.firm_id == firm.firm_id]
    assert len(jobs) <= 2
    assert sum(job.wage_paise_per_month for job in jobs) <= 4_000
    assert metrics.employed == len(jobs)
    assert sum(event.event_type == "wage" for event in simulation.state.events) == len(jobs)


def test_production_obeys_capacity_and_available_employment_hours():
    simulation = MinimalEconomySimulation(small_config())
    simulation.run_month()
    state = simulation.state
    for firm_id, firm in state.firms.items():
        produced = sum(
            event.quantity_units for event in state.events
            if event.event_type == "production" and event.entity_ids == (firm_id,)
            and event.month == START
        )
        assert produced == output_units(state, firm_id)
        assert 0 <= produced <= firm.capacity_units_per_month
        assert state.inventory_units[(firm_id, firm.product_id)] >= 0
    wages = [event for event in state.events if event.event_type == "wage" and event.month == START]
    assert len(wages) == simulation.metrics[0].employed
    posted_ids = {item.transaction_id for item in simulation.ledger.posted_transactions}
    assert all(event.transaction_id in posted_ids for event in wages)


def test_shortage_allocation_is_proportional_and_uuid_ties_are_deterministic():
    requests = {UUID(int=3): 1, UUID(int=2): 1, UUID(int=1): 1}
    first = proportional_allocation(requests, 2)
    assert first == {UUID(int=3): 0, UUID(int=2): 1, UUID(int=1): 1}
    assert proportional_allocation(dict(reversed(tuple(requests.items()))), 2) == first
    assert sum(first.values()) == 2


def test_demand_is_bounded_by_cash_and_completed_sales_reconcile_inventory():
    simulation = MinimalEconomySimulation(small_config())
    simulation.run_month()
    state = simulation.state
    for person_id, demand in state.demand.items():
        person = state.individuals[person_id]
        assert demand.affordable_units <= demand.desired_units
        assert demand.fulfilled_units <= demand.affordable_units
        assert simulation.ledger.balance_paise(person.cash_account_id) >= 0
    assert all(item.inventory_reconciled for item in simulation.metrics)
    assert all(item.ledger_reconciled for item in simulation.metrics)


def test_dynamic_prices_use_prior_month_observations_and_report_real_price():
    config = replace(small_config(), months=2, preference_units_min=5, preference_units_max=5,
                     dynamic_price_config=DynamicPriceConfig(1_000, 1, 1_000, 50_000, START))
    first = MinimalEconomySimulation(config)
    second = MinimalEconomySimulation(config)
    run_a, run_b = first.run(), second.run()
    first_observation = run_a.final_state.price_history[START][next(iter(run_a.final_state.products))]
    next_month = (START.replace(day=28) + __import__("datetime").timedelta(days=4)).replace(day=1)
    second_observation = run_a.final_state.price_history[next_month][first_observation.product_id]
    assert first_observation.nominal_price_paise == config.product_price_paise
    assert first_observation.demand_units > first_observation.supply_units
    expected = round(first_observation.nominal_price_paise * (1 + 1_000 * (first_observation.demand_units-first_observation.supply_units) / (10_000 * max(first_observation.supply_units, 1))))
    assert second_observation.nominal_price_paise == expected
    assert run_a.metrics == run_b.metrics
    assert run_a.final_state.price_history == run_b.final_state.price_history
    assert run_a.metrics[0].markets[0].real_price_basis_points == 10_000
    assert run_a.metrics[1].markets[0].nominal_price_paise == second_observation.nominal_price_paise


def test_dynamic_price_zero_supply_and_bounds():
    config = replace(small_config(), months=1,
                     dynamic_price_config=DynamicPriceConfig(100_000, 1, 2_000, 30_000, START))
    sim = MinimalEconomySimulation(config)
    previous = (START.replace(day=1) - __import__("datetime").timedelta(days=1)).replace(day=1)
    product_id = next(iter(sim.state.products))
    sim._active_month = START
    sim.event_transactions.execute_event(UUID(int=99), "seeded-observation",
        lambda old: replace(old, price_history={previous: {product_id: PriceObservation(previous, product_id, 25_000, 10, 0, 10_000)}}),
        validate=lambda: None)
    sim._stage_information(sim.state, None, None)
    assert sim.state.products[product_id].price_paise == 30_000
    down = MinimalEconomySimulation(replace(config, product_price_paise=3_000))
    down_product_id = next(iter(down.state.products))
    down.event_transactions.execute_event(UUID(int=100), "seeded-observation-two",
        lambda old: replace(old, price_history={previous: {down_product_id: PriceObservation(previous, down_product_id, 3_000, 0, 10, 1_200)}}),
        validate=lambda: None)
    down._active_month = START
    down._stage_information(down.state, None, None)
    assert down.state.products[down_product_id].price_paise == 2_000


def test_dynamic_pricing_integrates_with_government_and_fixed_price_mode_stays_fixed():
    base = small_config()
    dynamic = replace(base, months=2,
        dynamic_price_config=DynamicPriceConfig(500, 1, 1_000, 50_000, START))
    sim = MinimalEconomySimulation(dynamic,
        government_config=GovernmentConfig(wage_tax_rate_basis_points=500))
    result = sim.run()
    sim.ledger.assert_invariants()
    assert len(result.final_state.price_history) == 2
    assert len(result.final_state.government_actuals) == 2
    fixed = MinimalEconomySimulation(replace(base, months=2)).run()
    assert not fixed.final_state.price_history
    assert all(metric.markets[0].price_paise == base.product_price_paise for metric in fixed.metrics)


def _reproducibility_signature(run):
    return (
        run.metrics,
        run.final_state,
        run.posted_transactions,
        run.event_history,
        tuple(close.metadata for close in run.closes),
        tuple(close.snapshot.state for close in run.closes),
    )


def test_two_independently_built_twelve_month_runs_are_identical():
    config = EconomyConfig(
        seed=71, population=6, firm_count=2, positions_per_firm=1,
        household_size=3, months=12, start_month=START,
    )
    first = MinimalEconomySimulation(config).run()
    second = MinimalEconomySimulation(config).run()
    assert len(first.metrics) == 12
    assert first.metrics == second.metrics
    assert _reproducibility_signature(first) == _reproducibility_signature(second)
    assert all(close.metadata.configuration_fingerprint for close in first.closes)
    assert all("labour_matching" in close.metadata.rng_states for close in first.closes)
    assert all("initial_population" in close.metadata.rng_states for close in first.closes)
    assert all(close.metadata.configuration_version == "minimal-economy-v1" for close in first.closes)
    assert all(close.metadata.software_version for close in first.closes)


def test_different_seeds_change_synthetic_population_but_remain_valid():
    first = MinimalEconomySimulation(small_config(seed=111)).run()
    second = MinimalEconomySimulation(small_config(seed=222)).run()
    first_traits = sorted((item.skill_category, item.productivity_permille,
                           item.reservation_wage_paise, item.preferred_units_per_month)
                          for item in first.final_state.individuals.values())
    second_traits = sorted((item.skill_category, item.productivity_permille,
                            item.reservation_wage_paise, item.preferred_units_per_month)
                           for item in second.final_state.individuals.values())
    assert first_traits != second_traits
    assert first.metrics[0].ledger_reconciled and second.metrics[0].ledger_reconciled


@pytest.mark.parametrize(("error", "reason"), [
    (RuntimeError("injected wage post failure"), "injected wage post failure"),
    (MemoryError(), "MemoryError"),
])
def test_failed_wage_post_preserves_prior_events_and_month_can_resume_after_retry(error, reason):
    simulation = MinimalEconomySimulation(small_config())
    original_post = simulation.ledger.post
    failed_once = False

    def fail_one_post(transaction_id):
        nonlocal failed_once
        if not failed_once:
            failed_once = True
            raise error
        return original_post(transaction_id)

    simulation.ledger.post = fail_one_post
    with pytest.raises(EconomyInvariantError, match="wage settlement"):
        simulation.run_month()
    state_after_failure = simulation.state
    assert simulation.retryable_event_ids
    committed_wages = [event for event in state_after_failure.events
                       if event.event_type == "wage" and event.month == START]
    assert committed_wages  # earlier wage events stay committed
    failed_id = simulation.retryable_event_ids[0]
    assert any(item.event_id == failed_id and item.reason == reason for item in simulation.event_failures)
    failed_outcome = next(item for item in simulation.event_transactions.outcomes if item.event_id == failed_id)
    assert failed_outcome.status is EconomicEventStatus.FAILED_BEFORE_COMMIT
    assert failed_outcome.reason == reason
    assert all(outcome.status is not EconomicEventStatus.RECOVERY_REQUIRED
               for outcome in simulation.event_transactions.outcomes)

    retried = simulation.retry_failed_events()
    assert retried and all(item.status is EconomicEventStatus.COMMITTED for item in retried)
    close, metrics = simulation.run_month()  # resumes at the invariant stage
    assert close.month == START
    assert metrics.failed_events == 1  # records the failed attempt for audit
    assert not simulation.retryable_event_ids


def test_exact_first_of_month_scheduler_events_execute_in_their_month():
    simulation = MinimalEconomySimulation(small_config(months=2))
    run = simulation.run()
    month_events = [event for event in run.event_history
                    if event.event_type == "economy_month_open" and event.status.value == "completed"]
    assert [event.timestamp for event in month_events] == [
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 2, 1, tzinfo=timezone.utc),
    ]
    assert len([event for event in run.event_history
                if event.event_type == "economy_month_open"]) == 6
    assert [metric.month for metric in run.metrics] == [
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 2, 1, tzinfo=timezone.utc),
    ]
