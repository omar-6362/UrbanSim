from dataclasses import fields

from urbansim.economy.experiments import run_adaptation_comparison
from urbansim.economy.model import EconomyConfig


def scenario_config():
    return EconomyConfig(
        seed=2026,
        population=8,
        firm_count=2,
        positions_per_firm=2,
        household_size=4,
        months=12,
        production_capacity_per_firm=2,
    )


def test_m54_paired_runs_reproduce_and_adaptation_changes_demand_trajectory():
    first = run_adaptation_comparison(scenario_config())
    repeated = run_adaptation_comparison(scenario_config())

    assert first == repeated
    assert first.initial_conditions_matched
    assert len(first.months) == 12
    assert first.control_config.seed == first.adaptive_config.seed == 2026
    assert first.control_config.adaptive_behavior_enabled is False
    assert first.adaptive_config.adaptive_behavior_enabled is True
    assert [field.name for field in fields(first.control_config) if getattr(first.control_config, field.name) != getattr(first.adaptive_config, field.name)] == ["adaptive_behavior_enabled"]

    updates = [item for month in first.months for item in month.adaptive_updates]
    assert updates
    assert all(item.new_value == item.previous_value - 1 for item in updates)
    assert all(item.update_month == first.months[item.update_month.month - 1].month for item in updates)
    assert first.months[0].control_demand == first.months[0].adaptive_demand
    assert first.months[1].control_demand != first.months[1].adaptive_demand
    assert first.trajectories_differ
    assert all(
        month.control_metrics.ledger_reconciled
        and month.adaptive_metrics.ledger_reconciled
        and month.control_metrics.inventory_reconciled
        and month.adaptive_metrics.inventory_reconciled
        for month in first.months
    )


def test_m54_report_contains_existing_economic_and_demand_measures():
    report = run_adaptation_comparison(scenario_config())
    month = report.months[-1]
    assert month.control_demand.desired_units >= month.control_demand.affordable_units
    assert month.adaptive_demand.desired_units >= month.adaptive_demand.affordable_units
    assert month.control_demand.unmet_affordable_units == (
        month.control_demand.affordable_units - month.control_demand.fulfilled_units
    )
    assert month.adaptive_demand.unmet_affordable_units == (
        month.adaptive_demand.affordable_units - month.adaptive_demand.fulfilled_units
    )
    assert month.control_metrics.firms
    assert month.adaptive_metrics.individuals
    assert month.control_metrics.ledger_reconciled and month.adaptive_metrics.ledger_reconciled
