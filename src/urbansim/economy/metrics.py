"""Period metrics derived from committed economy state and Ledger records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from urbansim.economy.model import EconomyState, EmploymentStatus
from urbansim.finance import EntrySide, Ledger, TransactionStatus
from urbansim.simulation.scheduler import ReproducibilityMetadata


@dataclass(frozen=True, slots=True)
class IndividualMetrics:
    individual_id: UUID
    income_paise: int
    consumption_paise: int
    closing_cash_paise: int
    net_saving_paise: int


@dataclass(frozen=True, slots=True)
class HouseholdMetrics:
    household_id: UUID
    active_members: int
    contributions_paise: int
    shared_expenses_paise: int
    closing_cash_paise: int


@dataclass(frozen=True, slots=True)
class FirmMetrics:
    firm_id: UUID
    production_units: int
    sales_units: int
    closing_inventory_units: int
    revenue_paise: int
    wage_cost_paise: int
    profit_paise: int
    closing_cash_paise: int


@dataclass(frozen=True, slots=True)
class ProductMarketMetrics:
    product_id: UUID
    price_paise: int
    aggregate_demand_units: int
    fulfilled_units: int
    unmet_demand_units: int


@dataclass(frozen=True, slots=True)
class MonthlyMetrics:
    month: datetime
    population: int
    employed: int
    unemployed: int
    vacancies_open: int
    individuals: tuple[IndividualMetrics, ...]
    households: tuple[HouseholdMetrics, ...]
    firms: tuple[FirmMetrics, ...]
    markets: tuple[ProductMarketMetrics, ...]
    ledger_reconciled: bool
    inventory_reconciled: bool
    failed_events: int
    rejected_events: int
    metadata: ReproducibilityMetadata
    configuration_version: str


def build_monthly_metrics(
    state: EconomyState,
    ledger: Ledger,
    month: datetime,
    opening_cash: dict[UUID, int],
    opening_inventory: dict[tuple[UUID, UUID], int],
    metadata: ReproducibilityMetadata,
    failed_events: int,
    rejected_events: int,
    configuration_version: str,
) -> MonthlyMetrics:
    next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    period_tx = tuple(
        tx for tx in ledger.posted_transactions
        if month <= tx.effective_at < next_month
    )

    incomes: dict[UUID, int] = {}
    consumption: dict[UUID, int] = {}
    revenue: dict[UUID, int] = {}
    wages: dict[UUID, int] = {}
    for person in state.individuals.values():
        incomes[person.individual_id] = 0
        consumption[person.individual_id] = 0
    for firm in state.firms.values():
        revenue[firm.firm_id] = 0
        wages[firm.firm_id] = 0
    income_owner = {item.wage_income_account_id: key for key, item in state.individuals.items()}
    consumption_owner = {item.consumption_expense_account_id: key for key, item in state.individuals.items()}
    revenue_owner = {item.sales_income_account_id: key for key, item in state.firms.items()}
    wage_owner = {item.wage_expense_account_id: key for key, item in state.firms.items()}
    for tx in period_tx:
        if tx.status is not TransactionStatus.POSTED:
            continue
        for entry in tx.entries:
            if entry.side is EntrySide.CREDIT and entry.account_id in income_owner:
                key = income_owner[entry.account_id]
                incomes[key] += entry.amount_paise
            if entry.side is EntrySide.DEBIT and entry.account_id in consumption_owner:
                key = consumption_owner[entry.account_id]
                consumption[key] += entry.amount_paise
            if entry.side is EntrySide.CREDIT and entry.account_id in revenue_owner:
                key = revenue_owner[entry.account_id]
                revenue[key] += entry.amount_paise
            if entry.side is EntrySide.DEBIT and entry.account_id in wage_owner:
                key = wage_owner[entry.account_id]
                wages[key] += entry.amount_paise

    individual_metrics = tuple(
        IndividualMetrics(
            identifier,
            incomes[identifier],
            consumption[identifier],
            ledger.balance_paise(person.cash_account_id),
            ledger.balance_paise(person.cash_account_id) - opening_cash.get(person.cash_account_id, 0),
        )
        for identifier, person in sorted(state.individuals.items(), key=lambda item: item[0].int)
    )
    active_members = {household_id: 0 for household_id in state.households}
    for membership in state.active_memberships(month):
        active_members[membership.household_id] += 1
    contributions = {household_id: 0 for household_id in state.households}
    shared_expenses = {household_id: 0 for household_id in state.households}
    contribution_owner = {
        household.contribution_income_account_id: household_id
        for household_id, household in state.households.items()
    }
    shared_expense_owner = {
        household.shared_expense_account_id: household_id
        for household_id, household in state.households.items()
    }
    for tx in period_tx:
        for entry in tx.entries:
            if entry.side is EntrySide.CREDIT and entry.account_id in contribution_owner:
                contributions[contribution_owner[entry.account_id]] += entry.amount_paise
            if entry.side is EntrySide.DEBIT and entry.account_id in shared_expense_owner:
                shared_expenses[shared_expense_owner[entry.account_id]] += entry.amount_paise
    household_metrics = tuple(
        HouseholdMetrics(household_id, active_members[household_id], contributions[household_id],
                         shared_expenses[household_id],
                         ledger.balance_paise(state.households[household_id].cash_account_id))
        for household_id in sorted(state.households, key=lambda item: item.int)
    )

    records = [event for event in state.events if event.month == month]
    firms: list[FirmMetrics] = []
    inventory_reconciled = True
    for firm_id, firm in sorted(state.firms.items(), key=lambda item: item[0].int):
        production = sum(event.quantity_units for event in records if event.event_type == "production" and event.entity_ids == (firm_id,))
        sales = sum(event.quantity_units for event in records if event.event_type == "sale" and len(event.entity_ids) > 1 and event.entity_ids[1] == firm_id)
        opening = opening_inventory.get((firm_id, firm.product_id), 0)
        closing = state.inventory_units.get((firm_id, firm.product_id), 0)
        # Opening inventory is supplied in the dedicated inventory baseline
        # map; only current-period production and sales enter this identity.
        inventory_reconciled &= opening + production - sales == closing
        firms.append(FirmMetrics(
            firm_id, production, sales, closing,
            revenue[firm_id], wages[firm_id], revenue[firm_id] - wages[firm_id],
            ledger.balance_paise(firm.cash_account_id),
        ))

    markets: list[ProductMarketMetrics] = []
    for product_id, product in sorted(state.products.items(), key=lambda item: item[0].int):
        product_demand = [item for item in state.demand.values() if item.product_id == product_id and item.month == month]
        # Effective aggregate demand is the portion consumers could fund;
        # preferred-but-unaffordable quantities are not market demand.
        aggregate = sum(item.affordable_units for item in product_demand)
        fulfilled = sum(item.fulfilled_units for item in product_demand)
        markets.append(ProductMarketMetrics(product_id, product.price_paise, aggregate, fulfilled, aggregate - fulfilled))

    ledger.assert_invariants()
    return MonthlyMetrics(
        month,
        len(state.individuals),
        sum(1 for item in state.individuals.values() if item.status is EmploymentStatus.EMPLOYED),
        sum(1 for item in state.individuals.values() if item.status is EmploymentStatus.UNEMPLOYED),
        sum(1 for item in state.vacancies.values() if item.is_open),
        individual_metrics,
        household_metrics,
        tuple(firms),
        tuple(markets),
        True,
        inventory_reconciled,
        failed_events,
        rejected_events,
        metadata,
        configuration_version,
    )
