"""Configured external trade quantities and auditable FX valuation.

Foreign settlement stays in these external-sector records. This module never
creates Ledger entries; later domestic market sales remain ordinary domestic
cash transactions handled by the market settlement path.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from fractions import Fraction
from uuid import UUID

from urbansim.economy.market import proportional_allocation
from urbansim.economy.model import (
    DomainEventRecord,
    EconomyState,
    ExternalTradeConfig,
    ExternalTradeDirection,
    ExternalTradeRecord,
)


def _allocate_evenly(quantity: int, firm_ids: tuple[UUID, ...]) -> tuple[tuple[UUID, int], ...]:
    if quantity <= 0 or not firm_ids:
        return ()
    quotient, remainder = divmod(quantity, len(firm_ids))
    allocations = []
    for index, firm_id in enumerate(firm_ids):
        amount = quotient + (1 if index < remainder else 0)
        if amount:
            allocations.append((firm_id, amount))
    return tuple(allocations)


def _convert_foreign_minor(config: ExternalTradeConfig, foreign_value_minor: int) -> tuple[int, int, int]:
    denominator = (config.foreign_minor_units_per_unit
                   * config.exchange_rate_paise_per_foreign_unit_denominator)
    numerator = foreign_value_minor * config.exchange_rate_paise_per_foreign_unit_numerator
    # Fraction.__round__ implements exact nearest integer, ties to even.
    converted = round(Fraction(numerator, denominator))
    return converted, converted * denominator - numerator, denominator


def plan_trade_record(
    state: EconomyState,
    config: ExternalTradeConfig,
    month: datetime,
    product_id: UUID,
    direction: ExternalTradeDirection,
    demand_units: int,
    event_id: UUID,
    exportable_stock_by_firm: dict[UUID, int] | None = None,
) -> ExternalTradeRecord | None:
    """Plan one direction for a product from current physical state.

    Imports cover only the residual affordable demand after available domestic
    stock, capped by configured external availability. Exports are capped by
    configured external demand and current domestic stock. Firms are allocated
    in UUID order so equal seeded runs never depend on dict insertion order.
    """
    if not isinstance(config, ExternalTradeConfig):
        raise TypeError("config must be ExternalTradeConfig")
    if not isinstance(event_id, UUID):
        raise TypeError("event_id must be a UUID")
    if not isinstance(month, datetime) or month.tzinfo is None or month.utcoffset() is None:
        raise ValueError("trade month must be timezone-aware")
    if (isinstance(demand_units, bool) or not isinstance(demand_units, int)
            or demand_units < 0):
        raise ValueError("demand_units must be a non-negative integer")
    if not isinstance(direction, ExternalTradeDirection):
        raise TypeError("direction must be ExternalTradeDirection")
    if product_id not in state.products:
        raise ValueError("trade references an unknown product")
    if (config.exchange_rate_at.year, config.exchange_rate_at.month) > (month.year, month.month):
        raise ValueError("exchange-rate timestamp cannot be later than the trade month")
    firm_ids = tuple(sorted(
        (firm_id for firm_id, firm in state.firms.items() if firm.product_id == product_id),
        key=lambda item: item.int,
    ))
    if not firm_ids:
        return None
    stock_by_firm = {
        firm_id: state.inventory_units.get((firm_id, product_id), 0)
        for firm_id in firm_ids
    }
    if direction is ExternalTradeDirection.EXPORT and exportable_stock_by_firm is not None:
        stock_by_firm = {
            firm_id: min(stock_by_firm[firm_id], max(0, exportable_stock_by_firm.get(firm_id, 0)))
            for firm_id in firm_ids
        }
    stock = sum(stock_by_firm.values())
    if direction is ExternalTradeDirection.IMPORT:
        quantity = min(config.import_supply_units_per_month, max(0, demand_units - stock))
        unit_price = config.import_price_foreign_minor
        allocations = _allocate_evenly(quantity, firm_ids)
    elif direction is ExternalTradeDirection.EXPORT:
        quantity = min(config.export_demand_units_per_month, stock)
        unit_price = config.export_price_foreign_minor
        apportioned = proportional_allocation(stock_by_firm, quantity)
        allocations = tuple((firm_id, apportioned[firm_id]) for firm_id in firm_ids
                            if apportioned[firm_id])
    else:
        raise TypeError("direction must be ExternalTradeDirection")
    if quantity <= 0:
        return None
    foreign_value = quantity * unit_price
    converted, rounding_difference, denominator = _convert_foreign_minor(config, foreign_value)
    return ExternalTradeRecord(
        event_id, month, direction, product_id,
        state.products[product_id].price_paise, quantity, allocations,
        config.foreign_currency_code, config.foreign_minor_units_per_unit,
        unit_price, foreign_value,
        config.exchange_rate_paise_per_foreign_unit_numerator,
        config.exchange_rate_paise_per_foreign_unit_denominator,
        config.exchange_rate_source, config.exchange_rate_at,
        converted, rounding_difference, denominator, config.rounding_method,
    )


def apply_trade_record(state: EconomyState, record: ExternalTradeRecord) -> EconomyState:
    """Apply only the physical stock movement and append external records."""
    if state.external_sector is None:
        raise ValueError("external sector must be initialized before trading")
    sector = state.external_sector
    if (sector.settlement_currency_code is not None
            and sector.settlement_currency_code != record.foreign_currency_code):
        raise ValueError("the aggregate external position supports one configured currency")
    inventory = dict(state.inventory_units)
    sign = 1 if record.direction is ExternalTradeDirection.IMPORT else -1
    for firm_id, quantity in record.firm_quantities:
        if firm_id not in state.firms or state.firms[firm_id].product_id != record.product_id:
            raise ValueError("trade allocation references an incompatible firm")
        key = (firm_id, record.product_id)
        current = inventory.get(key, 0)
        if sign < 0 and current < quantity:
            raise ValueError("export exceeds firm inventory")
        inventory[key] = current + sign * quantity
    if any(value < 0 for value in inventory.values()):
        raise ValueError("trade cannot create negative inventory")
    event_type = ("external_import" if record.direction is ExternalTradeDirection.IMPORT
                  else "external_export")
    event = DomainEventRecord(
        record.event_id, event_type, record.month,
        (state.external_sector.external_sector_id, record.product_id),
        quantity_units=record.quantity_units, amount_paise=0,
        transaction_id=None, provenance=state.external_sector.provenance,
    )
    sector = replace(
        sector,
        settlement_currency_code=record.foreign_currency_code,
        settlement_position_foreign_minor=(
            sector.settlement_position_foreign_minor
            + record.settlement_position_change_foreign_minor
        ),
    )
    return replace(
        state,
        external_sector=sector,
        inventory_units=inventory,
        external_trade_records=[*state.external_trade_records, record],
        events=[*state.events, event],
    )
