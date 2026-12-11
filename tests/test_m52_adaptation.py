from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid5, NAMESPACE_URL

import pytest

from urbansim.economy import EconomyConfig, MinimalEconomySimulation
from urbansim.economy.model import DemandRecord, ShockApplicationRecord, ShockKind

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
PREVIOUS = datetime(2025, 12, 1, tzinfo=timezone.utc)


def make_sim(*, enabled=True, minimum=1, maximum=5, seed=41):
    config = EconomyConfig(
        seed=seed, population=4, firm_count=1, positions_per_firm=1,
        household_size=2, months=2, start_month=START,
        preference_units_min=minimum, preference_units_max=maximum,
        adaptive_behavior_enabled=enabled,
    )
    return MinimalEconomySimulation(config)


def seed_previous_month(sim, records, shocks=()):
    event_id = uuid5(NAMESPACE_URL, f"m5.2-test-seed:{sim.config.seed}")
    outcome = sim._attempt(
        event_id, "test-observation", PREVIOUS, "m5.2-test-observation",
        lambda old: replace(old, demand=dict(records), shock_applications=list(shocks)),
        None, lambda: None,
    )
    assert outcome is not None


def test_affordability_constrained_demand_holds_parameter():
    sim = make_sim()
    person_id = next(iter(sim.state.individuals))
    product_id = next(iter(sim.state.products))
    person = sim.state.individuals[person_id]
    seed_previous_month(sim, {person_id: DemandRecord(person_id, product_id, PREVIOUS, 3, 2, 1)})
    sim.run_month()
    assert sim.state.individuals[person_id].preferred_units_per_month == person.preferred_units_per_month
    assert not sim.state.behaviour_parameter_updates


@pytest.mark.parametrize("kind", [ShockKind.DEMAND, ShockKind.FINANCIAL])
def test_shock_affected_observations_are_excluded(kind):
    sim = make_sim()
    person_id = next(iter(sim.state.individuals))
    product_id = next(iter(sim.state.products))
    person = sim.state.individuals[person_id]
    shock = ShockApplicationRecord(uuid5(NAMESPACE_URL, kind.value), kind, PREVIOUS, 100, (person_id,), 1)
    seed_previous_month(sim, {person_id: DemandRecord(person_id, product_id, PREVIOUS, 3, 3, 1)}, (shock,))
    sim.run_month()
    assert sim.state.individuals[person_id].preferred_units_per_month == person.preferred_units_per_month
    assert not sim.state.behaviour_parameter_updates


def test_affordable_but_partially_unfulfilled_demand_decreases_by_one_and_audits():
    sim = make_sim()
    person_id = max(sim.state.individuals, key=lambda key: sim.state.individuals[key].preferred_units_per_month)
    product_id = next(iter(sim.state.products))
    old = sim.state.individuals[person_id].preferred_units_per_month
    seed_previous_month(sim, {person_id: DemandRecord(person_id, product_id, PREVIOUS, 3, 3, 2)})
    sim.run_month()
    assert sim.state.individuals[person_id].preferred_units_per_month == max(sim.config.preference_units_min, old - 1)
    record = next(item for item in sim.state.behaviour_parameter_updates if item.individual_id == person_id)
    assert (record.previous_value, record.new_value) == (old, max(sim.config.preference_units_min, old - 1))
    assert record.observation_month == PREVIOUS and record.update_month == START
    assert (record.desired_units, record.affordable_units, record.fulfilled_units) == (3, 3, 2)
    assert record.price_paise == sim.config.product_price_paise
    assert (record.minimum_value, record.maximum_value) == (sim.config.preference_units_min, sim.config.preference_units_max)
    assert record.reason and record.rule_version == "m5.2-v1"


def test_fully_fulfilled_demand_does_not_increase_parameter():
    sim = make_sim()
    person_id = next(iter(sim.state.individuals))
    product_id = next(iter(sim.state.products))
    old = sim.state.individuals[person_id].preferred_units_per_month
    seed_previous_month(sim, {person_id: DemandRecord(person_id, product_id, PREVIOUS, 3, 3, 3)})
    sim.run_month()
    assert sim.state.individuals[person_id].preferred_units_per_month == old
    assert not sim.state.behaviour_parameter_updates


def test_minimum_bound_is_respected():
    sim = make_sim(minimum=2, maximum=2)
    person_id = next(iter(sim.state.individuals))
    product_id = next(iter(sim.state.products))
    seed_previous_month(sim, {person_id: DemandRecord(person_id, product_id, PREVIOUS, 2, 2, 1)})
    sim.run_month()
    assert sim.state.individuals[person_id].preferred_units_per_month == 2
    assert not sim.state.behaviour_parameter_updates


def test_only_individuals_with_their_own_observation_are_updated():
    sim = make_sim()
    people = sorted(sim.state.individuals, key=lambda key: key.int)
    product_id = next(iter(sim.state.products))
    first, second = people[:2]
    first_old = sim.state.individuals[first].preferred_units_per_month
    second_old = sim.state.individuals[second].preferred_units_per_month
    if first_old == sim.config.preference_units_min:
        first, second = second, first
        first_old, second_old = second_old, first_old
    seed_previous_month(sim, {first: DemandRecord(first, product_id, PREVIOUS, 3, 3, 2)})
    sim.run_month()
    assert sim.state.individuals[first].preferred_units_per_month == max(sim.config.preference_units_min, first_old - 1)
    assert sim.state.individuals[second].preferred_units_per_month == second_old
    assert {item.individual_id for item in sim.state.behaviour_parameter_updates} <= {first}


def test_adaptation_is_deterministic_and_precedes_decision_stage():
    def run():
        sim = make_sim(seed=53)
        product_id = next(iter(sim.state.products))
        people = sorted(sim.state.individuals, key=lambda key: key.int)
        records = {person_id: DemandRecord(person_id, product_id, PREVIOUS, 3, 3, 2) for person_id in people}
        seed_previous_month(sim, records)
        sim.run_month()
        return sim

    first, second = run(), run()
    assert first._decision_quantities == second._decision_quantities
    assert first._decision_quantities == {key: person.preferred_units_per_month for key, person in first.state.individuals.items()}
    assert [item.individual_id for item in first.state.behaviour_parameter_updates] == sorted(
        (item.individual_id for item in first.state.behaviour_parameter_updates), key=lambda value: value.int
    )
    assert first.state.behaviour_parameter_updates == second.state.behaviour_parameter_updates


def test_adaptation_disabled_preserves_baseline():
    sim = make_sim(enabled=False)
    person_id = next(iter(sim.state.individuals))
    product_id = next(iter(sim.state.products))
    old = sim.state.individuals[person_id].preferred_units_per_month
    seed_previous_month(sim, {person_id: DemandRecord(person_id, product_id, PREVIOUS, 3, 3, 1)})
    sim.run_month()
    assert sim.state.individuals[person_id].preferred_units_per_month == old
    assert not sim.state.behaviour_parameter_updates
