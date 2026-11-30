"""Twelve-month economy integration over the deterministic M2 scheduler."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, fields, replace
from datetime import datetime
from typing import Callable
from uuid import UUID

from urbansim.economy.initialization import InitialEconomy, initialize_economy, stable_id
from urbansim.economy.labour import apply_match, match_applications, submit_applications
from urbansim.economy.market import SalePlan, apply_sale, form_demand, plan_sales
from urbansim.economy.metrics import MonthlyMetrics, build_monthly_metrics
from urbansim.economy.model import (
    CONFIG_VERSION,
    DomainEventRecord,
    EconomyConfig,
    EconomyState,
    Employment,
    EmploymentStatus,
    HouseholdContribution,
    LaborApplication,
    SOFTWARE_VERSION,
)
from urbansim.economy.production import apply_production
from urbansim.finance import EntrySide, JournalEntry, JournalTransaction, Ledger
from urbansim.simulation.event_transaction import (
    EconomicEventOutcome,
    EconomicEventStatus,
    EconomicEventTransaction,
    StateCell,
)
from urbansim.simulation.scheduler import (
    DEFAULT_FREEZE_REGISTRY,
    FreezeAdapterRegistry,
    MonthlyClose,
    ReproducibilityMetadata,
    Scheduler,
    SimulationEvent,
    SimulationStage,
    SubsystemRngs,
)


class EconomyInvariantError(ValueError):
    """Raised when an economic, accounting, or stock-flow invariant fails."""


@dataclass(frozen=True, slots=True)
class EventFailure:
    event_id: UUID
    event_type: str
    month: datetime
    status: EconomicEventStatus
    reason: str


@dataclass(frozen=True, slots=True)
class _RetryRequest:
    event_id: UUID
    event_type: str
    month: datetime
    fingerprint: str
    prepare: Callable[[EconomyState], EconomyState]
    transaction: JournalTransaction | None
    validate: Callable[[], str | None]


@dataclass(frozen=True, slots=True)
class SimulationRun:
    config: EconomyConfig
    initial: InitialEconomy
    closes: tuple[MonthlyClose[object], ...]
    metrics: tuple[MonthlyMetrics, ...]
    final_state: EconomyState
    posted_transactions: tuple[JournalTransaction, ...]
    event_history: tuple[SimulationEvent[object], ...]


def _snapshot_projection(state: EconomyState) -> dict[str, object]:
    """Produce a primitive-only projection for scheduler's recursive freezer."""
    return {
        "individuals": tuple(sorted(
            (str(key), item.skill_category, item.productivity_permille,
             item.reservation_wage_paise, item.hours_available_per_month,
             item.preferred_units_per_month, str(item.cash_account_id),
             str(item.wage_income_account_id), str(item.consumption_expense_account_id),
             str(item.household_contribution_expense_account_id), item.status.value,
             item.provenance.seed, item.provenance.config_version, item.provenance.source)
            for key, item in state.individuals.items()
        )),
        "households": tuple(sorted(
            (str(key), str(item.cash_account_id), str(item.contribution_income_account_id),
             str(item.shared_expense_account_id), item.provenance.seed,
             item.provenance.config_version, item.provenance.source)
            for key, item in state.households.items()
        )),
        "memberships": tuple(sorted(
            (str(item.household_id), str(item.individual_id), item.joined_at.isoformat(),
             item.left_at.isoformat() if item.left_at else None,
             item.provenance.seed if item.provenance else None,
             item.provenance.config_version if item.provenance else None)
            for item in state.memberships.values()
        )),
        "firms": tuple(sorted(
            (str(key), str(item.product_id), item.capacity_units_per_month,
             item.labour_hours_per_unit, item.wage_offer_paise,
             str(item.cash_account_id), str(item.opening_equity_account_id),
             str(item.wage_expense_account_id), str(item.sales_income_account_id),
             item.preferred_skills,
             tuple((str(owner), share) for owner, share in item.ownership_shares_basis_points),
             item.provenance.seed, item.provenance.config_version, item.provenance.source)
            for key, item in state.firms.items()
        )),
        "products": tuple(sorted(
            (str(key), item.name, item.unit, item.price_paise,
             item.provenance.seed, item.provenance.config_version, item.provenance.source)
            for key, item in state.products.items()
        )),
        "vacancies": tuple(sorted(
            (str(key), item.required_skill, item.is_open,
             item.provenance.seed if item.provenance else None,
             item.provenance.config_version if item.provenance else None)
            for key, item in state.vacancies.items()
        )),
        "employments": tuple(sorted(
            (str(item.individual_id), str(item.firm_id), item.wage_paise_per_month)
            for item in state.active_employments()
        )),
        "inventory": tuple(sorted(
            (str(firm_id), str(product_id), quantity)
            for (firm_id, product_id), quantity in state.inventory_units.items()
        )),
        "demand": tuple(sorted(
            (str(key), str(item.product_id), item.month.isoformat(),
             item.desired_units, item.affordable_units, item.fulfilled_units)
            for key, item in state.demand.items()
        )),
        "contributions": tuple(sorted(
            (str(item.household_id), str(item.individual_id), item.month.isoformat(), item.amount_paise)
            for item in state.contributions
        )),
        "expense_arrangements": tuple(sorted(
            (str(key), str(item.household_id), item.category,
             tuple((str(share.individual_id), share.share_basis_points)
                   for share in item.member_shares))
            for key, item in state.expense_arrangements.items()
        )),
        "economic_events": tuple(sorted(
            (str(item.event_id), item.event_type, item.month.isoformat(),
             tuple(str(identifier) for identifier in item.entity_ids),
             item.quantity_units, item.amount_paise,
             str(item.transaction_id) if item.transaction_id else None)
            for item in state.events
        )),
    }


def _snapshot_registry() -> FreezeAdapterRegistry:
    return DEFAULT_FREEZE_REGISTRY.with_adapter(EconomyState, _snapshot_projection)


class MinimalEconomySimulation:
    """Run the configurable synthetic economy through the existing scheduler.

    Domain transactions use ``EconomicEventTransaction.execute_event`` and
    every financial effect uses the existing Ledger. Stage callbacks return
    the StateCell value so scheduler snapshots and committed physical state
    stay aligned. A failed event is retained for explicit idempotent retry.
    """

    def __init__(self, config: EconomyConfig = EconomyConfig()) -> None:
        self.config = config
        self.initial = initialize_economy(config)
        self.state_cell = StateCell(self.initial.state)
        self.event_transactions = EconomicEventTransaction(self.initial.ledger, self.state_cell)
        self.scheduler = Scheduler(
            self.initial.state, config.start_month, config.seed,
            freeze_registry=_snapshot_registry(),
        )
        self.scheduler.rngs.setstate(self.initial.rng_states)
        self._namespace = self.initial.run_namespace
        self._configuration_fingerprint = self._config_fingerprint(config)
        self._applications: tuple[LaborApplication, ...] = ()
        self._decision_quantities: dict[UUID, int] = {}
        self._retries: dict[UUID, _RetryRequest] = {}
        self._failures: list[EventFailure] = []
        self._attempts: list[tuple[UUID, datetime, EconomicEventStatus]] = []
        self._phase_failures: list[tuple[datetime, str, str]] = []
        self._closes: list[MonthlyClose[object]] = []
        self._metrics: list[MonthlyMetrics] = []
        self._opening_cash: dict[UUID, int] = {}
        self._active_month = config.start_month
        self._active_opening_inventory: dict[tuple[UUID, UUID], int] = {}

        self.scheduler.register_event_handler("economy_month_open", self._month_open_event)
        for index in range(config.months):
            month = self._month_at(index)
            event_id = stable_id(self._namespace, f"scheduler:month-open:{month.isoformat()}")
            self.scheduler.schedule(SimulationEvent(
                event_id, month, 0, "economy_month_open", "minimal-economy",
                {"period": month.isoformat()},
            ))

        self.scheduler.on_stage(SimulationStage.INFORMATION_UPDATE, self._guard_stage("information", self._stage_information))
        self.scheduler.on_stage(SimulationStage.DECISIONS, self._guard_stage("decisions", self._stage_decisions))
        self.scheduler.on_stage(SimulationStage.SUBMISSION, self._guard_stage("submission", self._stage_submission))
        self.scheduler.on_stage(SimulationStage.VALIDATION, self._guard_stage("validation", self._stage_validation))
        self.scheduler.on_stage(SimulationStage.INTERACTIONS, self._guard_stage("interactions", self._stage_interactions))
        self.scheduler.on_stage(SimulationStage.SETTLEMENT, self._guard_stage("settlement", self._stage_settlement))
        self.scheduler.on_stage(SimulationStage.STATE_UPDATE, self._guard_stage("state_update", self._stage_state_update))
        self.scheduler.add_invariant(self._assert_invariants)

    @property
    def ledger(self) -> Ledger:
        return self.initial.ledger

    @property
    def state(self) -> EconomyState:
        return self.state_cell.value

    @property
    def event_failures(self) -> tuple[EventFailure, ...]:
        return tuple(self._failures)

    @property
    def retryable_event_ids(self) -> tuple[UUID, ...]:
        return tuple(sorted(self._retries, key=lambda item: item.int))

    @property
    def metrics(self) -> tuple[MonthlyMetrics, ...]:
        return tuple(self._metrics)

    def _month_at(self, offset: int) -> datetime:
        year = self.config.start_month.year + (self.config.start_month.month - 1 + offset) // 12
        month = (self.config.start_month.month - 1 + offset) % 12 + 1
        return self.config.start_month.replace(year=year, month=month)

    @staticmethod
    def _config_fingerprint(config: EconomyConfig) -> str:
        values = {
            item.name: getattr(config, item.name).isoformat()
            if isinstance(getattr(config, item.name), datetime)
            else getattr(config, item.name)
            for item in fields(config)
        }
        payload = json.dumps(values, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _month_open_event(self, state: EconomyState, event: SimulationEvent[object]):
        return state, {"period": event.inputs["period"]}

    def run_month(self) -> tuple[MonthlyClose[object], MonthlyMetrics]:
        if len(self._metrics) >= self.config.months:
            raise RuntimeError("configured simulation horizon is complete")
        month = self.scheduler.clock.current_month
        self._active_month = month
        state = self.state_cell.value
        self._opening_cash = {
            person.cash_account_id: self.ledger.balance_paise(person.cash_account_id)
            for person in state.individuals.values()
        }
        self._active_opening_inventory = dict(state.inventory_units)
        close = self.scheduler.run_month()
        metadata = ReproducibilityMetadata(
            close.metadata.seed,
            close.metadata.rng_states,
            CONFIG_VERSION,
            self._configuration_fingerprint,
            SOFTWARE_VERSION,
        )
        close = replace(close, metadata=metadata)
        final_state = self.state_cell.value
        attempts = [item for item in self._attempts if item[1] == month]
        failed_count = sum(status in (EconomicEventStatus.FAILED_BEFORE_COMMIT,
                                     EconomicEventStatus.RECOVERY_REQUIRED)
                           for _, _, status in attempts)
        rejected_count = sum(status is EconomicEventStatus.REJECTED for _, _, status in attempts)
        phase_failures = sum(item[0] == month for item in self._phase_failures)
        metrics = build_monthly_metrics(
            final_state, self.ledger, month, self._opening_cash,
            self._active_opening_inventory, close.metadata,
            failed_count + phase_failures, rejected_count, CONFIG_VERSION,
        )
        self._closes.append(close)
        self._metrics.append(metrics)
        return close, metrics

    def run(self) -> SimulationRun:
        while len(self._metrics) < self.config.months:
            self.run_month()
        return SimulationRun(
            self.config, self.initial, tuple(self._closes), tuple(self._metrics),
            self.state_cell.value, self.ledger.posted_transactions,
            tuple(self.scheduler.history),
        )

    def retry_failed_events(self) -> tuple[EconomicEventOutcome, ...]:
        """Retry same-identity pre-commit failures through the transaction API."""
        outcomes: list[EconomicEventOutcome] = []
        # Dict insertion order preserves the deterministic failure order from
        # the original event processing sequence.
        for event_id in tuple(self._retries):
            request = self._retries[event_id]
            outcome = self._attempt(
                request.event_id, request.event_type, request.month,
                request.fingerprint, request.prepare, request.transaction,
                request.validate, remember_retry=True,
            )
            if outcome is not None:
                outcomes.append(outcome)
        self.scheduler.state = self.state_cell.value
        return tuple(outcomes)

    def _event_id(self, month: datetime, event_type: str, key: str) -> UUID:
        return stable_id(self._namespace, f"economic:{month.isoformat()}:{event_type}:{key}")

    @staticmethod
    def _fingerprint(event_type: str, *parts: object) -> str:
        payload = "|".join((event_type, *(str(part) for part in parts)))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _guard_stage(self, name: str, handler):
        def guarded(state, snapshot, rngs):
            if any(item[0] == self._active_month for item in self._phase_failures):
                return self.state_cell.value
            try:
                return handler(state, snapshot, rngs)
            except Exception as error:
                self._phase_failures.append((self._active_month, name, str(error)))
                return self.state_cell.value
        return guarded

    def _attempt(
        self,
        event_id: UUID,
        event_type: str,
        month: datetime,
        fingerprint: str,
        prepare: Callable[[EconomyState], EconomyState],
        transaction: JournalTransaction | None,
        validate: Callable[[], str | None],
        *,
        remember_retry: bool = True,
    ) -> EconomicEventOutcome | None:
        try:
            outcome = self.event_transactions.execute_event(
                event_id, fingerprint, prepare,
                transaction=transaction,
                result={"event_type": event_type},
                validate=validate,
            )
        except Exception as error:
            status = next(
                (item.status for item in reversed(self.event_transactions.outcomes)
                 if item.event_id == event_id),
                EconomicEventStatus.FAILED_BEFORE_COMMIT,
            )
            self._attempts.append((event_id, month, status))
            self._failures.append(EventFailure(event_id, event_type, month, status, str(error)))
            if remember_retry and status is EconomicEventStatus.FAILED_BEFORE_COMMIT:
                self._retries[event_id] = _RetryRequest(
                    event_id, event_type, month, fingerprint, prepare, transaction, validate,
                )
            return None

        self._attempts.append((event_id, month, outcome.status))
        if outcome.status is EconomicEventStatus.COMMITTED:
            self._retries.pop(event_id, None)
        elif outcome.status is EconomicEventStatus.REJECTED:
            self._failures.append(EventFailure(
                event_id, event_type, month, outcome.status, outcome.reason or "rejected",
            ))
        return outcome

    def _stage_information(self, state, snapshot, rngs: SubsystemRngs):
        return self.state_cell.value

    def _stage_decisions(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        self._decision_quantities = {
            person_id: person.preferred_units_per_month
            for person_id, person in current.individuals.items()
        }
        # Agent-level application decisions are generated before matching.
        self._applications = submit_applications(
            current, rngs.get("labour_matching"), self.config.skill_preference_weight,
        )
        return current

    def _stage_submission(self, state, snapshot, rngs: SubsystemRngs):
        return self.state_cell.value

    def _stage_validation(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        for application in self._applications:
            person = current.individuals.get(application.individual_id)
            vacancy = current.vacancies.get(application.vacancy_id)
            if (person is None or vacancy is None or not vacancy.is_open
                    or person.skill_category != vacancy.required_skill
                    or (application.accepted_offer
                        != (vacancy.wage_offer_paise >= person.reservation_wage_paise))):
                raise EconomyInvariantError("labour application failed eligibility validation")
        return current

    def _stage_interactions(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        matches = match_applications(
            current, self._applications, self._active_month,
            rngs.get("labour_matching"),
            skill_preference_weight=self.config.skill_preference_weight,
            productivity_score_weight=self.config.productivity_score_weight,
        )
        payroll_reserved = {
            firm_id: self.ledger.balance_paise(firm.cash_account_id)
            - sum(
                employment.wage_paise_per_month
                for employment in current.active_employments()
                if employment.firm_id == firm_id
            )
            for firm_id, firm in current.firms.items()
        }
        for match in matches:
            if payroll_reserved[match.firm_id] < match.wage_paise_per_month:
                continue
            event_id = self._event_id(self._active_month, "employment", str(match.vacancy_id))
            fingerprint = self._fingerprint(
                "employment", match.individual_id, match.firm_id,
                match.vacancy_id, match.wage_paise_per_month,
            )
            outcome = self._attempt(
                event_id, "employment", self._active_month, fingerprint,
                lambda old, match=match: apply_match(old, match), None,
                lambda: None,
            )
            if outcome is not None and outcome.status is EconomicEventStatus.COMMITTED:
                payroll_reserved[match.firm_id] -= match.wage_paise_per_month
        for firm_id in sorted(self.state_cell.value.firms, key=lambda item: item.int):
            event_id = self._event_id(self._active_month, "production", str(firm_id))
            fingerprint = self._fingerprint("production", firm_id, self.config.labour_hours_per_unit,
                                            self.config.production_capacity_per_firm)
            self._attempt(
                event_id, "production", self._active_month, fingerprint,
                lambda old, firm_id=firm_id, event_id=event_id: apply_production(
                    old, firm_id, self._active_month, event_id,
                ),
                None, lambda: None,
            )
        return self.state_cell.value

    def _stage_settlement(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        for employment in sorted(current.active_employments(), key=lambda item: item.employment_id.int):
            self._settle_wage(employment)
        self._settle_household_contributions()
        if not self._record_effective_demand():
            return self.state_cell.value
        for plan in plan_sales(self.state_cell.value):
            self._settle_sale(plan)
        return self.state_cell.value

    def _stage_state_update(self, state, snapshot, rngs: SubsystemRngs):
        return self.state_cell.value

    def _settle_wage(self, employment: Employment) -> None:
        person = self.initial.state.individuals[employment.individual_id]
        firm = self.initial.state.firms[employment.firm_id]
        amount = employment.wage_paise_per_month
        event_id = self._event_id(self._active_month, "wage", str(employment.employment_id))
        fingerprint = self._fingerprint("wage", employment.employment_id, amount, employment.hours_per_month)
        transaction_id = stable_id(event_id, "journal")
        transaction = JournalTransaction(
            transaction_id, "Monthly wage settlement", (
                JournalEntry(firm.wage_expense_account_id, EntrySide.DEBIT, amount),
                JournalEntry(firm.cash_account_id, EntrySide.CREDIT, amount),
                JournalEntry(person.cash_account_id, EntrySide.DEBIT, amount),
                JournalEntry(person.wage_income_account_id, EntrySide.CREDIT, amount),
            ), self._active_month,
        )

        def prepare(old: EconomyState) -> EconomyState:
            if employment.employment_id not in old.employments:
                raise ValueError("employment no longer exists")
            event = DomainEventRecord(
                event_id, "wage", self._active_month,
                (employment.individual_id, employment.firm_id),
                amount_paise=amount, transaction_id=transaction_id,
                provenance=person.provenance,
            )
            return replace(old, events=[*old.events, event])

        self._attempt(
            event_id, "wage", self._active_month, fingerprint, prepare, transaction,
            lambda: (
                "firm has insufficient cash for contracted wage"
                if self.ledger.balance_paise(firm.cash_account_id) < amount else None
            ),
        )

    def _settle_household_contributions(self) -> None:
        amount = self.config.monthly_household_contribution_paise
        if amount == 0:
            return
        state = self.state_cell.value
        for membership in sorted(state.active_memberships(self._active_month), key=lambda item: item.membership_id.int):
            household = self.initial.state.households[membership.household_id]
            person = self.initial.state.individuals[membership.individual_id]
            event_id = self._event_id(self._active_month, "household-contribution", str(membership.membership_id))
            fingerprint = self._fingerprint("household-contribution", membership.membership_id, amount)
            transaction_id = stable_id(event_id, "journal")
            transaction = JournalTransaction(
                transaction_id, "Explicit individual household contribution", (
                    JournalEntry(person.household_contribution_expense_account_id, EntrySide.DEBIT, amount),
                    JournalEntry(person.cash_account_id, EntrySide.CREDIT, amount),
                    JournalEntry(household.cash_account_id, EntrySide.DEBIT, amount),
                    JournalEntry(household.contribution_income_account_id, EntrySide.CREDIT, amount),
                ), self._active_month,
            )

            def prepare(old: EconomyState, membership=membership,
                        person=person, event_id=event_id, transaction_id=transaction_id):
                contribution = HouseholdContribution(
                    membership.household_id, membership.individual_id,
                    self._active_month, amount, person.provenance,
                )
                event = DomainEventRecord(
                    event_id, "household-contribution", self._active_month,
                    (membership.individual_id, membership.household_id),
                    amount_paise=amount, transaction_id=transaction_id,
                    provenance=person.provenance,
                )
                return replace(old, contributions=[*old.contributions, contribution],
                               events=[*old.events, event])

            self._attempt(
                event_id, "household-contribution", self._active_month,
                fingerprint, prepare, transaction,
                lambda person=person: (
                    "individual has insufficient cash for explicit household contribution"
                    if self.ledger.balance_paise(person.cash_account_id) < amount else None
                ),
            )

    def _record_effective_demand(self) -> bool:
        state = self.state_cell.value
        cash = {
            person.cash_account_id: self.ledger.balance_paise(person.cash_account_id)
            for person in state.individuals.values()
        }
        demands = form_demand(state, self._active_month, cash)
        event_id = self._event_id(self._active_month, "demand", "citywide")
        fingerprint = self._fingerprint("demand", self.config.product_price_paise,
                                        tuple(sorted(self._decision_quantities.items(), key=lambda item: item[0].int)))
        def prepare(old: EconomyState) -> EconomyState:
            return replace(old, demand=demands)
        outcome = self._attempt(event_id, "demand", self._active_month, fingerprint,
                                prepare, None, lambda: None)
        return outcome is not None and outcome.status is EconomicEventStatus.COMMITTED

    def _settle_sale(self, plan: SalePlan) -> None:
        person = self.initial.state.individuals[plan.individual_id]
        firm = self.initial.state.firms[plan.firm_id]
        event_id = self._event_id(
            self._active_month, "sale", f"{plan.individual_id}:{plan.firm_id}:{plan.product_id}",
        )
        fingerprint = self._fingerprint("sale", plan.individual_id, plan.firm_id,
                                        plan.product_id, plan.quantity_units, plan.amount_paise)
        transaction_id = stable_id(event_id, "journal")
        transaction = JournalTransaction(
            transaction_id, "Citywide goods purchase and sale", (
                JournalEntry(person.consumption_expense_account_id, EntrySide.DEBIT, plan.amount_paise),
                JournalEntry(person.cash_account_id, EntrySide.CREDIT, plan.amount_paise),
                JournalEntry(firm.cash_account_id, EntrySide.DEBIT, plan.amount_paise),
                JournalEntry(firm.sales_income_account_id, EntrySide.CREDIT, plan.amount_paise),
            ), self._active_month,
        )

        def prepare(old: EconomyState) -> EconomyState:
            return apply_sale(old, plan, self._active_month, event_id, transaction_id)

        self._attempt(
            event_id, "sale", self._active_month, fingerprint, prepare, transaction,
            lambda: (
                "buyer has insufficient cash for sale"
                if self.ledger.balance_paise(person.cash_account_id) < plan.amount_paise else None
            ),
        )

    def _assert_invariants(self, state: EconomyState) -> None:
        self.ledger.assert_invariants()
        if any(quantity < 0 for quantity in state.inventory_units.values()):
            raise EconomyInvariantError("inventory cannot be negative")
        active = state.active_employments()
        people = [item.individual_id for item in active]
        vacancies = [item.vacancy_id for item in active]
        if len(people) != len(set(people)) or len(vacancies) != len(set(vacancies)):
            raise EconomyInvariantError("employment or vacancy capacity is duplicated")
        active_ids = set(people)
        employment_by_vacancy = {item.vacancy_id: item for item in active}
        for vacancy_id, vacancy in state.vacancies.items():
            if vacancy.is_open == (vacancy_id in employment_by_vacancy):
                raise EconomyInvariantError("vacancy open/filled status does not reconcile")
        for person_id, person in state.individuals.items():
            if (person.status is EmploymentStatus.EMPLOYED) != (person_id in active_ids):
                raise EconomyInvariantError("individual employment status does not reconcile")
        for job in active:
            vacancy = state.vacancies.get(job.vacancy_id)
            if vacancy is None or vacancy.is_open or vacancy.firm_id != job.firm_id:
                raise EconomyInvariantError("employment does not reconcile with vacancy")
            if job.wage_paise_per_month != vacancy.wage_offer_paise:
                raise EconomyInvariantError("employment wage differs from vacancy offer")
            if job.hours_per_month > state.individuals[job.individual_id].hours_available_per_month:
                raise EconomyInvariantError("employment hours exceed individual availability")

        wage_events = {
            item.event_id for item in state.events
            if item.month == self._active_month and item.event_type == "wage"
        }
        for job in active:
            wage_event_id = self._event_id(self._active_month, "wage", str(job.employment_id))
            if wage_event_id not in wage_events:
                raise EconomyInvariantError("active employment is missing its monthly wage settlement")

        month_events = [event for event in state.events if event.month == self._active_month]
        production_by_firm = {firm_id: 0 for firm_id in state.firms}
        sales_by_firm = {firm_id: 0 for firm_id in state.firms}
        for event in month_events:
            if event.event_type == "production":
                production_by_firm[event.entity_ids[0]] += event.quantity_units
            elif event.event_type == "sale":
                sales_by_firm[event.entity_ids[1]] += event.quantity_units
        for firm_id, firm in state.firms.items():
            key = (firm_id, firm.product_id)
            opening = self._active_opening_inventory.get(key, 0)
            closing = state.inventory_units.get(key, 0)
            if opening + production_by_firm[firm_id] - sales_by_firm[firm_id] != closing:
                raise EconomyInvariantError(f"inventory flow does not reconcile for firm {firm_id}")
            if production_by_firm[firm_id] > firm.capacity_units_per_month:
                raise EconomyInvariantError("production exceeded firm capacity")
            employed_hours = sum(
                item.hours_per_month * state.individuals[item.individual_id].productivity_permille // 1_000
                for item in active if item.firm_id == firm_id
            )
            if production_by_firm[firm_id] > employed_hours // firm.labour_hours_per_unit:
                raise EconomyInvariantError("production exceeded fixed labour-input availability")

        posted_by_id = {tx.transaction_id: tx for tx in self.ledger.posted_transactions}
        for event in month_events:
            if event.transaction_id is not None and event.transaction_id not in posted_by_id:
                raise EconomyInvariantError("economic state event has no posted Ledger transaction")
            if event.event_type == "sale":
                product = state.products[event.entity_ids[2]]
                if event.amount_paise != event.quantity_units * product.price_paise:
                    raise EconomyInvariantError("sale amount does not match sold quantity and fixed price")

        for household_id, household in state.households.items():
            recorded = sum(
                item.amount_paise for item in state.contributions
                if item.household_id == household_id
            )
            if self.ledger.balance_paise(household.cash_account_id) != recorded:
                raise EconomyInvariantError("household cash is not reconciled to explicit contributions")

        for person_id, demand in state.demand.items():
            if demand.month == self._active_month and demand.fulfilled_units > demand.affordable_units:
                raise EconomyInvariantError("sales exceeded buyer's effective demand")
        unresolved = [request for request in self._retries.values() if request.month == self._active_month]
        if unresolved:
            raise EconomyInvariantError(
                f"monthly close blocked by {len(unresolved)} failed event(s); retry before resuming"
            )
        recovery_required = [
            event_id for event_id, event_month, status in self._attempts
            if event_month == self._active_month
            and status is EconomicEventStatus.RECOVERY_REQUIRED
        ]
        if recovery_required:
            raise EconomyInvariantError(
                f"monthly close blocked by {len(recovery_required)} event(s) requiring recovery"
            )
        phase_failures = [item for item in self._phase_failures if item[0] == self._active_month]
        if phase_failures:
            raise EconomyInvariantError(f"monthly close blocked by stage failure: {phase_failures[-1][2]}")
