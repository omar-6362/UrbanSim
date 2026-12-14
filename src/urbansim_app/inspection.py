"""Bounded read-only projections from a worker-owned simulation."""

from dataclasses import dataclass
from datetime import datetime
from itertools import islice
from uuid import UUID

from urbansim.finance.money import format_inr


@dataclass(frozen=True, slots=True)
class DetailRequest:
    run_id: str
    month: datetime
    kind: str
    entity_id: UUID
    selection: int


def entity_detail(state, request: DetailRequest) -> str:
    """Project one entity at the latest published close."""
    entity_id, month = request.entity_id, request.month
    rows = [f"Latest month close: {month:%Y-%m}"]
    if request.kind == "individual":
        person = state.individuals.get(entity_id)
        if person is None:
            return "Individual is unavailable."
        rows += [f"Employment status: {person.status.value}", f"Cash account: {person.cash_account_id}",
                 f"Skill: {person.skill_category} · productivity: {person.productivity_permille} per mille",
                 f"Reservation wage: {format_inr(person.reservation_wage_paise)}/month · "
                 f"Available hours: {person.hours_available_per_month}/month"]
        employment = next((x for x in state.employments.values()
                           if x.individual_id == entity_id and x.ended_at is None), None)
        if employment:
            rows += [f"Employer: {employment.firm_id}", f"Position: {employment.vacancy_id}",
                     f"Contract wage per month: {format_inr(employment.wage_paise_per_month)}"]
        rows.extend(f"Household: {x.household_id} (membership {x.membership_id})" for x in islice(
            (x for x in state.memberships.values() if x.individual_id == entity_id and x.active_at(month)), 10))
        demand = state.demand.get(entity_id)
        if demand and demand.month == month:
            rows.append(f"Desired / affordable / fulfilled units: {demand.desired_units} / "
                        f"{demand.affordable_units} / {demand.fulfilled_units}")
    elif request.kind == "household":
        household = state.households.get(entity_id)
        if household is None:
            return "Household is unavailable."
        rows.append(f"Cash account: {household.cash_account_id}")
        members = (x for x in state.memberships.values() if x.household_id == entity_id and x.active_at(month))
        rows.extend(f"Member: {x.individual_id} (membership {x.membership_id})" for x in islice(members, 10))
        contributions = (x for x in state.contributions if x.household_id == entity_id and x.month == month)
        rows.extend(f"Contribution: {x.individual_id}, {format_inr(x.amount_paise)}" for x in islice(contributions, 10))
        arrangements = (x for x in state.expense_arrangements.values() if x.household_id == entity_id)
        for arrangement in islice(arrangements, 5):
            rows.append(f"Expense arrangement: {arrangement.arrangement_id}, {arrangement.category}")
            rows.extend(f"  {x.individual_id}: {x.share_basis_points} bp" for x in arrangement.member_shares[:10])
    elif request.kind == "firm":
        firm = state.firms.get(entity_id)
        if firm is None:
            return "Firm is unavailable."
        open_count = total = 0
        for vacancy in state.vacancies.values():
            if vacancy.firm_id == entity_id:
                total += 1
                open_count += vacancy.is_open
        rows += [f"Positions: {total}, open: {open_count}",
                 f"Capacity: {firm.capacity_units_per_month} units/month",
                 f"Production recipe: {firm.labour_hours_per_unit} labour hours/unit · "
                 f"Wage offer: {format_inr(firm.wage_offer_paise)}/month",
                 f"Product: {firm.product_id} · closing stock: "
                 f"{state.inventory_units.get((entity_id, firm.product_id), 0)} units",
                 f"Cash account: {firm.cash_account_id}", f"Sales account: {firm.sales_income_account_id}"]
        employees = (x for x in state.employments.values() if x.firm_id == entity_id and x.ended_at is None)
        rows.extend(f"Employee: {x.individual_id}, position: {x.vacancy_id}" for x in islice(employees, 10))
    else:
        return "Unknown entity type."
    entries = (x for x in reversed(state.events) if x.month == month and entity_id in x.entity_ids)
    for event in islice(entries, 10):
        value = f", {format_inr(event.amount_paise)}" if event.amount_paise else ""
        units = f", {event.quantity_units} units" if event.quantity_units else ""
        rows.append(f"{event.event_type}: {event.event_id}"
                    + value + units
                    + (f" (journal {event.transaction_id})" if event.transaction_id else ""))
    rows.append("Detail lists show up to 10 entries each (5 expense arrangements).")
    return "\n".join(rows)


def closed_entity_detail(state, request: DetailRequest) -> str:
    """Read the engine's existing frozen projection for an older close."""
    key, kind, month = str(request.entity_id), request.kind, request.month.isoformat()
    rows = [f"Historical month close: {request.month:%Y-%m}"]
    if kind == "individual":
        person = next((item for item in state["individuals"] if item[0] == key), None)
        if person is not None:
            _, skill, productivity, reservation_wage, available_hours, preferred_units, cash, *_ = person
            rows.append(f"Skill: {skill} · productivity: {productivity} per mille · cash account: {cash}")
            rows.append(f"Reservation wage: {format_inr(reservation_wage)}/month · available hours: {available_hours}/month · "
                        f"preference at close: {preferred_units} units")
        for _, employer, wage in islice((item for item in state["employments"] if item[0] == key), 10):
            rows.append(f"Employer: {employer} · contract wage: {format_inr(wage)}/month")
        demand = next((item for item in state["demand"] if item[0] == key and item[2] == month), None)
        if demand is not None:
            _, product, _, desired, affordable, fulfilled = demand
            rows.append(f"Product {product} · desired / affordable / fulfilled units: {desired} / {affordable} / {fulfilled}")
    elif kind == "firm":
        firm = next((item for item in state["firms"] if item[0] == key), None)
        if firm is not None:
            _, product, capacity, hours, wage_offer, cash, *_ = firm
            rows.append(f"Product: {product} · capacity: {capacity} units/month · recipe: {hours} labour hours/unit · "
                        f"wage offer: {format_inr(wage_offer)}/month · cash account: {cash}")
        for person, _, wage in islice((item for item in state["employments"] if item[1] == key), 10):
            rows.append(f"Employee: {person} · contract wage: {format_inr(wage)}/month")
        for _, product, quantity in islice((item for item in state["inventory"] if item[0] == key), 10):
            rows.append(f"Closing stock: {quantity} units · product {product}")
    if kind in {"individual", "household"}:
        index = 0 if kind == "household" else 1
        memberships = (item for item in state["memberships"] if item[index] == key)
        for household, person, joined, left, *_ in islice(memberships, 10):
            rows.append(f"Membership: {person} → {household} · joined {joined} · left {left or 'open at close'}")
        contributions = (item for item in state["contributions"] if item[index] == key and item[2] == month)
        for household, person, _, amount in islice(contributions, 10):
            rows.append(f"Contribution: {person} → {household} · {format_inr(amount)}")
    if kind == "household":
        arrangements = (item for item in state["expense_arrangements"] if item[1] == key)
        for arrangement, _, category, shares in islice(arrangements, 5):
            shares_text = ", ".join(f"{person}: {share} bp" for person, share in shares[:10])
            rows.append(f"Expense arrangement: {arrangement} · {category} · {shares_text}")
    events = (item for item in state["economic_events"] if item[2] == month and key in item[3])
    for event, event_type, _, _, quantity, amount, journal in islice(events, 10):
        rows.append(f"{event_type}: {event} · {quantity} units · {format_inr(amount)} · journal {journal or 'none'}")
    if len(rows) == 1:
        rows.append("No matching detail was recorded in this close.")
    rows.append("Up to 10 records per group (5 expense arrangements). The table shows published monthly totals.")
    return "\n".join(rows)


@dataclass(frozen=True, slots=True)
class EventDiagnostic:
    event_id: UUID
    event_type: str
    status: str
    reason: str
    transaction_id: UUID | None
    retry_eligible: bool


def event_diagnostics(simulation, month: datetime) -> tuple[EventDiagnostic, ...]:
    failures = tuple(islice((x for x in simulation.event_failures if x.month == month), 25))
    if not failures:
        return ()
    ids = {x.event_id for x in failures}
    outcomes = {x.event_id: x for x in simulation.event_transactions.outcomes if x.event_id in ids}
    retryable = set(simulation.retryable_event_ids)
    return tuple(EventDiagnostic(
        x.event_id, x.event_type, x.status.value, x.reason[:1000],
        outcomes[x.event_id].transaction_id if x.event_id in outcomes else None,
        x.event_id in retryable,
    ) for x in failures)
