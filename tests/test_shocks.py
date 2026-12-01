from dataclasses import replace
from datetime import datetime, timezone
from uuid import UUID

import pytest

from urbansim.economy import (
    BankingConfig, EconomyConfig, ExternalTradeConfig,
    MinimalEconomySimulation, ShockConfig, ShockKind,
)
from urbansim.economy.model import GovernmentConfig


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def config(**changes):
    values = dict(population=6, firm_count=1, positions_per_firm=2,
                  household_size=3, months=3, start_month=START,
                  production_capacity_per_firm=20)
    values.update(changes)
    return replace(EconomyConfig(), **values)


def shock(kind, magnitude, start=START, duration=1, targets=(), shock_id=1):
    return ShockConfig(UUID(int=shock_id), kind, magnitude, start, duration, tuple(targets))


def month(offset):
    return datetime(2026, offset + 1, 1, tzinfo=timezone.utc)


def test_demand_shock_changes_demand_only_during_configured_months():
    cfg = config(preference_units_min=3, preference_units_max=3)
    baseline = MinimalEconomySimulation(cfg).run()
    shocked = MinimalEconomySimulation(cfg, shocks=(
        shock(ShockKind.DEMAND, 10_000, start=month(1), duration=1),
    )).run()
    jan, feb, mar = shocked.metrics
    assert jan.shock_applications == () and len(feb.shock_applications) == 1 and mar.shock_applications == ()
    assert feb.markets[0].aggregate_demand_units == 36
    assert baseline.metrics[1].markets[0].aggregate_demand_units == 18


def test_supply_and_financial_shocks_reduce_production_and_affordable_demand():
    cfg = config()
    baseline = MinimalEconomySimulation(cfg).run()
    supply = MinimalEconomySimulation(cfg, shocks=(shock(ShockKind.SUPPLY, -10_000),)).run()
    financial = MinimalEconomySimulation(cfg, shocks=(shock(ShockKind.FINANCIAL, -10_000),)).run()
    assert sum(e.quantity_units for e in supply.final_state.events
               if e.event_type == "production" and e.month == START) == 0
    assert sum(e.quantity_units for e in baseline.final_state.events if e.event_type == "production") >= 0
    assert financial.metrics[0].markets[0].aggregate_demand_units == 0
    assert financial.final_state.individuals == baseline.final_state.individuals


def test_simultaneous_shocks_are_ordered_recorded_and_reproducible():
    cfg = config()
    shocks = (
        shock(ShockKind.DEMAND, 5_000, duration=2, shock_id=3),
        shock(ShockKind.SUPPLY, -2_500, duration=2, shock_id=2),
        shock(ShockKind.FINANCIAL, -1_000, duration=2, shock_id=1),
    )
    first = MinimalEconomySimulation(cfg, shocks=shocks).run()
    second = MinimalEconomySimulation(cfg, shocks=tuple(reversed(shocks))).run()
    assert first.final_state.shock_applications == second.final_state.shock_applications
    assert first.metrics == second.metrics
    assert first.posted_transactions == second.posted_transactions
    assert first.final_state.events == second.final_state.events
    assert all(len(item.shock_applications) == 3 for item in first.metrics[:2])
    assert first.metrics[2].shock_applications == ()
    assert all(event.transaction_id is None for event in first.final_state.events
               if event.event_type == "shock-application")


def test_empty_shocks_preserve_default_run_and_invalid_configurations_reject():
    cfg = config()
    ordinary = MinimalEconomySimulation(cfg).run()
    empty = MinimalEconomySimulation(cfg, shocks=()).run()
    assert ordinary.final_state == empty.final_state
    assert ordinary.metrics == empty.metrics
    assert ordinary.posted_transactions == empty.posted_transactions
    assert ordinary.event_history == empty.event_history
    with pytest.raises(ValueError, match="duration_months"):
        shock(ShockKind.DEMAND, 1, duration=0)
    with pytest.raises(ValueError, match="reduce availability"):
        shock(ShockKind.SUPPLY, 100)
    with pytest.raises(ValueError, match="unique"):
        MinimalEconomySimulation(cfg, shocks=(shock(ShockKind.DEMAND, 1), shock(ShockKind.SUPPLY, -1)))


def test_targeted_shock_rejects_unknown_agent_ids():
    with pytest.raises(ValueError, match="target does not match"):
        MinimalEconomySimulation(config(), shocks=(
            shock(ShockKind.SUPPLY, -1, targets=(UUID(int=999),)),
        ))


def test_shocks_integrate_with_banking_government_and_trade_without_shock_journals():
    cfg = config(months=1)
    bank = BankingConfig(100_000, 0, 2, 1, 365, 10_000, 0, 1, False)
    government = GovernmentConfig(wage_tax_rate_basis_points=500)
    trade = ExternalTradeConfig("USD", 100, 8_000, 1, "test rate", START,
                                100, 100, 20, 0)
    sim = MinimalEconomySimulation(
        cfg, banking_config=bank, government_config=government,
        external_trade_config=trade,
        shocks=(shock(ShockKind.DEMAND, 5_000), shock(ShockKind.SUPPLY, -2_500, shock_id=2)),
    )
    sim.run_month()
    assert sim.metrics[0].ledger_reconciled and sim.metrics[0].inventory_reconciled
    assert sim.metrics[0].government_actual is not None
    assert sim.metrics[0].external_trade is not None
    assert len(sim.metrics[0].shock_applications) == 2
    shock_events = [item for item in sim.state.events if item.event_type == "shock-application"]
    assert shock_events and all(item.transaction_id is None and item.amount_paise == 0 for item in shock_events)
