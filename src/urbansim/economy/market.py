"""Demand formation, proportional shortage allocation, and fulfilment plans."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from urbansim.economy.model import DemandRecord, DomainEventRecord, EconomyState, SyntheticProvenance


@dataclass(frozen=True, slots=True)
class SalePlan:
    individual_id: UUID
    firm_id: UUID
    product_id: UUID
    quantity_units: int
    amount_paise: int


@dataclass(frozen=True, slots=True)
class SaleFirmReference:
    provenance: SyntheticProvenance


@dataclass(slots=True)
class SalePreparationState:
    """The portion of the economy that sale preparation reads and updates."""

    inventory_units: dict[tuple[UUID, UUID], int]
    demand: dict[UUID, DemandRecord]
    events: list[DomainEventRecord]
    firms: dict[UUID, SaleFirmReference]


def sale_cash_rejection(cash_paise: int, amount_paise: int) -> str | None:
    return "buyer has insufficient cash for sale" if cash_paise < amount_paise else None


def form_demand(state: EconomyState, month: datetime, cash_balances: dict[UUID, int]) -> dict[UUID, DemandRecord]:
    """Record autonomous preferred quantities bounded by each buyer's cash."""
    product = next(iter(state.products.values()))
    demand: dict[UUID, DemandRecord] = {}
    for individual_id, person in sorted(state.individuals.items(), key=lambda item: item[0].int):
        preferred = person.preferred_units_per_month
        affordable = max(0, cash_balances.get(person.cash_account_id, 0) // product.price_paise)
        demand[individual_id] = DemandRecord(
            individual_id, product.product_id, month, preferred,
            min(preferred, affordable), provenance=person.provenance,
        )
    return demand


def proportional_allocation(requests: dict[UUID, int], supply_units: int) -> dict[UUID, int]:
    """Allocate integer units proportionally, with UUID largest-remainder ties."""
    if isinstance(supply_units, bool) or not isinstance(supply_units, int) or supply_units < 0:
        raise ValueError("supply_units must be a non-negative integer")
    if any(isinstance(q, bool) or not isinstance(q, int) or q < 0 for q in requests.values()):
        raise ValueError("requests must contain non-negative integer quantities")
    total = sum(requests.values())
    if total == 0:
        return {key: 0 for key in requests}
    allocated_total = min(total, supply_units)
    result: dict[UUID, int] = {}
    remainders: dict[UUID, int] = {}
    for identifier, request in requests.items():
        numerator = allocated_total * request
        result[identifier], remainders[identifier] = divmod(numerator, total)
    remaining = allocated_total - sum(result.values())
    order = sorted(requests, key=lambda identifier: (-remainders[identifier], identifier.int))
    for identifier in order[:remaining]:
        result[identifier] += 1
    if any(result[key] > requests[key] for key in requests):
        raise AssertionError("proportional allocation exceeded a request")
    return result


def plan_sales(state: EconomyState) -> tuple[SalePlan, ...]:
    if not state.products:
        return ()
    product = next(iter(state.products.values()))
    supply = sum(
        state.inventory_units.get((firm_id, product.product_id), 0)
        for firm_id in state.firms
    )
    requests = {
        person_id: max(0, record.affordable_units - record.fulfilled_units)
        for person_id, record in state.demand.items()
    }
    allocated = proportional_allocation(requests, supply)
    remaining = {
        firm_id: state.inventory_units.get((firm_id, product.product_id), 0)
        for firm_id in state.firms
    }
    plans: list[SalePlan] = []
    firms = iter(sorted(remaining, key=lambda identifier: identifier.int))
    firm_id = next(firms, None)
    for person_id in sorted(allocated, key=lambda identifier: identifier.int):
        units_left = allocated[person_id]
        while units_left and firm_id is not None:
            units = min(units_left, remaining[firm_id])
            if units:
                plans.append(SalePlan(
                    person_id, firm_id, product.product_id, units,
                    units * product.price_paise,
                ))
                remaining[firm_id] -= units
                units_left -= units
            if remaining[firm_id] == 0:
                firm_id = next(firms, None)
        if units_left:
            raise AssertionError("market allocation exceeds available firm inventory")
    return tuple(plans)


def apply_sale[State: (EconomyState, SalePreparationState)](
    state: State, plan: SalePlan, month: datetime, event_id: UUID, transaction_id: UUID,
) -> State:
    key = (plan.firm_id, plan.product_id)
    available = state.inventory_units.get(key, 0)
    if plan.quantity_units <= 0 or available < plan.quantity_units:
        raise ValueError("sale quantity exceeds available inventory")
    inventory = dict(state.inventory_units)
    inventory[key] = available - plan.quantity_units
    demand = dict(state.demand)
    record = demand.get(plan.individual_id)
    if record is None or record.fulfilled_units + plan.quantity_units > record.affordable_units:
        raise ValueError("sale exceeds buyer's affordable demand")
    demand[plan.individual_id] = replace(
        record, fulfilled_units=record.fulfilled_units + plan.quantity_units,
    )
    events = [*state.events, DomainEventRecord(
        event_id, "sale", month,
        (plan.individual_id, plan.firm_id, plan.product_id),
        plan.quantity_units, plan.amount_paise, transaction_id,
        state.firms[plan.firm_id].provenance,
    )]
    return replace(state, inventory_units=inventory, demand=demand, events=events)
