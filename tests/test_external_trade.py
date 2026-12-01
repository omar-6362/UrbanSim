from dataclasses import replace
from datetime import datetime, timezone
from fractions import Fraction
from uuid import UUID

import pytest

from urbansim.economy import (
    BankingConfig,
    EconomyConfig,
    EconomyInvariantError,
    ExternalTradeConfig,
    ExternalTradeDirection,
    MinimalEconomySimulation,
)
from urbansim.economy.initialization import initialize_economy
from urbansim.economy.model import DynamicPriceConfig
from urbansim.economy.trade import plan_trade_record
from urbansim.economy.model import GovernmentConfig
import urbansim.economy.simulation as simulation_module


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def economy_config(**changes):
    base = replace(
        EconomyConfig(), population=6, firm_count=2, positions_per_firm=1,
        household_size=3, months=2, start_month=START,
        production_capacity_per_firm=0,
    )
    return replace(base, **changes)


def trade_config(**changes):
    base = ExternalTradeConfig(
        "USD", 100, 8_000, 1, "configured synthetic rate", START,
        125, 150, 100, 100,
    )
    return replace(base, **changes)


def banking_config():
    return BankingConfig(
        firm_credit_limit_paise=1_000_000,
        annual_interest_rate_basis_points=0,
        maturity_months=2,
        repayment_day_of_month=1,
        day_count_basis=365,
        affordability_share_basis_points=10_000,
        minimum_reserve_ratio_basis_points=0,
        default_after_missed_installments=1,
        accrue_interest_after_default=False,
    )


def seed_opening_inventory(sim, firm_id, product_id, quantity):
    sim.event_transactions.execute_event(
        UUID(int=999), "test-opening-inventory",
        lambda state: replace(
            state,
            inventory_units={**state.inventory_units, (firm_id, product_id): quantity},
        ),
        validate=lambda: None,
    )
    sim.scheduler.state = sim.state


def test_imports_are_affordable_demand_limited_and_stay_outside_domestic_ledger():
    sim = MinimalEconomySimulation(
        economy_config(months=1), external_trade_config=trade_config(import_supply_units_per_month=3),
    )
    assert sim.initial.state.external_sector.settlement_position_foreign_minor == 0
    assert sim.initial.state.external_sector.account_ids == ()
    assert sim.initial.state.external_trade_records == []
    sim.run_month()

    imports = [item for item in sim.state.external_trade_records
               if item.direction is ExternalTradeDirection.IMPORT]
    metrics = sim.metrics[0].external_trade
    affordable = sum(item.affordable_units for item in sim.state.demand.values())
    assert sum(item.quantity_units for item in imports) == min(3, affordable)
    assert metrics is not None
    assert metrics.imports_quantity_units == min(3, affordable)
    assert metrics.import_value_foreign_minor == metrics.imports_quantity_units * 125
    assert metrics.import_converted_value_paise == metrics.imports_quantity_units * 10_000
    assert metrics.net_settlement_change_foreign_minor == metrics.import_value_foreign_minor
    assert sim.state.external_sector.settlement_position_foreign_minor == metrics.import_value_foreign_minor
    assert all(event.transaction_id is None and event.amount_paise == 0
               for event in sim.state.events if event.event_type == "external_import")
    imports_at = min(index for index, event in enumerate(sim.state.events)
                     if event.event_type == "external_import")
    sales_at = [index for index, event in enumerate(sim.state.events) if event.event_type == "sale"]
    assert not sales_at or imports_at < min(sales_at)
    assert all(item.inventory_reconciled and item.ledger_reconciled for item in sim.metrics)
    sim.ledger.assert_invariants()


def test_imports_cover_only_demand_above_existing_domestic_stock():
    sim = MinimalEconomySimulation(
        economy_config(months=1),
        external_trade_config=trade_config(
            import_supply_units_per_month=100, export_demand_units_per_month=0,
        ),
    )
    firm_id = min(sim.state.firms, key=lambda item: item.int)
    product_id = sim.state.firms[firm_id].product_id
    seed_opening_inventory(sim, firm_id, product_id, 5)
    sim.run_month()

    affordable = sum(item.affordable_units for item in sim.state.demand.values())
    imported = sum(item.quantity_units for item in sim.state.external_trade_records
                   if item.direction is ExternalTradeDirection.IMPORT)
    assert imported == max(0, affordable - 5)
    assert sim.metrics[0].inventory_reconciled


def test_exports_reduce_domestic_inventory_without_creating_ledger_money():
    config = economy_config(months=1, preference_units_min=0, preference_units_max=0)
    trade = trade_config(import_supply_units_per_month=0, export_demand_units_per_month=2)
    sim = MinimalEconomySimulation(config, external_trade_config=trade)
    baseline = MinimalEconomySimulation(config)
    firm_id = min(sim.state.firms, key=lambda item: item.int)
    product_id = sim.state.firms[firm_id].product_id
    seed_opening_inventory(sim, firm_id, product_id, 4)
    seed_opening_inventory(baseline, firm_id, product_id, 4)

    sim.run_month()
    baseline.run_month()

    record = next(item for item in sim.state.external_trade_records
                  if item.direction is ExternalTradeDirection.EXPORT)
    assert record.quantity_units == 2
    assert sim.state.external_sector.settlement_position_foreign_minor == -record.foreign_value_minor
    assert sim.state.inventory_units[(firm_id, product_id)] == 2
    assert sim.metrics[0].external_trade.exports_quantity_units == 2
    assert sim.metrics[0].external_trade.export_converted_value_paise == record.converted_value_paise
    assert sim.metrics[0].inventory_reconciled
    assert sim.ledger.posted_transactions == baseline.ledger.posted_transactions
    assert all(event.transaction_id is None and event.amount_paise == 0
               for event in sim.state.events if event.event_type == "external_export")


def test_fx_conversion_records_precision_source_and_half_even_rounding():
    initial = initialize_economy(economy_config(months=1), include_m3_foundation=True)
    config = trade_config(
        import_price_foreign_minor=1,
        import_supply_units_per_month=3,
        export_demand_units_per_month=0,
        exchange_rate_paise_per_foreign_unit_numerator=50,
    )
    product_id = next(iter(initial.state.products))
    record = plan_trade_record(
        initial.state, config, START, product_id, ExternalTradeDirection.IMPORT,
        demand_units=3, event_id=UUID(int=1),
    )
    assert record is not None
    assert record.foreign_value_minor == 3
    assert record.converted_value_paise == 2  # exact 1.5 paise rounds to even
    assert record.rounding_difference_numerator == 50
    assert record.conversion_denominator == 100
    assert record.exchange_rate_source == "configured synthetic rate"
    assert record.exchange_rate_at == START


def test_trade_supply_is_recorded_after_trade_and_sets_next_month_price():
    config = economy_config(
        preference_units_min=5, preference_units_max=5,
        dynamic_price_config=DynamicPriceConfig(100, 1, 1_000, 50_000, START),
    )
    trade = trade_config(import_supply_units_per_month=2, export_demand_units_per_month=0)
    sim = MinimalEconomySimulation(
        config, external_trade_config=trade,
        banking_config=banking_config(),
        government_config=GovernmentConfig(wage_tax_rate_basis_points=500),
    )
    sim.run()

    product_id = next(iter(sim.state.products))
    first = sim.state.price_history[START][product_id]
    first_month_trade = next(item for item in sim.state.external_trade_records if item.month == START)
    second_month = sim._month_at(1)
    second = sim.state.price_history[second_month][product_id]
    assert first_month_trade.domestic_unit_price_paise == first.nominal_price_paise
    assert first.supply_units == 2  # no production; the two imports are included
    assert first.demand_units > first.supply_units
    denominator = max(first.supply_units, config.dynamic_price_config.supply_epsilon_units)
    expected = round(Fraction(
        first.nominal_price_paise
        * (10_000 * denominator + 100 * (first.demand_units - first.supply_units)),
        10_000 * denominator,
    ))
    assert second.nominal_price_paise == min(50_000, max(1_000, expected))
    for sale in (item for item in sim.state.events if item.event_type == "sale"):
        observation = sim.state.price_history[sale.month][sale.entity_ids[2]]
        assert sale.amount_paise == sale.quantity_units * observation.nominal_price_paise
    assert all(metric.government_actual is not None for metric in sim.metrics)
    assert all(metric.external_trade is not None for metric in sim.metrics)
    assert all(metric.inventory_reconciled and metric.ledger_reconciled for metric in sim.metrics)


def test_external_trade_and_m3_integration_are_reproducible():
    config = economy_config(months=2, preference_units_min=4, preference_units_max=4)
    trade = trade_config(import_supply_units_per_month=4, export_demand_units_per_month=1)

    def run():
        return MinimalEconomySimulation(
            config, external_trade_config=trade,
            banking_config=banking_config(),
            government_config=GovernmentConfig(wage_tax_rate_basis_points=500),
        ).run()

    first, second = run(), run()
    assert first.external_trade_config == trade
    assert second.external_trade_config == trade
    assert first.final_state.external_trade_records == second.final_state.external_trade_records
    assert first.final_state.external_sector == second.final_state.external_sector
    assert first.final_state.price_history == second.final_state.price_history
    assert first.final_state.events == second.final_state.events
    assert first.metrics == second.metrics
    assert first.posted_transactions == second.posted_transactions
    assert first.event_history == second.event_history


def test_failed_import_application_is_atomic_and_retryable(monkeypatch):
    sim = MinimalEconomySimulation(
        economy_config(
            months=1,
            dynamic_price_config=DynamicPriceConfig(100, 1, 1_000, 50_000, START),
        ),
        external_trade_config=trade_config(import_supply_units_per_month=2),
    )
    original = simulation_module.apply_trade_record

    def fail_after_candidate(state, record):
        original(state, record)
        raise RuntimeError("injected external import preparation failure")

    with monkeypatch.context() as context:
        context.setattr(simulation_module, "apply_trade_record", fail_after_candidate)
        with pytest.raises(EconomyInvariantError, match="monthly close blocked"):
            sim.run_month()

    assert sim.state.external_trade_records == []
    assert all(quantity == 0 for quantity in sim.state.inventory_units.values())
    assert sim.retryable_event_ids
    outcomes = sim.retry_failed_events()
    assert len(outcomes) == 1 and outcomes[0].status.value == "committed"
    assert sum(item.quantity_units for item in sim.state.external_trade_records) == 2
    assert sum(item.fulfilled_units for item in sim.state.demand.values()) == 2
    product_id = next(iter(sim.state.products))
    assert sim.state.price_history[START][product_id].supply_units == 2
    _, metrics = sim.run_month()
    assert metrics.inventory_reconciled


def test_external_trade_is_disabled_on_the_m2_default_path():
    sim = MinimalEconomySimulation(economy_config(months=1))
    sim.run_month()
    assert sim.state.external_sector is None
    assert sim.state.external_trade_records == []
    assert sim.metrics[0].external_trade is None


def test_external_trade_configuration_rejects_untraceable_or_impossible_values():
    with pytest.raises(ValueError, match="foreign_currency_code"):
        trade_config(foreign_currency_code="usd")
    with pytest.raises(ValueError, match="positive foreign unit price"):
        trade_config(import_price_foreign_minor=0)
    with pytest.raises(ValueError, match="timezone-aware"):
        trade_config(exchange_rate_at=datetime(2026, 1, 1))
    with pytest.raises(ValueError, match="later than the first trade month"):
        MinimalEconomySimulation(
            economy_config(months=1),
            external_trade_config=trade_config(exchange_rate_at=datetime(2026, 2, 1, tzinfo=timezone.utc)),
        )
