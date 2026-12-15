"""Twelve-month economy integration over the deterministic M2 scheduler."""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
from dataclasses import asdict, dataclass, fields, replace
from datetime import datetime, timedelta, timezone
from functools import partial
from sys import intern
from typing import TYPE_CHECKING, Callable
from uuid import UUID

from urbansim.economy.accounting_contracts import validate_m3_financial_contracts
from urbansim.economy.banking import (
    BankingConfig,
    BankingError,
    BankPosition,
    bank_position as calculate_bank_position,
    plan_default_interest,
    plan_firm_loan,
    plan_installment,
    plan_recovery,
)
from urbansim.economy.initialization import InitialEconomy, initialize_economy, stable_id
from urbansim.economy.labour import apply_match, match_applications, submit_applications
from urbansim.geography.population import (
    AllocationConfig, PublishedWardSummary, Ward, allocate_wards, eligible_firms_by_person, publish_ward_summary,
)
from urbansim.economy.market import SalePlan, apply_sale, form_demand, plan_sales, sale_cash_rejection
from urbansim.economy.metrics import MonthlyMetrics, build_monthly_metrics
from urbansim.economy.government import assessment_transaction, collection_transaction, update_liability, wage_tax_paise
from urbansim.economy.model import (
    CONFIG_VERSION,
    DomainEventRecord,
    EconomyConfig,
    EconomyState,
    BehaviourParameterUpdateRecord,
    Employment,
    EmploymentStatus,
    HouseholdContribution,
    LaborApplication,
    LoanStatus,
    GovernmentConfig,
    GovernmentDebtHolding,
    GovernmentMonthlyActual,
    ExternalTradeConfig,
    ExternalTradeDirection,
    ShockConfig,
    ShockKind,
    ShockApplicationRecord,
    PriceObservation,
    FinancialPartyReference,
    FinancialPartyType,
    SOFTWARE_VERSION,
)
from urbansim.economy.production import apply_production
from urbansim.economy.trade import apply_trade_record, plan_trade_record
from urbansim.finance import EntrySide, JournalEntry, JournalTransaction, Ledger
from urbansim.finance.ledger import TransactionStatus
from urbansim.simulation.event_transaction import (
    EconomicEventOutcome,
    EconomicEventStatus,
    EconomicEventTransaction,
    StateCell,
)
from urbansim.simulation.scheduler import (
    DEFAULT_FREEZE_REGISTRY,
    FreezeAdapterRegistry,
    _ValidatedSnapshotTuple,
    MonthlyClose,
    ReproducibilityMetadata,
    Scheduler,
    SimulationEvent,
    SimulationStage,
    SubsystemRngs,
)

if TYPE_CHECKING:
    from urbansim.economy.sale_replay import SaleCapture


class MonthCancelled(Exception):
    """The caller must discard the interrupted run."""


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
    external_trade_config: ExternalTradeConfig | None = None
    shock_configs: tuple[ShockConfig, ...] = ()


_EventSnapshotRow = tuple[str, str, str, tuple[str, ...], int, int, str | None]
_ProjectedEventRow = _EventSnapshotRow | _ValidatedSnapshotTuple


def _event_snapshot_row(item: DomainEventRecord) -> _EventSnapshotRow:
    return (intern(str(item.event_id)), item.event_type, intern(item.month.isoformat()),
            tuple(intern(str(identifier)) for identifier in item.entity_ids),
            item.quantity_units, item.amount_paise,
            intern(str(item.transaction_id)) if item.transaction_id else None)


class _EventSnapshotRows:
    """Reuse conversions from the previous projection of this simulation."""

    def __init__(self) -> None:
        self._previous: dict[int, tuple[DomainEventRecord, _ValidatedSnapshotTuple]] = {}

    def __call__(self, events: list[DomainEventRecord]) -> tuple[_ProjectedEventRow, ...]:
        current: dict[int, tuple[DomainEventRecord, _ValidatedSnapshotTuple]] = {}
        rows: list[_ProjectedEventRow] = []
        for item in events:
            key = id(item)
            entry = self._previous.get(key)
            if entry is None or entry[0] is not item:
                row: _ProjectedEventRow = _event_snapshot_row(item)
                # Exact immutable fields exclude subclasses and dynamic time zones.
                if (type(item) is DomainEventRecord and type(item.event_id) is UUID
                        and type(item.event_type) is str and type(item.month) is datetime
                        and item.month.tzinfo is timezone.utc and type(item.entity_ids) is tuple
                        and all(type(identifier) is UUID for identifier in item.entity_ids)
                        and type(item.quantity_units) is int and type(item.amount_paise) is int
                        and (item.transaction_id is None or type(item.transaction_id) is UUID)):
                    row = _ValidatedSnapshotTuple(row)
                    current[key] = (item, row)
            else:
                row = entry[1]
                current[key] = entry
            rows.append(row)
        # Sort all present rows, preserving duplicates, ties and the existing schema.
        result = tuple(sorted(rows, key=lambda row: row.value if isinstance(row, _ValidatedSnapshotTuple) else row))
        self._previous = current
        return result


def _snapshot_projection(
    state: EconomyState, *, event_rows: _EventSnapshotRows | None = None,
) -> dict[str, object]:
    """Produce a primitive-only projection for scheduler's recursive freezer."""
    # Retained stages repeatedly contain the same immutable identifiers and dates.
    def id_text(identifier: UUID) -> str:
        return intern(str(identifier))

    def date_text(timestamp: datetime) -> str:
        return intern(timestamp.isoformat())

    def provenance(item) -> tuple[int, str, str] | None:
        value = item.provenance
        return None if value is None else (value.seed, value.config_version, value.source)

    projection: dict[str, object] = {
        "individuals": tuple(sorted(
            (id_text(key), item.skill_category, item.productivity_permille,
             item.reservation_wage_paise, item.hours_available_per_month,
             item.preferred_units_per_month, id_text(item.cash_account_id),
             id_text(item.wage_income_account_id), id_text(item.consumption_expense_account_id),
             id_text(item.household_contribution_expense_account_id), item.status.value,
             id_text(item.tax_payable_account_id) if item.tax_payable_account_id else None,
             id_text(item.tax_expense_account_id) if item.tax_expense_account_id else None,
             id_text(item.government_debt_asset_account_id) if item.government_debt_asset_account_id else None,
             id_text(item.government_debt_interest_income_account_id) if item.government_debt_interest_income_account_id else None,
             item.provenance.seed, item.provenance.config_version, item.provenance.source)
            for key, item in state.individuals.items()
        )),
        "households": tuple(sorted(
            (id_text(key), id_text(item.cash_account_id), id_text(item.contribution_income_account_id),
             id_text(item.shared_expense_account_id),
             id_text(item.transfer_income_account_id) if item.transfer_income_account_id else None,
             id_text(item.government_debt_asset_account_id) if item.government_debt_asset_account_id else None,
             id_text(item.government_debt_interest_income_account_id) if item.government_debt_interest_income_account_id else None,
             item.provenance.seed,
             item.provenance.config_version, item.provenance.source)
            for key, item in state.households.items()
        )),
        "memberships": tuple(sorted(
            (id_text(item.household_id), id_text(item.individual_id), date_text(item.joined_at),
             date_text(item.left_at) if item.left_at else None,
             item.provenance.seed if item.provenance else None,
             item.provenance.config_version if item.provenance else None)
            for item in state.memberships.values()
        )),
        "firms": tuple(sorted(
            (id_text(key), id_text(item.product_id), item.capacity_units_per_month,
             item.labour_hours_per_unit, item.wage_offer_paise,
             id_text(item.cash_account_id), id_text(item.opening_equity_account_id),
             id_text(item.wage_expense_account_id), id_text(item.sales_income_account_id),
             id_text(item.procurement_income_account_id) if item.procurement_income_account_id else None,
             id_text(item.government_debt_asset_account_id) if item.government_debt_asset_account_id else None,
             id_text(item.government_debt_interest_income_account_id) if item.government_debt_interest_income_account_id else None,
             item.preferred_skills,
             tuple((id_text(owner), share) for owner, share in item.ownership_shares_basis_points),
             item.provenance.seed, item.provenance.config_version, item.provenance.source)
            for key, item in state.firms.items()
        )),
        "products": tuple(sorted(
            (id_text(key), item.name, item.unit, item.price_paise,
             item.provenance.seed, item.provenance.config_version, item.provenance.source)
            for key, item in state.products.items()
        )),
        "price_history": tuple(sorted(
            (date_text(month), id_text(product_id), record.nominal_price_paise,
             record.demand_units, record.supply_units, record.real_price_basis_points)
            for month, records in state.price_history.items()
            for product_id, record in records.items()
        )),
        "vacancies": tuple(sorted(
            (id_text(key), item.required_skill, item.is_open,
             item.provenance.seed if item.provenance else None,
             item.provenance.config_version if item.provenance else None)
            for key, item in state.vacancies.items()
        )),
        "employments": tuple(sorted(
            (id_text(item.individual_id), id_text(item.firm_id), item.wage_paise_per_month)
            for item in state.active_employments()
        )),
        "inventory": tuple(sorted(
            (id_text(firm_id), id_text(product_id), quantity)
            for (firm_id, product_id), quantity in state.inventory_units.items()
        )),
        "demand": tuple(sorted(
            (id_text(key), id_text(item.product_id), date_text(item.month),
             item.desired_units, item.affordable_units, item.fulfilled_units)
            for key, item in state.demand.items()
        )),
        "behaviour_parameter_updates": tuple(sorted(
            (id_text(item.individual_id), item.parameter_name,
             date_text(item.observation_month), date_text(item.update_month),
             item.previous_value, item.new_value, item.reason,
             item.desired_units, item.affordable_units, item.fulfilled_units,
             item.price_paise, item.minimum_value, item.maximum_value, item.rule_version)
            for item in state.behaviour_parameter_updates
        )),
        "contributions": tuple(sorted(
            (id_text(item.household_id), id_text(item.individual_id), date_text(item.month), item.amount_paise)
            for item in state.contributions
        )),
        "expense_arrangements": tuple(sorted(
            (id_text(key), id_text(item.household_id), item.category,
             tuple((id_text(share.individual_id), share.share_basis_points)
                   for share in item.member_shares))
            for key, item in state.expense_arrangements.items()
        )),
        "economic_events": (event_rows(state.events) if event_rows is not None else
                            tuple(sorted(_event_snapshot_row(item) for item in state.events))),
        "external_trade_records": tuple(sorted(
            (id_text(item.event_id), date_text(item.month), item.direction.value,
             id_text(item.product_id), item.domestic_unit_price_paise, item.quantity_units,
             tuple((id_text(firm_id), quantity) for firm_id, quantity in item.firm_quantities),
             item.foreign_currency_code, item.foreign_minor_units_per_unit,
             item.external_unit_price_foreign_minor, item.foreign_value_minor,
             item.exchange_rate_paise_per_foreign_unit_numerator,
             item.exchange_rate_paise_per_foreign_unit_denominator,
             item.exchange_rate_source, date_text(item.exchange_rate_at),
             item.converted_value_paise, item.rounding_difference_numerator,
             item.conversion_denominator, item.rounding_method)
            for item in state.external_trade_records
        )),
        "shock_applications": tuple(sorted(
            (id_text(item.shock_id), item.kind.value, date_text(item.month),
             item.magnitude_basis_points, tuple(id_text(target) for target in item.target_ids),
             item.affected_entity_count)
            for item in state.shock_applications
        )),
    }
    if (state.bank is not None or state.deposit_accounts or state.government is not None
            or state.government_debt_holdings or state.external_sector is not None
            or state.opening_balances or state.loans or state.interest_rounding_records):
        projection["m3_financial_records"] = {
            "bank": None if state.bank is None else (
                id_text(state.bank.bank_id), id_text(state.bank.reserve_asset_account_id),
                id_text(state.bank.loan_asset_account_id), id_text(state.bank.equity_account_id),
                id_text(state.bank.interest_receivable_account_id)
                if state.bank.interest_receivable_account_id else None,
                id_text(state.bank.interest_income_account_id)
                if state.bank.interest_income_account_id else None,
                id_text(state.bank.government_debt_asset_account_id)
                if state.bank.government_debt_asset_account_id else None,
                id_text(state.bank.government_debt_interest_income_account_id)
                if state.bank.government_debt_interest_income_account_id else None,
                provenance(state.bank),
            ),
            "deposits": tuple(sorted(
                (id_text(key), id_text(item.bank_id), item.depositor.party_type.value,
                 id_text(item.depositor.party_id), id_text(item.depositor_asset_account_id),
                 id_text(item.bank_liability_account_id), provenance(item))
                for key, item in state.deposit_accounts.items()
            )),
            "government": None if state.government is None else (
                id_text(state.government.government_id), id_text(state.government.treasury_deposit_id),
                id_text(state.government.wage_tax_income_account_id),
                id_text(state.government.purchases_expense_account_id),
                id_text(state.government.transfers_expense_account_id),
                id_text(state.government.debt_liability_account_id),
                id_text(state.government.interest_expense_account_id),
                id_text(state.government.cash_account_id) if state.government.cash_account_id else None,
                id_text(state.government.tax_receivable_account_id) if state.government.tax_receivable_account_id else None,
                provenance(state.government),
            ),
            "debt_holdings": tuple(sorted(
                (id_text(key), id_text(item.government_id), item.holder.party_type.value,
                 id_text(item.holder.party_id), id_text(item.holder_asset_account_id),
                 id_text(item.government_liability_account_id), item.principal_issued_paise,
                 item.debt_repaid_paise, provenance(item))
                for key, item in state.government_debt_holdings.items()
            )),
            "government_tax_liabilities": tuple(sorted(
                (id_text(key), item.assessed_paise, item.collected_paise)
                for key, item in state.government_tax_liabilities.items()
            )),
            "government_actuals": tuple(sorted(
                (date_text(month), actual.tax_assessed_paise, actual.tax_collected_paise,
                 actual.purchases_paise, actual.transfers_paise, actual.borrowing_paise,
                 actual.principal_repaid_paise, actual.interest_paid_paise,
                 actual.fiscal_balance_paise, actual.opening_debt_paise,
                 actual.closing_debt_paise)
                for month, actual in state.government_actuals.items()
            )),
            "external_sector": (
                None if state.external_sector is None
                else (id_text(state.external_sector.external_sector_id),
                      tuple(id_text(account_id) for account_id in state.external_sector.account_ids),
                      state.external_sector.settlement_currency_code,
                      state.external_sector.settlement_position_foreign_minor,
                      provenance(state.external_sector))
            ),
            "opening_balances": tuple(sorted(
                (id_text(item.transaction_id), id_text(item.account_id), item.amount_paise)
                for item in state.opening_balances
            )),
            "firm_loan_accounts": tuple(sorted(
                (id_text(firm_id), id_text(item.loan_liability_account_id),
                 id_text(item.interest_payable_account_id), id_text(item.interest_expense_account_id))
                for firm_id, item in state.firms.items()
                if item.loan_liability_account_id is not None
            )),
            "loans": tuple(sorted(
                (id_text(key), id_text(item.firm_id), item.original_principal_paise,
                 item.principal_outstanding_paise, item.principal_arrears_paise,
                 item.accrued_interest_paise, item.interest_arrears_paise,
                 item.annual_interest_rate_basis_points, item.day_count_basis,
                 tuple((date_text(installment.due_at), installment.principal_paise)
                       for installment in item.installments),
                 item.next_installment_index, date_text(item.originated_at),
                 date_text(item.last_accrued_at), item.missed_installments, item.status.value)
                for key, item in state.loans.items()
            )),
            "interest_rounding": tuple(sorted(
                (id_text(item.record_id), id_text(item.loan_id), date_text(item.accrued_at),
                 item.unrounded_numerator, item.unrounded_denominator, item.rounded_paise,
                 item.rounding_difference_numerator, item.method)
                for item in state.interest_rounding_records
            )),
        }
    return projection


def _snapshot_registry() -> FreezeAdapterRegistry:
    adapter = partial(_snapshot_projection, event_rows=_EventSnapshotRows())
    return DEFAULT_FREEZE_REGISTRY.with_adapter(EconomyState, adapter)


class MinimalEconomySimulation:
    """Run the configurable synthetic economy through the existing scheduler.

    Domain transactions use ``EconomicEventTransaction.execute_event`` and
    every financial effect uses the existing Ledger. Stage callbacks return
    the StateCell value so scheduler snapshots and committed physical state
    stay aligned. A failed event is retained for explicit idempotent retry.
    """

    def __init__(
        self,
        config: EconomyConfig = EconomyConfig(),
        *,
        include_m3_foundation: bool = False,
        banking_config: BankingConfig | None = None,
        wage_tax_rate_basis_points: int | None = None,
        government_config: GovernmentConfig | None = None,
        external_trade_config: ExternalTradeConfig | None = None,
        shocks: tuple[ShockConfig, ...] = (),
        spatial_config: AllocationConfig | None = None,
        spatial_wards: tuple[Ward, ...] = (),
        report_phase: Callable[[str], None] | None = None,
    ) -> None:
        if not isinstance(include_m3_foundation, bool):
            raise TypeError("include_m3_foundation must be a bool")
        if banking_config is not None and not isinstance(banking_config, BankingConfig):
            raise TypeError("banking_config must be a BankingConfig or None")
        if wage_tax_rate_basis_points is not None and (isinstance(wage_tax_rate_basis_points, bool)
                or not isinstance(wage_tax_rate_basis_points, int)
                or not 0 <= wage_tax_rate_basis_points <= 10_000):
            raise ValueError("wage tax rate must be between 0 and 10000 basis points")
        if government_config is not None and not isinstance(government_config, GovernmentConfig):
            raise TypeError("government_config must be GovernmentConfig or None")
        if external_trade_config is not None and not isinstance(external_trade_config, ExternalTradeConfig):
            raise TypeError("external_trade_config must be ExternalTradeConfig or None")
        shocks = tuple(shocks)
        if any(not isinstance(item, ShockConfig) for item in shocks):
            raise TypeError("shocks must contain ShockConfig values")
        if len({item.shock_id for item in shocks}) != len(shocks):
            raise ValueError("shock IDs must be globally unique")
        if any(item.start_month < config.start_month for item in shocks):
            raise ValueError("shock start_month cannot precede the simulation")
        if (external_trade_config is not None
                and (external_trade_config.exchange_rate_at.year,
                     external_trade_config.exchange_rate_at.month)
                > (config.start_month.year, config.start_month.month)):
            raise ValueError("exchange-rate timestamp cannot be later than the first trade month")
        self.config = config
        self.government_config = government_config
        self.external_trade_config = external_trade_config
        self.shock_configs = tuple(sorted(shocks, key=lambda item: item.shock_id.int))
        self.banking_config = banking_config
        self.wage_tax_rate_basis_points = (government_config.wage_tax_rate_basis_points
                                           if government_config is not None else wage_tax_rate_basis_points)
        self._m3_foundation_enabled = (
            include_m3_foundation or banking_config is not None
            or self.wage_tax_rate_basis_points is not None
            or government_config is not None or external_trade_config is not None
        )
        self.initial = initialize_economy(
            config, include_m3_foundation=self._m3_foundation_enabled,
            banking_config=banking_config, wage_tax_enabled=self.wage_tax_rate_basis_points is not None,
            report_phase=report_phase,
        )
        self._spatial_wards = tuple(sorted(spatial_wards, key=lambda ward: ward.ward_id))
        self._spatial_allocation = (allocate_wards(self.initial.state, self._spatial_wards, spatial_config)
                                    if spatial_config is not None else None)
        self._ward_summaries: dict[datetime, PublishedWardSummary] = {}
        for shock in self.shock_configs:
            valid_targets = (set(self.initial.state.firms) if shock.kind is ShockKind.SUPPLY
                             else set(self.initial.state.individuals))
            if shock.target_ids and not set(shock.target_ids) <= valid_targets:
                raise ValueError("shock target does not match its supported agent type")
        if government_config is not None and any(
            firm_id not in self.initial.state.firms
            for firm_id in government_config.procurement_firm_ids
        ):
            raise ValueError("government procurement references an unknown firm")
        if report_phase:
            report_phase("Preparing scheduler and state snapshots")
        self.state_cell = StateCell(self.initial.state)
        self.event_transactions = EconomicEventTransaction(self.initial.ledger, self.state_cell)
        self.scheduler = Scheduler(
            self.initial.state, config.start_month, config.seed,
            freeze_registry=_snapshot_registry(),
        )
        self.scheduler.rngs.setstate(self.initial.rng_states)
        self._namespace = self.initial.run_namespace
        self._configuration_fingerprint = self._config_fingerprint(config)
        if self._spatial_allocation is not None:
            payload = json.dumps({
                "config": asdict(self._spatial_allocation.config),
                "method": self._spatial_allocation.method,
                "wards": [asdict(ward) for ward in self._spatial_wards],
            }, sort_keys=True)
            self._configuration_fingerprint = hashlib.sha256(
                f"{self._configuration_fingerprint}:spatial:{payload}".encode()
            ).hexdigest()
        if self._m3_foundation_enabled:
            self._configuration_fingerprint = hashlib.sha256(
                f"{self._configuration_fingerprint}:m3-foundation-v1".encode("utf-8")
            ).hexdigest()
        if banking_config is not None:
            payload = json.dumps(asdict(banking_config), sort_keys=True, separators=(",", ":"))
            self._configuration_fingerprint = hashlib.sha256(
                f"{self._configuration_fingerprint}:{payload}".encode("utf-8")
            ).hexdigest()
        if self.wage_tax_rate_basis_points is not None:
            self._configuration_fingerprint = hashlib.sha256(
                f"{self._configuration_fingerprint}:wage-tax:{self.wage_tax_rate_basis_points}".encode()
            ).hexdigest()
        if government_config is not None:
            payload = json.dumps(asdict(government_config), sort_keys=True, default=str)
            self._configuration_fingerprint = hashlib.sha256(f"{self._configuration_fingerprint}:{payload}".encode()).hexdigest()
        if external_trade_config is not None:
            payload = json.dumps(asdict(external_trade_config), sort_keys=True, default=str)
            self._configuration_fingerprint = hashlib.sha256(
                f"{self._configuration_fingerprint}:external-trade:{payload}".encode()
            ).hexdigest()
        if self.shock_configs:
            payload = json.dumps([asdict(item) for item in self.shock_configs], sort_keys=True, default=str)
            self._configuration_fingerprint = hashlib.sha256(
                f"{self._configuration_fingerprint}:shocks:{payload}".encode()
            ).hexdigest()
        self._applications: tuple[LaborApplication, ...] = ()
        self._active_shocks: tuple[ShockConfig, ...] = ()
        self._decision_quantities: dict[UUID, int] = {}
        self._retries: dict[UUID, _RetryRequest] = {}
        self._failures: list[EventFailure] = []
        self.sale_failure_capture: SaleCapture | None = None
        self._attempts: list[tuple[UUID, datetime, EconomicEventStatus]] = []
        self._phase_failures: list[tuple[datetime, str, str]] = []
        self._closes: list[MonthlyClose[object]] = []
        self._metrics: list[MonthlyMetrics] = []
        self._opening_cash: dict[UUID, int] = {}
        self._active_month = config.start_month
        self._active_month_context: datetime | None = None
        self._month_state_update_deferred = False
        self._retry_needs_settlement_resume = False
        self._active_opening_inventory: dict[tuple[UUID, UUID], int] = {}
        self._opening_government_debt = 0
        self._month_checkpoint: Callable[[str | None], None] | None = None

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

    def closed_month(self, month: datetime) -> MonthlyClose[object] | None:
        """Retrieve an existing immutable close without copying run history."""
        return next((close for close in self._closes if close.month == month), None)

    def published_ward_summary(self, month: datetime) -> PublishedWardSummary | None:
        """Read the frozen summary for a completed month without using live state."""
        return self._ward_summaries.get(month)

    @property
    def bank_position(self) -> BankPosition:
        if self.banking_config is None:
            raise BankingError("banking is not configured for this simulation")
        return calculate_bank_position(self.state_cell.value, self.ledger, self.banking_config)

    def originate_firm_loan(
        self,
        loan_id: UUID,
        firm_id: UUID,
        principal_paise: int,
        repayment_weights: tuple[int, ...],
    ) -> EconomicEventOutcome | None:
        """Request one configured firm loan through the event transaction API."""
        if self.banking_config is None:
            raise BankingError("banking is not configured for this simulation")
        at = self.scheduler.clock.current_month
        event_id = self.loan_origination_event_id(loan_id, at)
        transaction_id = stable_id(event_id, "journal")
        fingerprint = self._fingerprint(
            "loan_origination", loan_id, firm_id, principal_paise,
            tuple(repayment_weights), asdict(self.banking_config),
        )
        plan = plan_firm_loan(
            self.state_cell.value, self.ledger, self.banking_config,
            loan_id, firm_id, principal_paise, repayment_weights, at,
            event_id, transaction_id, fingerprint,
        )
        return self._apply_banking_plan(plan)

    def loan_origination_event_id(self, loan_id: UUID, originated_at: datetime) -> UUID:
        """Resolve the origination link for an existing loan contract."""
        return self._event_id(originated_at, "loan_origination", str(loan_id))

    def recover_defaulted_loan(
        self,
        loan_id: UUID,
        recovery_id: UUID,
        principal_paise: int,
        interest_paise: int,
    ) -> EconomicEventOutcome | None:
        """Post caller-specified principal and interest recovery amounts."""
        if self.banking_config is None:
            raise BankingError("banking is not configured for this simulation")
        at = self.scheduler.clock.current_month
        event_id = self._event_id(at, "loan_recovery", str(recovery_id))
        transaction_id = stable_id(event_id, "journal")
        fingerprint = self._fingerprint(
            "loan_recovery", loan_id, recovery_id, principal_paise, interest_paise,
        )
        plan = plan_recovery(
            self.state_cell.value, self.ledger, loan_id, recovery_id,
            principal_paise, interest_paise, at, event_id, transaction_id,
            fingerprint,
        )
        return self._apply_banking_plan(plan)

    def _government_payment(self, kind: str, recipient_id: UUID, amount_paise: int):
        state = self.state_cell.value
        government = state.government
        if government is None or government.cash_account_id is None:
            raise ValueError("government operations are not enabled")
        if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise <= 0:
            raise ValueError("government payment must be positive integer paise")
        if kind == "procurement":
            recipient = state.firms.get(recipient_id)
            income_account = None if recipient is None else recipient.procurement_income_account_id
            expense_account = government.purchases_expense_account_id
            cash_account = None if recipient is None else recipient.cash_account_id
        else:
            recipient = state.households.get(recipient_id)
            income_account = None if recipient is None else recipient.transfer_income_account_id
            expense_account = government.transfers_expense_account_id
            cash_account = None if recipient is None else recipient.cash_account_id
        if recipient is None or income_account is None or cash_account is None:
            raise ValueError(f"invalid government {kind} recipient")
        event_id = self._event_id(self._active_month, f"government-{kind}", str(recipient_id))
        tx_id = stable_id(event_id, "journal")
        tx = JournalTransaction(tx_id, f"Government {kind}", (
            JournalEntry(expense_account, EntrySide.DEBIT, amount_paise),
            JournalEntry(government.cash_account_id, EntrySide.CREDIT, amount_paise),
            JournalEntry(cash_account, EntrySide.DEBIT, amount_paise),
            JournalEntry(income_account, EntrySide.CREDIT, amount_paise),
        ), self._active_month)
        event = DomainEventRecord(event_id, f"government-{kind}", self._active_month,
                                  (government.government_id, recipient_id),
                                  amount_paise=amount_paise, transaction_id=tx_id)
        def validate_payment() -> str | None:
            if self.government_config is not None:
                spent = sum(event.amount_paise for event in self.state_cell.value.events
                            if event.month.year == self._active_month.year
                            and event.event_type in (
                                "government-procurement", "government-transfer",
                                "government-interest-payment",
                            ))
                if spent + amount_paise > self.government_config.annual_budget_paise:
                    return "government annual spending budget exceeded"
            if self.ledger.balance_paise(government.cash_account_id) < amount_paise:
                return "government cash is insufficient"
            return None
        return self._attempt(event_id, f"government-{kind}", self._active_month,
                             self._fingerprint(kind, recipient_id, amount_paise),
                             lambda old: replace(old, events=[*old.events, event]), tx,
                             validate_payment)

    def procure_firm(self, firm_id: UUID, amount_paise: int):
        return self._government_payment("procurement", firm_id, amount_paise)

    def transfer_to_household(self, household_id: UUID, amount_paise: int):
        return self._government_payment("transfer", household_id, amount_paise)

    def issue_government_debt(self, holding_id: UUID, holder: FinancialPartyReference, amount_paise: int):
        state, government = self.state_cell.value, self.state_cell.value.government
        if government is None or government.cash_account_id is None or self.government_config is None:
            raise ValueError("configured government is required for debt issuance")
        if holding_id in state.government_debt_holdings:
            raise ValueError("government debt holding ID already exists")
        if not isinstance(holder, FinancialPartyReference):
            raise TypeError("holder must be a FinancialPartyReference")
        if isinstance(amount_paise, bool) or not isinstance(amount_paise, int) or amount_paise <= 0:
            raise ValueError("debt issuance must be positive integer paise")
        if holder.party_type is FinancialPartyType.BANK:
            lender = state.bank
            cash_id = None if lender is None else lender.reserve_asset_account_id
            asset_id = None if lender is None else lender.government_debt_asset_account_id
        else:
            collection = {
                FinancialPartyType.INDIVIDUAL: state.individuals,
                FinancialPartyType.HOUSEHOLD: state.households,
                FinancialPartyType.FIRM: state.firms,
            }.get(holder.party_type)
            if collection is None:
                raise ValueError("government debt may be held only by domestic agents or the bank")
            lender = collection.get(holder.party_id)
            cash_id = None if lender is None else lender.cash_account_id
            asset_id = None if lender is None else lender.government_debt_asset_account_id
        if lender is None:
            raise ValueError("unknown domestic debt holder")
        if asset_id is None or cash_id is None:
            raise ValueError("holder debt and settlement accounts are not initialized")
        outstanding = self.ledger.balance_paise(government.debt_liability_account_id)
        if outstanding + amount_paise > self.government_config.borrowing_limit_paise:
            raise ValueError("government borrowing limit exceeded")
        if self.ledger.balance_paise(cash_id) < amount_paise:
            raise ValueError("lender has insufficient cash or reserves")
        event_id = self._event_id(self._active_month, "government-borrowing", str(holding_id))
        tx_id = stable_id(event_id, "journal")
        tx = JournalTransaction(tx_id, "Government debt issuance", (
            JournalEntry(government.cash_account_id, EntrySide.DEBIT, amount_paise),
            JournalEntry(government.debt_liability_account_id, EntrySide.CREDIT, amount_paise),
            JournalEntry(asset_id, EntrySide.DEBIT, amount_paise),
            JournalEntry(cash_id, EntrySide.CREDIT, amount_paise),
        ), self._active_month)
        holding_record = GovernmentDebtHolding(
            holding_id, government.government_id, holder, asset_id,
            government.debt_liability_account_id,
            principal_issued_paise=amount_paise,
        )
        event = DomainEventRecord(event_id, "government-borrowing", self._active_month,
                                  (government.government_id, holder.party_id, holding_id),
                                  amount_paise=amount_paise, transaction_id=tx_id)
        return self._attempt(event_id, "government-borrowing", self._active_month,
            self._fingerprint("government-borrowing", holding_id, holder, amount_paise),
            lambda old: replace(old, government_debt_holdings={**old.government_debt_holdings,
                          holding_id: holding_record}, events=[*old.events, event]), tx,
            lambda: "government borrowing limit or lender funds changed"
                if self.ledger.balance_paise(cash_id) < amount_paise or
                   self.ledger.balance_paise(government.debt_liability_account_id) + amount_paise > self.government_config.borrowing_limit_paise else None)

    def _service_government_debt(self) -> None:
        config, state = self.government_config, self.state_cell.value
        if config is None or state.government is None or not state.government.cash_account_id:
            return
        govt = state.government
        cash = govt.cash_account_id
        for holding_id in sorted(state.government_debt_holdings, key=lambda value: value.int):
            holding = self.state_cell.value.government_debt_holdings[holding_id]
            principal_balance = holding.principal_outstanding_paise
            if principal_balance <= 0:
                continue
            principal = min(config.monthly_principal_repayment_paise, principal_balance)
            interest = round(Fraction(principal_balance * config.annual_debt_interest_basis_points, 120_000))
            total = principal + interest
            if total <= 0 or self.ledger.balance_paise(cash) < total:
                continue
            lender_cash = (state.bank.reserve_asset_account_id if holding.holder.party_type is FinancialPartyType.BANK
                           else getattr(self.state_cell.value.individuals.get(holding.holder.party_id) or
                                        self.state_cell.value.households.get(holding.holder.party_id) or
                                        self.state_cell.value.firms.get(holding.holder.party_id), "cash_account_id", None))
            lender_income = (state.bank.government_debt_interest_income_account_id if holding.holder.party_type is FinancialPartyType.BANK
                             else getattr(self.state_cell.value.individuals.get(holding.holder.party_id) or
                                          self.state_cell.value.households.get(holding.holder.party_id) or
                                          self.state_cell.value.firms.get(holding.holder.party_id), "government_debt_interest_income_account_id", None))
            if lender_cash is None or lender_income is None:
                raise EconomyInvariantError("government debt holder accounts are incomplete")
            event_id = self._event_id(self._active_month, "government-debt-service", str(holding_id))
            tx_id = stable_id(event_id, "journal")
            entries = [JournalEntry(cash, EntrySide.CREDIT, total)]
            if principal:
                entries.extend((JournalEntry(govt.debt_liability_account_id, EntrySide.DEBIT, principal),
                                JournalEntry(holding.holder_asset_account_id, EntrySide.CREDIT, principal),
                                JournalEntry(lender_cash, EntrySide.DEBIT, principal)))
            if interest:
                entries.extend((JournalEntry(govt.interest_expense_account_id, EntrySide.DEBIT, interest),
                                JournalEntry(lender_cash, EntrySide.DEBIT, interest),
                                JournalEntry(lender_income, EntrySide.CREDIT, interest)))
            tx = JournalTransaction(tx_id, "Government principal and interest service", tuple(entries), self._active_month)
            payment_events = []
            if principal:
                payment_events.append(DomainEventRecord(event_id, "government-principal-repayment",
                    self._active_month, (govt.government_id, holding.holder.party_id),
                    amount_paise=principal, transaction_id=tx_id))
            if interest:
                interest_id = stable_id(event_id, "interest")
                payment_events.append(DomainEventRecord(interest_id, "government-interest-payment",
                    self._active_month, (govt.government_id, holding.holder.party_id),
                    amount_paise=interest, transaction_id=tx_id))
            updated = replace(holding, debt_repaid_paise=holding.debt_repaid_paise + principal)
            self._attempt(event_id, "government-debt-service", self._active_month,
                self._fingerprint("government-debt-service", holding_id, principal, interest),
                lambda old: replace(old, government_debt_holdings={**old.government_debt_holdings,
                              holding_id: updated}, events=[*old.events, *payment_events]), tx,
                lambda: "government cash changed before debt service" if self.ledger.balance_paise(cash) < total else None)

    def _apply_banking_plan(self, plan) -> EconomicEventOutcome | None:
        outcome = self._attempt(
            plan.event_id, plan.event_type, plan.effective_at, plan.fingerprint,
            plan.prepare, plan.transaction,
            lambda: plan.validate(self.state_cell.value),
        )
        self.scheduler.state = self.state_cell.value
        return outcome

    def _settle_banking(self) -> None:
        if self.banking_config is None:
            return
        current = self.state_cell.value
        for loan_id in sorted(current.loans, key=lambda value: value.int):
            loan = self.state_cell.value.loans[loan_id]
            if loan.status is LoanStatus.ACTIVE and loan.next_installment_index < len(loan.installments):
                installment = loan.installments[loan.next_installment_index]
                if (installment.due_at.year, installment.due_at.month) != (
                    self._active_month.year, self._active_month.month
                ):
                    continue
                key = f"{loan_id}:{loan.next_installment_index}"
                event_id = self._event_id(installment.due_at, "loan_installment", key)
                transaction_id = stable_id(event_id, "journal")
                fingerprint = self._fingerprint(
                    "loan_installment", loan_id, loan.next_installment_index,
                    installment, loan.principal_outstanding_paise,
                    loan.accrued_interest_paise,
                )
                plan = plan_installment(
                    self.state_cell.value, self.ledger, self.banking_config,
                    loan_id, event_id, transaction_id, fingerprint,
                )
                if plan is not None:
                    self._apply_banking_plan(plan)
            elif loan.status is LoanStatus.DEFAULTED:
                end = self.scheduler.clock.advance().current_month - timedelta(microseconds=1)
                event_id = self._event_id(end, "default_interest", str(loan_id))
                transaction_id = stable_id(event_id, "journal")
                fingerprint = self._fingerprint("default_interest", loan_id, end)
                plan = plan_default_interest(
                    self.state_cell.value, self.banking_config, loan_id,
                    end, event_id, transaction_id, fingerprint,
                )
                if plan is not None:
                    self._apply_banking_plan(plan)

    def _month_at(self, offset: int) -> datetime:
        year = self.config.start_month.year + (self.config.start_month.month - 1 + offset) // 12
        month = (self.config.start_month.month - 1 + offset) % 12 + 1
        return self.config.start_month.replace(year=year, month=month)

    @staticmethod
    def _config_fingerprint(config: EconomyConfig) -> str:
        payload = json.dumps(asdict(config), sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _month_open_event(self, state: EconomyState, event: SimulationEvent[object]):
        return state, {"period": event.inputs["period"]}

    def run_month(self, *, checkpoint: Callable[[str | None], None] | None = None) -> tuple[MonthlyClose[object], MonthlyMetrics]:
        self._month_checkpoint = checkpoint
        try:
            return self._run_month()
        finally:
            self._month_checkpoint = None

    def _run_month(self) -> tuple[MonthlyClose[object], MonthlyMetrics]:
        if len(self._metrics) >= self.config.months:
            raise RuntimeError("configured simulation horizon is complete")
        month = self.scheduler.clock.current_month
        self._active_month = month
        state = self.state_cell.value
        if self._active_month_context != month:
            self._opening_government_debt = 0
            if state.government is not None:
                debt_balance = self.ledger.balance_paise(state.government.debt_liability_account_id)
                current_month_events = [event for event in state.events if event.month == month]
                prior_same_month_borrowing = sum(event.amount_paise for event in current_month_events
                                                 if event.event_type == "government-borrowing")
                prior_same_month_repayment = sum(event.amount_paise for event in current_month_events
                                                 if event.event_type == "government-principal-repayment")
                self._opening_government_debt = (
                    debt_balance - prior_same_month_borrowing + prior_same_month_repayment
                )
            balances = self.ledger.balances_paise()
            self._opening_cash = {
                person.cash_account_id: balances[person.cash_account_id]
                for person in state.individuals.values()
            }
            self._active_opening_inventory = dict(state.inventory_units)
            self._active_month_context = month
        close = self.scheduler.run_month(checkpoint=self._month_checkpoint)
        if self._month_checkpoint:
            self._month_checkpoint("Building monthly metrics")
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
            self.external_trade_config,
        )
        allocation = self._spatial_allocation
        if allocation is not None:
            self._ward_summaries[month] = publish_ward_summary(
                final_state, month, self._spatial_wards, allocation,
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
            tuple(self.scheduler.history), self.external_trade_config,
            self.shock_configs,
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
                if (request.month == self._active_month
                    and request.event_type in {"external-import", "external-export"}
                    and outcome.status is EconomicEventStatus.COMMITTED):
                    self._retry_needs_settlement_resume = True
        self.scheduler.state = self.state_cell.value
        if not any(request.month == self._active_month for request in self._retries.values()):
            if self._retry_needs_settlement_resume:
                self._stage_settlement(self.state_cell.value, None, self.scheduler.rngs)
                self.scheduler.state = self.state_cell.value
                if not any(request.month == self._active_month for request in self._retries.values()):
                    self._retry_needs_settlement_resume = False
            if (self._month_state_update_deferred
                    and not any(request.month == self._active_month for request in self._retries.values())):
                self._stage_state_update(self.state_cell.value, None, self.scheduler.rngs)
                self.scheduler.state = self.state_cell.value
                if not any(request.month == self._active_month for request in self._retries.values()):
                    self._month_state_update_deferred = False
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
            except MonthCancelled:
                raise
            except Exception as error:
                self._phase_failures.append((self._active_month, name, str(error) or type(error).__name__))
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
        on_failure: Callable[[int, str, Exception, JournalTransaction | None], None] | None = None,
    ) -> EconomicEventOutcome | None:
        if self._month_checkpoint:
            self._month_checkpoint(None)
        try:
            outcome = self.event_transactions.execute_event(
                event_id, fingerprint, prepare,
                transaction=transaction,
                result={"event_type": event_type},
                validate=validate,
                _on_failure=on_failure,
            )
        except Exception as error:
            status = next(
                (item.status for item in reversed(self.event_transactions.outcomes)
                 if item.event_id == event_id),
                EconomicEventStatus.FAILED_BEFORE_COMMIT,
            )
            self._attempts.append((event_id, month, status))
            self._failures.append(EventFailure(event_id, event_type, month, status,
                                               str(error) or type(error).__name__))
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

    def _adapt_preferred_units(self, state: EconomyState) -> EconomyState:
        previous_month = (self._active_month.replace(day=1) - timedelta(days=1)).replace(day=1)
        affected = {
            individual_id
            for application in state.shock_applications
            if application.month == previous_month
            and application.magnitude_basis_points != 0
            and application.kind in (ShockKind.DEMAND, ShockKind.FINANCIAL)
            for individual_id in application.target_ids
        }
        proposals = []
        for individual_id in sorted(state.individuals, key=lambda value: value.int):
            record = state.demand.get(individual_id)
            if record is None or record.month != previous_month or individual_id in affected:
                continue
            if record.desired_units > record.affordable_units:
                continue
            if record.affordable_units <= record.fulfilled_units:
                continue
            if self.config.dynamic_price_config is None:
                price_paise = self.config.product_price_paise
            else:
                price_observation = state.price_history.get(previous_month, {}).get(record.product_id)
                if price_observation is None:
                    continue
                price_paise = price_observation.nominal_price_paise
            person = state.individuals[individual_id]
            new_value = max(self.config.preference_units_min, person.preferred_units_per_month - 1)
            if new_value == person.preferred_units_per_month:
                continue
            proposals.append(BehaviourParameterUpdateRecord(
                individual_id=individual_id,
                parameter_name="preferred_units_per_month",
                observation_month=previous_month,
                update_month=self._active_month,
                previous_value=person.preferred_units_per_month,
                new_value=new_value,
                reason="affordable demand was not fully fulfilled",
                desired_units=record.desired_units,
                affordable_units=record.affordable_units,
                fulfilled_units=record.fulfilled_units,
                price_paise=price_paise,
                minimum_value=self.config.preference_units_min,
                maximum_value=self.config.preference_units_max,
                rule_version="m5.2-v1",
            ))
        if not proposals:
            return state

        event_id = self._event_id(self._active_month, "preferred-units-adaptation", "individuals")
        fingerprint = self._fingerprint("preferred-units-adaptation", tuple(proposals))
        event = DomainEventRecord(
            event_id, "behavioral-parameter-update", self._active_month,
            tuple(item.individual_id for item in proposals), quantity_units=len(proposals),
        )

        def prepare(old: EconomyState) -> EconomyState:
            individuals = dict(old.individuals)
            for item in proposals:
                person = individuals[item.individual_id]
                individuals[item.individual_id] = replace(
                    person, preferred_units_per_month=item.new_value,
                )
            return replace(
                old,
                individuals=individuals,
                behaviour_parameter_updates=[*old.behaviour_parameter_updates, *proposals],
                events=[*old.events, event],
            )

        self._attempt(
            event_id, "preferred-units-adaptation", self._active_month,
            fingerprint, prepare, None, lambda: None,
        )
        return self.state_cell.value

    def _stage_information(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        if self.config.adaptive_behavior_enabled:
            current = self._adapt_preferred_units(current)
        self._active_shocks = tuple(
            shock for shock in self.shock_configs
            if (shock.start_month.year, shock.start_month.month) <= (self._active_month.year, self._active_month.month)
            and ((self._active_month.year - shock.start_month.year) * 12
                 + self._active_month.month - shock.start_month.month) < shock.duration_months
        )
        for shock in self._active_shocks:
            if any(item.shock_id == shock.shock_id and item.month == self._active_month
                   for item in current.shock_applications):
                continue
            candidates = current.firms if shock.kind is ShockKind.SUPPLY else current.individuals
            targets = tuple(sorted(shock.target_ids or tuple(candidates), key=lambda value: value.int))
            record = ShockApplicationRecord(shock.shock_id, shock.kind, self._active_month,
                                            shock.magnitude_basis_points, targets, len(targets))
            event_id = self._event_id(self._active_month, "shock-application", str(shock.shock_id))
            event = DomainEventRecord(event_id, "shock-application", self._active_month,
                                      (shock.shock_id, *targets), quantity_units=len(targets))
            self._attempt(event_id, "shock-application", self._active_month,
                self._fingerprint("shock-application", record),
                lambda old, record=record, event=event: replace(
                    old, shock_applications=[*old.shock_applications, record],
                    events=[*old.events, event]), None, lambda: None)
            current = self.state_cell.value
        pricing = self.config.dynamic_price_config
        if pricing is None:
            return current
        previous_month = (self._active_month.replace(day=1) - timedelta(days=1)).replace(day=1)
        observations = current.price_history.get(previous_month)
        if observations:
            products = dict(current.products)
            for product_id, observation in observations.items():
                product = products[product_id]
                denominator = max(observation.supply_units, pricing.supply_epsilon_units)
                raw = Fraction(product.price_paise * (10_000 * denominator + pricing.adjustment_basis_points * (observation.demand_units - observation.supply_units)), 10_000 * denominator)
                mode = ROUND_HALF_EVEN if pricing.rounding == "half_even" else ROUND_HALF_UP
                price = int((Decimal(raw.numerator) / Decimal(raw.denominator)).quantize(Decimal("1"), rounding=mode))
                products[product_id] = replace(product, price_paise=max(1, min(pricing.maximum_price_paise, max(pricing.minimum_price_paise, price))))
            event_id = self._event_id(self._active_month, "price-update", "domestic")
            fingerprint = self._fingerprint("price-update", previous_month, tuple(sorted(
                (str(key), item.price_paise) for key, item in products.items())))
            self._attempt(event_id, "price-update", self._active_month, fingerprint,
                          lambda old: replace(old, products=products), None, lambda: None)
        return self.state_cell.value

    def _stage_decisions(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        self._decision_quantities = {
            person_id: person.preferred_units_per_month
            for person_id, person in current.individuals.items()
        }
        # Agent-level application decisions are generated before matching.
        allowed_firms = (eligible_firms_by_person(current, self._active_month, self._spatial_wards,
                                                  self._spatial_allocation)
                         if self._spatial_allocation is not None else None)
        self._applications = submit_applications(
            current, rngs.get("labour_matching"), self.config.skill_preference_weight,
            checkpoint=self._month_checkpoint,
            eligible_firms=allowed_firms,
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
            for firm_id, firm in current.firms.items()
        }
        for employment in current.active_employments():
            payroll_reserved[employment.firm_id] -= employment.wage_paise_per_month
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
                    self._shock_multiplier(ShockKind.SUPPLY, firm_id),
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
        if not self._settle_external_trade():
            return self.state_cell.value
        for plan in plan_sales(self.state_cell.value):
            self._settle_sale(plan)
        self._settle_banking()
        self._service_government_debt()
        self._settle_configured_government_spending()
        return self.state_cell.value

    def _stage_state_update(self, state, snapshot, rngs: SubsystemRngs):
        current = self.state_cell.value
        if any(request.month == self._active_month for request in self._retries.values()):
            self._month_state_update_deferred = True
            return current
        pricing = self.config.dynamic_price_config
        if pricing is not None:
            records = {}
            month_events = [event for event in current.events if event.month == self._active_month]
            for product_id, product in current.products.items():
                demand_units = sum(record.affordable_units for record in current.demand.values()
                                   if record.month == self._active_month and record.product_id == product_id)
                production_units = sum(event.quantity_units for event in month_events
                                       if event.event_type == "production"
                                       and event.entity_ids and event.entity_ids[0] in current.firms
                                       and current.firms[event.entity_ids[0]].product_id == product_id)
                opening_units = sum(quantity for (firm_id, pid), quantity in self._active_opening_inventory.items()
                                    if pid == product_id)
                imported_units = sum(item.quantity_units for item in current.external_trade_records
                                     if item.month == self._active_month
                                     and item.product_id == product_id
                                     and item.direction is ExternalTradeDirection.IMPORT)
                exported_units = sum(item.quantity_units for item in current.external_trade_records
                                     if item.month == self._active_month
                                     and item.product_id == product_id
                                     and item.direction is ExternalTradeDirection.EXPORT)
                base_price = self.config.product_price_paise
                real_price = round(Fraction(product.price_paise * 10_000, base_price))
                records[product_id] = PriceObservation(
                    self._active_month, product_id, product.price_paise,
                    demand_units,
                    opening_units + production_units + imported_units - exported_units,
                    real_price,
                )
            event_id = self._event_id(self._active_month, "price-observation", "domestic")
            fingerprint = self._fingerprint("price-observation", tuple(sorted(
                (str(key), value) for key, value in records.items())))
            self._attempt(event_id, "price-observation", self._active_month, fingerprint,
                          lambda old: replace(old, price_history={**old.price_history,
                                                                  self._active_month: records}),
                          None, lambda: None)
            current = self.state_cell.value
        govt = current.government
        if govt is None or (
            self.government_config is None and self.wage_tax_rate_basis_points is None
        ):
            return current
        month_events = [event for event in current.events if event.month == self._active_month]
        amount = lambda kind: sum(event.amount_paise for event in month_events if event.event_type == kind)
        tax_assessed = amount("wage-tax-assessment")
        tax_collected = amount("wage-tax-collection")
        purchases = amount("government-procurement")
        transfers = amount("government-transfer")
        borrowing = amount("government-borrowing")
        principal = amount("government-principal-repayment")
        interest = amount("government-interest-payment")
        closing_debt = self.ledger.balance_paise(govt.debt_liability_account_id)
        if closing_debt != self._opening_government_debt + borrowing - principal:
            raise EconomyInvariantError("government debt roll-forward does not reconcile")
        actual = GovernmentMonthlyActual(
            self._active_month, tax_assessed_paise=tax_assessed,
            tax_collected_paise=tax_collected, purchases_paise=purchases,
            transfers_paise=transfers, borrowing_paise=borrowing,
            principal_repaid_paise=principal, interest_paid_paise=interest,
            fiscal_balance_paise=tax_assessed - purchases - transfers - interest,
            opening_debt_paise=self._opening_government_debt, closing_debt_paise=closing_debt,
        )
        actuals = dict(current.government_actuals)
        actuals[self._active_month] = actual
        event_id = self._event_id(self._active_month, "government-fiscal-close", "monthly")
        self._attempt(event_id, "government-fiscal-close", self._active_month,
            self._fingerprint("government-fiscal-close", actual),
            lambda old: replace(old, government_actuals={**old.government_actuals,
                                                         self._active_month: actual}),
            None, lambda: None)
        return self.state_cell.value

    def _settle_configured_government_spending(self) -> None:
        config = self.government_config
        if config is None:
            return
        if config.monthly_procurement_paise and config.procurement_firm_ids:
            share, remainder = divmod(config.monthly_procurement_paise, len(config.procurement_firm_ids))
            for index, firm_id in enumerate(sorted(config.procurement_firm_ids, key=lambda item: item.int)):
                amount = share + (1 if index < remainder else 0)
                if amount:
                    self.procure_firm(firm_id, amount)
        if config.monthly_transfer_per_household_paise:
            for household_id in sorted(self.state_cell.value.households, key=lambda item: item.int):
                self.transfer_to_household(household_id, config.monthly_transfer_per_household_paise)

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

        wage_outcome = self._attempt(
            event_id, "wage", self._active_month, fingerprint, prepare, transaction,
            lambda: (
                "firm has insufficient cash for contracted wage"
                if self.ledger.balance_paise(firm.cash_account_id) < amount else None
            ),
        )
        if (self.wage_tax_rate_basis_points is not None and wage_outcome is not None
                and wage_outcome.status is EconomicEventStatus.COMMITTED):
            self._settle_wage_tax(person.individual_id, amount)

    def _settle_wage_tax(self, person_id: UUID, gross_wage_paise: int) -> None:
        amount = wage_tax_paise(gross_wage_paise, self.wage_tax_rate_basis_points)
        if amount == 0:
            return
        person = self.state_cell.value.individuals[person_id]
        assessment_id = self._event_id(self._active_month, "wage-tax-assessment", str(person_id))
        assessment_tx_id = stable_id(assessment_id, "journal")
        assessment = assessment_transaction(self.state_cell.value, person_id, amount, assessment_tx_id, self._active_month)
        assessed_event = DomainEventRecord(assessment_id, "wage-tax-assessment", self._active_month,
                                           (person_id,), amount_paise=amount, transaction_id=assessment_tx_id)
        outcome = self._attempt(
            assessment_id, "wage-tax-assessment", self._active_month,
            self._fingerprint("wage-tax-assessment", person_id, amount),
            lambda old: replace(update_liability(old, person_id, assessed=amount),
                                events=[*old.events, assessed_event]),
            assessment, lambda: None,
        )
        if outcome is None or outcome.status is not EconomicEventStatus.COMMITTED:
            return
        collected = min(amount, max(0, self.ledger.balance_paise(person.cash_account_id)))
        if not collected:
            return
        collection_id = self._event_id(self._active_month, "wage-tax-collection", str(person_id))
        transaction_id = stable_id(collection_id, "journal")
        transaction = collection_transaction(self.state_cell.value, person_id, collected, transaction_id, self._active_month)
        event = DomainEventRecord(collection_id, "wage-tax-collection", self._active_month,
                                  (person_id,), amount_paise=collected, transaction_id=transaction_id)
        self._attempt(collection_id, "wage-tax-collection", self._active_month,
                      self._fingerprint("wage-tax-collection", person_id, collected),
                      lambda old: replace(update_liability(old, person_id, collected=collected),
                                           events=[*old.events, event]),
                      transaction, lambda: ("insufficient individual cash for tax collection"
                          if self.ledger.balance_paise(person.cash_account_id) < collected else None))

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
        demand = form_demand(state, self._active_month, cash)
        demands = {}
        for person_id, record in demand.items():
            desired = record.desired_units
            available_cash = cash.get(state.individuals[person_id].cash_account_id, 0)
            for shock in self._active_shocks:
                if shock.kind is ShockKind.DEMAND and (not shock.target_ids or person_id in shock.target_ids):
                    desired = max(0, round(Fraction(desired * (10_000 + shock.magnitude_basis_points), 10_000)))
                if shock.kind is ShockKind.FINANCIAL and (not shock.target_ids or person_id in shock.target_ids):
                    available_cash = max(0, available_cash * (10_000 + shock.magnitude_basis_points) // 10_000)
            affordable = min(desired, available_cash // state.products[record.product_id].price_paise)
            demands[person_id] = replace(record, desired_units=desired, affordable_units=affordable)
        event_id = self._event_id(self._active_month, "demand", "citywide")
        fingerprint = self._fingerprint("demand", self.config.product_price_paise,
                                        tuple(sorted(self._decision_quantities.items(), key=lambda item: item[0].int)))
        def prepare(old: EconomyState) -> EconomyState:
            return replace(old, demand=demands)
        outcome = self._attempt(event_id, "demand", self._active_month, fingerprint,
                                prepare, None, lambda: None)
        return outcome is not None and outcome.status is EconomicEventStatus.COMMITTED

    def _shock_multiplier(self, kind: ShockKind, target_id: UUID) -> int:
        multiplier = 10_000
        for shock in self._active_shocks:
            if shock.kind is kind and (not shock.target_ids or target_id in shock.target_ids):
                multiplier = multiplier * (10_000 + shock.magnitude_basis_points) // 10_000
        return multiplier

    def _settle_external_trade(self) -> bool:
        """Record external trade and stock movements before domestic sales.

        Trade values and foreign settlement positions stay outside the
        domestic Ledger. The only Ledger postings in the later sale loop are
        actual cash transfers between domestic buyers and sellers.
        """
        config = self.external_trade_config
        state = self.state_cell.value
        if config is None or state.external_sector is None:
            return True
        for product_id in sorted(state.products, key=lambda item: item.int):
            demand_units = sum(
                record.affordable_units for record in self.state_cell.value.demand.values()
                if record.month == self._active_month and record.product_id == product_id
            )
            current = self.state_cell.value
            domestic_production = {firm_id: 0 for firm_id, firm in current.firms.items()
                                   if firm.product_id == product_id}
            already_exported = {firm_id: 0 for firm_id in domestic_production}
            for event in current.events:
                if (event.month == self._active_month and event.event_type == "production"
                        and event.entity_ids and event.entity_ids[0] in domestic_production):
                    domestic_production[event.entity_ids[0]] += event.quantity_units
            for record in current.external_trade_records:
                if (record.month == self._active_month and record.product_id == product_id
                        and record.direction is ExternalTradeDirection.EXPORT):
                    for firm_id, quantity in record.firm_quantities:
                        already_exported[firm_id] += quantity
            exportable = {
                firm_id: max(
                    0,
                    self._active_opening_inventory.get((firm_id, product_id), 0)
                    + domestic_production[firm_id] - already_exported[firm_id],
                )
                for firm_id in domestic_production
            }
            # Exports are limited to currently held domestic stock and happen
            # before imports, so imported units cannot be re-exported in the
            # same month. Import quantity then covers residual demand only.
            for direction, event_type in (
                (ExternalTradeDirection.EXPORT, "external-export"),
                (ExternalTradeDirection.IMPORT, "external-import"),
            ):
                event_id = self._event_id(self._active_month, event_type, str(product_id))
                if any(item.event_id == event_id for item in self.state_cell.value.external_trade_records):
                    continue
                record = plan_trade_record(
                    self.state_cell.value, config, self._active_month,
                    product_id, direction, demand_units, event_id,
                    exportable_stock_by_firm=exportable if direction is ExternalTradeDirection.EXPORT else None,
                )
                if record is None:
                    continue
                fingerprint = self._fingerprint("external-trade", record)
                outcome = self._attempt(
                    event_id, event_type, self._active_month, fingerprint,
                    lambda old, record=record: apply_trade_record(old, record),
                    None, lambda: None,
                )
                if outcome is None or outcome.status is not EconomicEventStatus.COMMITTED:
                    return False
        return True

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

        def capture_failure(version, phase, error, journal_before):
            from urbansim.economy.sale_replay import SaleCapture, describe_failure, sale_context

            journal_after = self.ledger.get_transaction(transaction_id)
            if journal_after is not None and journal_after.status is TransactionStatus.POSTED:
                return
            # The observer holds the cell lock. Read the scoped projection without copying the whole state.
            context = sale_context(
                self.state_cell._value, self.ledger, plan=plan, journal=transaction, journal_before=journal_before,
                event_id=event_id, fingerprint=fingerprint, state_version=version,
                buyer_cash_account_id=person.cash_account_id, seed=self.config.seed,
                configuration_fingerprint=self._configuration_fingerprint,
            )
            self.sale_failure_capture = SaleCapture(context, describe_failure(error, phase, journal_after))

        self._attempt(
            event_id, "sale", self._active_month, fingerprint, prepare, transaction,
            lambda: sale_cash_rejection(self.ledger.balance_paise(person.cash_account_id), plan.amount_paise),
            on_failure=capture_failure if self.sale_failure_capture is None else None,
        )

    def _assert_invariants(self, state: EconomyState) -> None:
        self.ledger.assert_invariants()
        if self._m3_foundation_enabled:
            validate_m3_financial_contracts(state, self.ledger)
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
        imported_by_firm = {firm_id: 0 for firm_id in state.firms}
        exported_by_firm = {firm_id: 0 for firm_id in state.firms}
        for event in month_events:
            if event.event_type == "production":
                production_by_firm[event.entity_ids[0]] += event.quantity_units
            elif event.event_type == "sale":
                sales_by_firm[event.entity_ids[1]] += event.quantity_units
        external_records = [item for item in state.external_trade_records
                            if item.month == self._active_month]
        external_events = {item.event_id: item for item in month_events
                           if item.event_type in {"external_import", "external_export"}}
        if set(external_events) != {item.event_id for item in external_records}:
            raise EconomyInvariantError("external trade records and events do not reconcile")
        for record in external_records:
            event = external_events[record.event_id]
            expected_type = ("external_import" if record.direction is ExternalTradeDirection.IMPORT
                             else "external_export")
            if (event.event_type != expected_type or event.quantity_units != record.quantity_units
                    or event.amount_paise != 0 or event.transaction_id is not None):
                raise EconomyInvariantError("external trade event must remain outside domestic Ledger")
            if self.config.dynamic_price_config is not None:
                observation = state.price_history.get(record.month, {}).get(record.product_id)
                if (observation is None
                        or record.domestic_unit_price_paise != observation.nominal_price_paise):
                    raise EconomyInvariantError("trade record does not use that month's domestic price")
            elif record.domestic_unit_price_paise != state.products[record.product_id].price_paise:
                raise EconomyInvariantError("trade record does not use the configured fixed domestic price")
            for firm_id, quantity in record.firm_quantities:
                if firm_id not in state.firms or state.firms[firm_id].product_id != record.product_id:
                    raise EconomyInvariantError("external trade references an incompatible firm")
                if record.direction is ExternalTradeDirection.IMPORT:
                    imported_by_firm[firm_id] += quantity
                else:
                    exported_by_firm[firm_id] += quantity
        if len({item.event_id for item in state.external_trade_records}) != len(state.external_trade_records):
            raise EconomyInvariantError("external trade event IDs must be unique")
        if state.external_trade_records:
            currencies = {item.foreign_currency_code for item in state.external_trade_records}
            net_position = sum(item.settlement_position_change_foreign_minor
                               for item in state.external_trade_records)
            if len(currencies) != 1 or state.external_sector is None:
                raise EconomyInvariantError("external settlement position has inconsistent currency scope")
            if (state.external_sector.settlement_currency_code != next(iter(currencies))
                    or state.external_sector.settlement_position_foreign_minor != net_position):
                raise EconomyInvariantError("external settlement position does not reconcile to trade records")
        elif (state.external_sector is not None
              and state.external_sector.settlement_position_foreign_minor != 0):
            raise EconomyInvariantError("external settlement position cannot exist without trade records")
        hours_by_firm: dict[UUID, int] = {}
        for employment in active:
            hours = employment.hours_per_month * state.individuals[employment.individual_id].productivity_permille // 1_000
            hours_by_firm[employment.firm_id] = hours_by_firm.get(employment.firm_id, 0) + hours
        for firm_id, firm in state.firms.items():
            key = (firm_id, firm.product_id)
            opening = self._active_opening_inventory.get(key, 0)
            closing = state.inventory_units.get(key, 0)
            if exported_by_firm[firm_id] > opening + production_by_firm[firm_id]:
                raise EconomyInvariantError("exports exceeded available domestic opening stock and production")
            if (opening + production_by_firm[firm_id] + imported_by_firm[firm_id]
                    - exported_by_firm[firm_id] - sales_by_firm[firm_id] != closing):
                raise EconomyInvariantError(f"inventory flow does not reconcile for firm {firm_id}")
            if production_by_firm[firm_id] > firm.capacity_units_per_month:
                raise EconomyInvariantError("production exceeded firm capacity")
            employed_hours = hours_by_firm.get(firm_id, 0)
            if production_by_firm[firm_id] > employed_hours // firm.labour_hours_per_unit:
                raise EconomyInvariantError("production exceeded fixed labour-input availability")

        posted_by_id = {tx.transaction_id: tx for tx in self.ledger.posted_transactions}
        for event in month_events:
            if event.transaction_id is not None and event.transaction_id not in posted_by_id:
                raise EconomyInvariantError("economic state event has no posted Ledger transaction")
            if event.event_type == "sale":
                product = state.products[event.entity_ids[2]]
                observation = state.price_history.get(event.month, {}).get(product.product_id)
                sale_price = product.price_paise if observation is None else observation.nominal_price_paise
                if event.amount_paise != event.quantity_units * sale_price:
                    raise EconomyInvariantError("sale amount does not match its historical monthly price")

        household_cash: dict[UUID, int] = {}
        for item in state.contributions:
            household_cash[item.household_id] = household_cash.get(item.household_id, 0) + item.amount_paise
        for event in state.events:
            if event.event_type == "government-transfer":
                household_id = event.entity_ids[-1]
                household_cash[household_id] = household_cash.get(household_id, 0) + event.amount_paise
        for household_id, household in state.households.items():
            recorded = household_cash.get(household_id, 0)
            if self.ledger.balance_paise(household.cash_account_id) != recorded:
                raise EconomyInvariantError(
                    "household cash is not reconciled to contributions and government transfers"
                )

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
