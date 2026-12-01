"""Fixed-proportions labour-input production and physical stock accounting."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from urbansim.economy.model import DomainEventRecord, EconomyState


def output_units(state: EconomyState, firm_id: UUID) -> int:
    """Compute feasible output from employed hours and a fixed recipe ratio."""
    firm = state.firms[firm_id]
    effective_hours = sum(
        employment.hours_per_month
        * state.individuals[employment.individual_id].productivity_permille
        // 1_000
        for employment in state.active_employments()
        if employment.firm_id == firm_id
    )
    return min(firm.capacity_units_per_month, effective_hours // firm.labour_hours_per_unit)


def apply_production(
    state: EconomyState, firm_id: UUID, month: datetime, event_id: UUID,
    output_multiplier_basis_points: int = 10_000,
) -> EconomyState:
    if isinstance(output_multiplier_basis_points, bool) or not isinstance(output_multiplier_basis_points, int) or output_multiplier_basis_points < 0:
        raise ValueError("output multiplier must be a non-negative integer basis-point value")
    feasible_output = output_units(state, firm_id)
    produced = min(feasible_output, feasible_output * output_multiplier_basis_points // 10_000)
    firm = state.firms[firm_id]
    key = (firm_id, firm.product_id)
    inventory = dict(state.inventory_units)
    inventory[key] = inventory.get(key, 0) + produced
    events = [*state.events, DomainEventRecord(
        event_id, "production", month, (firm_id,), quantity_units=produced,
        provenance=firm.provenance,
    )]
    return replace(state, inventory_units=inventory, events=events)
