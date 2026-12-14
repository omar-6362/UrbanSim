from collections import Counter
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
import json

import pytest

from urbansim.economy import simulation as economy
from urbansim.economy.model import EconomyConfig, EmploymentStatus
from urbansim.economy.simulation import EconomyInvariantError, MinimalEconomySimulation
from urbansim.geography.population import (
    AllocationConfig, Ward, accessible_vacancies, allocate_wards, eligible_firms_by_person, ward_distance_m,
    ward_population,
)
from urbansim.geography.spatial_data import load_south_study_area
from urbansim.geography.population import ward_catalog
from urbansim.simulation.event_transaction import EconomicEventStatus


def test_compact_december_sale_preparation_failure_blocks_close_and_can_retry(monkeypatch):
    december = datetime(2026, 12, 1, tzinfo=UTC)
    wards = (Ward(1, 2, 0, 0), Ward(2, 1, 300, 400))
    engine = MinimalEconomySimulation(
        EconomyConfig(population=24, firm_count=4, months=1, start_month=december),
        spatial_config=AllocationConfig(2026), spatial_wards=wards,
    )
    original_sale = economy.apply_sale
    attempted = []

    def fail_once(state, plan, month, event_id, transaction_id):
        candidate = original_sale(state, plan, month, event_id, transaction_id)
        if not attempted:
            assert candidate.inventory_units != state.inventory_units
            attempted.append((event_id, transaction_id))
            raise MemoryError
        return candidate

    monkeypatch.setattr(economy, "apply_sale", fail_once)
    with pytest.raises(EconomyInvariantError, match="monthly close blocked by 1 failed event"):
        engine.run_month()
    event_id, transaction_id = attempted[0]
    assert engine.closed_month(december) is engine.published_ward_summary(december) is None
    assert engine.retryable_event_ids == (event_id,)
    outcome = next(item for item in engine.event_transactions.outcomes if item.event_id == event_id)
    assert outcome.status is EconomicEventStatus.FAILED_BEFORE_COMMIT
    assert outcome.reason == engine.event_failures[0].reason == "MemoryError"
    assert engine.ledger.get_transaction(transaction_id) is None
    engine.ledger.assert_invariants()
    assert all(event.event_id != event_id for event in engine.state.events)

    def check_physical_movements():
        inventory = Counter()
        fulfilled = Counter()
        for event in engine.state.events:
            if event.event_type == "production":
                firm = engine.state.firms[event.entity_ids[0]]
                inventory[(firm.firm_id, firm.product_id)] += event.quantity_units
            elif event.event_type == "sale":
                individual, firm, product = event.entity_ids
                inventory[(firm, product)] -= event.quantity_units
                fulfilled[individual] += event.quantity_units
                journal = engine.ledger.get_transaction(event.transaction_id)
                assert journal.debits_paise == journal.credits_paise == 2 * event.amount_paise
        assert all(inventory[key] == units for key, units in engine.state.inventory_units.items())
        assert all(fulfilled[key] == record.fulfilled_units for key, record in engine.state.demand.items())

    check_physical_movements()
    assert [outcome.status for outcome in engine.retry_failed_events()] == [EconomicEventStatus.COMMITTED]
    close, metrics = engine.run_month()
    check_physical_movements()
    assert close.month == december and metrics.ledger_reconciled and metrics.inventory_reconciled
    assert (metrics.failed_events, metrics.rejected_events) == (1, 0)
    assert sum(j.transaction_id == transaction_id for j in engine.ledger.posted_transactions) == 1
    summary = engine.published_ward_summary(december)
    people = dict(summary.membership.individuals)
    homes = {ref.entity_id: ref.ward_id for ref in engine._spatial_allocation.households}
    firms = {ref.entity_id: ref.ward_id for ref in engine._spatial_allocation.firms}
    assert homes == dict(summary.membership.households)
    assert firms == dict(summary.membership.firms)
    state = engine.state
    assert people == {link.individual_id: homes[link.household_id] for link in state.active_memberships(december)}
    for ward in summary.wards:
        wid = ward.ward_id
        assert (ward.individuals, ward.households, ward.firms) == tuple(
            sum(value == wid for value in lookup.values()) for lookup in (people, homes, firms)
        )
        assert ward.employed_residents == sum(
            people[person] == wid and record.status is EmploymentStatus.EMPLOYED
            for person, record in state.individuals.items()
        )
        assert ward.workplace_jobs == sum(firms[job.firm_id] == wid for job in state.active_employments())
        assert ward.open_positions == sum(firms[item.firm_id] == wid for item in state.vacancies.values()
                                          if item.is_open)


def test_m4_catalog_and_synthetic_population_reconcile_after_month():
    wards = ward_catalog(load_south_study_area())
    assert [w.ward_id for w in wards] == [1, 2, 3, 4, 5, 6, 46, 47]
    engine = MinimalEconomySimulation(EconomyConfig(population=24, firm_count=4, months=1))
    config = AllocationConfig(2026)
    assignment = allocate_wards(engine.state, wards, config)
    assert assignment == allocate_wards(engine.state, wards, config)
    alternative = allocate_wards(engine.state, wards, replace(config, seed=2027))
    assert assignment.households != alternative.households or assignment.firms != alternative.firms
    close, metrics = engine.run_month()
    totals = ward_population(engine.state, close.month, wards, assignment)
    assert sum(row.individuals for row in totals) == 24
    assert sum(row.households for row in totals) == 6
    assert sum(row.firms for row in totals) == 4
    assert sum(row.workplace_jobs for row in totals) == sum(row.employed_residents for row in totals) == metrics.employed
    assert metrics.ledger_reconciled and metrics.inventory_reconciled
    with pytest.raises(ValueError, match="Spatial assignments"):
        ward_population(engine.state, close.month, wards, replace(assignment, firms=assignment.firms[:-1]))
    other = MinimalEconomySimulation(engine.config, spatial_config=alternative.config, spatial_wards=wards)
    alternate_close, alternate_metrics = other.run_month()
    alternate_summary = other.published_ward_summary(alternate_close.month)
    assert alternate_summary.config.seed == 2027
    assert sum(row.individuals for row in alternate_summary.wards) == 24
    assert sum(row.firms for row in alternate_summary.wards) == 4
    assert alternate_metrics.ledger_reconciled and alternate_metrics.inventory_reconciled


def test_weighted_inheritance_density_and_accessibility():
    wards = (Ward(1, 2, 0, 0), Ward(2, None, 300, 400))
    engine = MinimalEconomySimulation(EconomyConfig(population=8, firm_count=2))
    config = AllocationConfig(2026, ((1, 1), (2, 0)), ((1, 0), (2, 1)))
    assignment = allocate_wards(engine.state, wards, config)
    first, second = ward_population(engine.state, engine.config.start_month, wards, assignment)
    assert (first.individuals, first.households, first.firms, second.firms) == (8, 2, 0, 2)
    assert first.density(first.individuals) == 4
    assert first.population_per_km2 == 4
    assert first.firms_per_km2 == 0
    assert second.firms_per_km2 is None
    assert second.density(second.firms) is None
    assert ward_distance_m(*wards) == 500
    assert accessible_vacancies(engine.state, wards, assignment, 499) == {1: 0, 2: 10}
    assert accessible_vacancies(engine.state, wards, assignment, 500) == {1: 10, 2: 10}
    with pytest.raises(ValueError, match="weight"):
        allocate_wards(engine.state, wards, replace(config, household_weights=((1, 1), (3, 1))))


def test_labour_radius_is_inclusive_and_disabled_preserves_outcomes():
    wards = (Ward(1, 2, 0, 0), Ward(2, 1, 300, 400))
    config = EconomyConfig(population=12, firm_count=3, wage_offer_paise=250_000, months=2)
    spatial = AllocationConfig(2026, ((1, 1), (2, 0)), ((1, 0), (2, 1)))
    baseline = MinimalEconomySimulation(config)
    baseline_close, baseline_metrics = baseline.run_month()
    for radius in (None, 500, 499, 0):
        run = MinimalEconomySimulation(config, spatial_config=replace(spatial, labour_radius_m=radius),
                                       spatial_wards=wards)
        close, metrics = run.run_month()
        first = run.published_ward_summary(close.month)
        assert first is not None and first.config.labour_radius_m == radius
        assert sum(ward.open_positions for ward in first.wards) == metrics.vacancies_open
        assert metrics.ledger_reconciled and metrics.inventory_reconciled
        if radius in (None, 500):
            assert metrics.employed == baseline_metrics.employed > 0
            assert close.snapshot.state == baseline_close.snapshot.state
            assert close.metadata.rng_states == baseline_close.metadata.rng_states
            assert run.ledger.posted_transactions == baseline.ledger.posted_transactions
        else:
            assert metrics.employed == 0
        with pytest.raises(FrozenInstanceError):
            first.wards[0].individuals = 0
        later_close, _ = run.run_month()
        assert run.published_ward_summary(close.month) is first
        assert run.published_ward_summary(later_close.month).month != first.month
    for radius in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="radius"):
            replace(spatial, labour_radius_m=radius)


def test_zero_radius_keeps_colocated_firms_and_excludes_cross_ward_firms():
    wards = (Ward(1, 2, 0, 0), Ward(2, 1, 300, 400))
    config = EconomyConfig(population=12, firm_count=2)
    state = MinimalEconomySimulation(config).state
    settings = AllocationConfig(2026, household_weights=((1, 1), (2, 0)), labour_radius_m=0)
    assignment = allocate_wards(state, wards, settings)
    first, second = assignment.firms
    assignment = replace(assignment, firms=(replace(first, ward_id=1), replace(second, ward_id=2)))
    for radius, eligible in ((0, {first.entity_id}), (499, {first.entity_id}),
                             (500, {first.entity_id, second.entity_id})):
        scenario = replace(assignment, config=replace(settings, labour_radius_m=radius))
        result = eligible_firms_by_person(state, config.start_month, wards, scenario)
        assert result.keys() == state.individuals.keys()
        assert all(firms == eligible for firms in result.values())
    unrestricted = replace(assignment, config=replace(settings, labour_radius_m=None))
    assert eligible_firms_by_person(state, config.start_month, wards, unrestricted) is None


def test_same_spatial_seed_and_radius_replay_published_state():
    wards = (Ward(1, 2, 0, 0), Ward(2, 1, 300, 400))
    config = EconomyConfig(population=12, firm_count=3, months=2)
    settings = AllocationConfig(2026, labour_radius_m=0)
    a, b = (MinimalEconomySimulation(config, spatial_config=settings, spatial_wards=wards) for _ in range(2))
    for _ in range(2):
        x, mx = a.run_month()
        y, my = b.run_month()
        assert x.snapshot.state == y.snapshot.state and x.metadata == y.metadata
        assert mx == my
        assert a.published_ward_summary(x.month) == b.published_ward_summary(y.month)


def test_worker_publishes_ward_history_and_dashboard_selects_old_month(monkeypatch):
    from PySide6.QtWidgets import QApplication
    from urbansim_app import simulation_worker
    from urbansim_app.dashboard_views import ConfigurationPanel, EconomicDashboard
    from urbansim_app.exports import simulation_export

    app = QApplication.instance() or QApplication([])
    wards = (Ward(1, 2, 0, 0), Ward(2, 1, 300, 400))
    monkeypatch.setattr("urbansim.geography.spatial_data.load_south_study_area", lambda root: None)
    monkeypatch.setattr(simulation_worker, "ward_catalog", lambda source: wards)
    worker = simulation_worker.SimulationWorker()
    dashboard = EconomicDashboard()
    config = EconomyConfig(population=8, firm_count=2, months=2)
    panel = ConfigurationPanel()
    assert panel.scenarios.modules(config).spatial is None
    panel.scenarios.spatial.setChecked(True)
    assert panel.scenarios.modules(config).spatial.labour_radius_m is None
    panel.scenarios.spatial.controls["limit_labour"][2].setChecked(True)
    modules = panel.scenarios.modules(config)
    assert modules.spatial.labour_radius_m == 1000
    snapshots = []
    worker.month_completed.connect(lambda snapshot, *_: snapshots.append(snapshot))
    worker.initialize(config, None, modules)
    worker.step()
    worker.step()
    dashboard.set_history(snapshots)
    assert "Feb 2026" in dashboard.ward_results.text()
    dashboard.month_selector.setCurrentIndex(0)
    assert "Jan 2026" in dashboard.ward_results.text()
    assert "Feb 2026" not in dashboard.ward_results.text()
    assert snapshots[0].ward_summary.month == snapshots[0].month
    assert sum(row.individuals for row in snapshots[0].ward_summary.wards) == 8
    exported = json.loads(simulation_export(tuple(snapshots), config, None, selected_index=0, modules=modules))
    assert exported["configuration"]["spatial"]["labour_radius_m"] == 1000
    published = snapshots[0].ward_summary
    spatial = exported["months"][0]["ward_summary"]
    assert exported["scope"] == "selected_month" and len(exported["months"]) == 1
    assert spatial["month"] == snapshots[0].month.isoformat()
    assert spatial["method"] == published.method and spatial["provenance"] == published.provenance
    assert spatial["config"]["labour_radius_m"] == 1000
    assert [row["ward_id"] for row in spatial["wards"]] == [1, 2]
    assert "membership" not in spatial
    assert spatial["wards"][0]["population_per_km2"] == published.wards[0].individuals / 2
    assert spatial["wards"][1]["firms_per_km2"] == published.wards[1].firms
    with pytest.raises(FrozenInstanceError):
        published.membership.individuals = ()
    legacy = replace(snapshots[0], ward_summary=replace(published, membership=None))
    dashboard.set_history([legacy])
    dashboard.select_entity_ward(1)
    assert dashboard.people_table.rowCount() == 0
    assert "unavailable" in dashboard.entity_ward_notice.text()
