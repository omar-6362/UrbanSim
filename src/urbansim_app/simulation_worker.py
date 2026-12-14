"""Thread-owned adapter for stepping the existing economy by month."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from itertools import islice
from threading import Condition, Event
from uuid import UUID, uuid4

from PySide6.QtCore import QObject, QTimer, Qt, Signal, Slot

from urbansim.economy.banking import BankPosition
from urbansim.economy.metrics import (
    ExternalTradeMetrics,
    FirmMetrics,
    HouseholdMetrics,
    IndividualMetrics,
    MonthlyMetrics,
    ProductMarketMetrics,
)
from urbansim.economy.model import (
    BehaviourParameterUpdateRecord,
    EconomyConfig,
    GovernmentConfig,
    GovernmentMonthlyActual,
    PriceObservation,
    ShockApplicationRecord,
)
from urbansim.economy.simulation import MonthCancelled
from urbansim.simulation.scheduler import MonthlyClose
from urbansim_app.inspection import DetailRequest, EventDiagnostic, closed_entity_detail, entity_detail, event_diagnostics
from urbansim_app.financial_inspection import (
    FinanceCommand, FinanceLookup, OperationRecord, apply_finance_command, closed_finance_report, finance_report,
)
from urbansim_app.module_settings import RunModules
from urbansim_app.data_paths import DATA_ROOT
from urbansim.geography.population import PublishedWardSummary, ward_catalog


@dataclass(frozen=True, slots=True)
class MonthlySnapshot:
    """Immutable UI projection of one engine-authored monthly metrics record."""

    month: datetime
    population: int
    employed: int
    unemployed: int
    vacancies_open: int
    individuals: tuple[IndividualMetrics, ...]
    individual_employment_status: tuple[tuple[str, str], ...]
    households: tuple[HouseholdMetrics, ...]
    firms: tuple[FirmMetrics, ...]
    markets: tuple[ProductMarketMetrics, ...]
    ledger_reconciled: bool
    inventory_reconciled: bool
    failed_events: int
    rejected_events: int
    government_actual: GovernmentMonthlyActual | None
    external_trade: ExternalTradeMetrics | None
    shock_applications: tuple[ShockApplicationRecord, ...]
    run_id: str | None = None
    event_diagnostics: tuple[EventDiagnostic, ...] | None = None
    configuration_fingerprint: str | None = None
    adaptation_updates: tuple[BehaviourParameterUpdateRecord, ...] = ()
    adaptation_update_count: int = 0
    adaptation_enabled: bool = False
    desired_demand: tuple[tuple[UUID, int], ...] = ()
    price_observations: tuple[PriceObservation, ...] = ()
    ward_summary: PublishedWardSummary | None = None

    @classmethod
    def from_metrics(
        cls,
        metrics: MonthlyMetrics,
        employment_status: tuple[tuple[str, str], ...],
    ) -> MonthlySnapshot:
        """Copy only immutable metric data; never expose mutable engine state."""
        return cls(
            month=metrics.month,
            population=metrics.population,
            employed=metrics.employed,
            unemployed=metrics.unemployed,
            vacancies_open=metrics.vacancies_open,
            individuals=tuple(metrics.individuals),
            individual_employment_status=employment_status,
            households=tuple(metrics.households),
            firms=tuple(metrics.firms),
            markets=tuple(metrics.markets),
            ledger_reconciled=metrics.ledger_reconciled,
            inventory_reconciled=metrics.inventory_reconciled,
            failed_events=metrics.failed_events,
            rejected_events=metrics.rejected_events,
            government_actual=metrics.government_actual,
            external_trade=metrics.external_trade,
            shock_applications=tuple(metrics.shock_applications),
        )


class InitializationCancelled(Exception):
    pass


class SimulationWorker(QObject):
    """Own and advance one MinimalEconomySimulation on a dedicated Qt thread."""

    status_changed = Signal(str, int, int)
    initialized = Signal(object, object)
    initialization_phase = Signal(str)
    execution_phase = Signal(str)
    month_completed = Signal(object, int, int)
    completed = Signal()
    failed = Signal(str)
    failure_details = Signal(str)
    sale_failure_captured = Signal(object)
    detail_requested = Signal(object)
    detail_ready = Signal(object, str)
    initialize_requested = Signal(object, object)
    initialize_modules_requested = Signal(object, object, object)
    modules_accepted = Signal(object, str)
    finance_requested = Signal(object)
    finance_ready = Signal(object, str)
    command_requested = Signal(str, object, int)
    command_finished = Signal(str, object)
    start_requested = Signal()
    pause_requested = Signal()
    step_requested = Signal()
    reset_requested = Signal()
    cancel_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._advance_one_month)
        self.initialize_requested.connect(self.initialize, Qt.ConnectionType.QueuedConnection)
        self.initialize_modules_requested.connect(self.initialize, Qt.ConnectionType.QueuedConnection)
        self.finance_requested.connect(self.inspect_finance, Qt.ConnectionType.QueuedConnection)
        self.command_requested.connect(self.execute_finance, Qt.ConnectionType.QueuedConnection)
        self._modules = RunModules()
        self._operations = {}
        self.start_requested.connect(self.start_or_resume, Qt.ConnectionType.QueuedConnection)
        self.pause_requested.connect(self.request_pause, Qt.ConnectionType.DirectConnection)
        self.pause_requested.connect(self.pause, Qt.ConnectionType.QueuedConnection)
        self.step_requested.connect(self.step, Qt.ConnectionType.QueuedConnection)
        self.reset_requested.connect(self.reset, Qt.ConnectionType.QueuedConnection)
        self.cancel_requested.connect(self.cancel, Qt.ConnectionType.QueuedConnection)
        self.detail_requested.connect(self.inspect_entity, Qt.ConnectionType.QueuedConnection)
        self._simulation = None
        self._configuration: EconomyConfig | None = None
        self._government_config: GovernmentConfig | None = None
        self._status = "uninitialized"
        self._completed_run = None
        self._months_completed = 0
        self._cancel_initialization = Event()
        self._control = Condition()
        self._pause_pending = False
        self._cancel_pending = False
        self._waiting_in_month = False
        self._single_month = False
        self._run_id: str | None = None
        self._last_published_month: datetime | None = None
        self._published_closes: dict[datetime, tuple[MonthlyClose[object], BankPosition | None]] = {}
        self._phase = ""

    def request_pause(self) -> None:
        with self._control:
            self._pause_pending = True

    def request_run_cancel(self) -> None:
        with self._control:
            self._cancel_pending = True
            self._control.notify_all()

    def continue_in_month(self, *, single_month: bool = False) -> bool:
        with self._control:
            if not self._waiting_in_month or self._cancel_pending:
                return False
            self._single_month = single_month
            self._pause_pending = False
            self._control.notify_all()
            return True

    def is_waiting_in_month(self) -> bool:
        with self._control:
            return self._waiting_in_month

    def _checkpoint(self, phase: str | None) -> None:
        with self._control:
            if self._cancel_pending:
                raise MonthCancelled
            if self._pause_pending:
                self._waiting_in_month = True
                self._emit_status("paused")
                self._control.wait_for(lambda: not self._pause_pending or self._cancel_pending)
                self._waiting_in_month = False
                if self._cancel_pending:
                    raise MonthCancelled
                self._emit_status("running")
        if phase:
            self._phase = phase
            self.execution_phase.emit(phase)

    def _emit_status(self, status: str) -> None:
        self._status = status
        total = self._configuration.months if self._configuration else 0
        self.status_changed.emit(status, self._months_completed, total)

    @Slot()
    def cancel(self) -> None:
        with self._control:
            if not self._cancel_pending:
                return
            self._cancel_pending = self._pause_pending = self._single_month = False
        self._timer.stop()
        self._simulation = self._completed_run = None
        self._emit_status("cancelled")

    def request_initialization_cancel(self) -> None:
        """Set the thread-safe flag without waiting for the worker's event loop."""
        self._cancel_initialization.set()

    def clear_initialization_cancel(self) -> None:
        self._cancel_initialization.clear()

    def _report_initialization_phase(self, phase: str) -> None:
        if self._cancel_initialization.is_set():
            raise InitializationCancelled
        self.initialization_phase.emit(phase)

    @Slot(object, object)
    @Slot(object, object, object)
    def initialize(
        self,
        config: EconomyConfig,
        government_config: GovernmentConfig | None,
        modules: RunModules = RunModules(),
    ) -> None:
        """Create a fresh simulation entirely inside the worker thread."""
        self._timer.stop()
        self._configuration = config
        self._government_config = government_config
        self._modules = modules
        self._operations.clear()
        self._simulation = None
        self._completed_run = None
        self._months_completed = 0
        self._last_published_month = None
        self._published_closes.clear()
        self._run_id = None
        self._status = "initializing"
        self.status_changed.emit(self._status, 0, config.months)
        try:
            from urbansim.economy.simulation import MinimalEconomySimulation

            spatial_wards = ()
            if modules.spatial is not None:
                from urbansim.geography.spatial_data import load_south_study_area

                self._report_initialization_phase("Preparing synthetic ward catalog")
                spatial_wards = ward_catalog(load_south_study_area(DATA_ROOT))

            simulation = MinimalEconomySimulation(
                config,
                government_config=government_config,
                report_phase=self._report_initialization_phase,
                spatial_config=modules.spatial,
                spatial_wards=spatial_wards,
                **modules.engine_arguments(),
            )
            if self._cancel_initialization.is_set():
                raise InitializationCancelled
        except InitializationCancelled:
            self._status = "cancelled"
            self.status_changed.emit(self._status, 0, config.months)
            return
        except Exception as error:
            self._simulation = None
            self._status = "failed"
            self.failed.emit(str(error) or type(error).__name__)
            self.status_changed.emit(self._status, 0, config.months)
            return
        finally:
            self._cancel_initialization.clear()

        self._simulation = simulation
        self._run_id = str(uuid4())
        self._completed_run = None
        self._months_completed = 0
        self._status = "ready"
        self.modules_accepted.emit(modules, self._run_id)
        self.initialized.emit(config, government_config)
        self.status_changed.emit(self._status, 0, config.months)

    @Slot(object)
    def inspect_entity(self, request: DetailRequest) -> None:
        if request.run_id != self._run_id:
            return
        published = self._published_closes.get(request.month)
        if published is None:
            detail = "Relationship and event detail is unavailable for this closed month. Monthly totals remain available."
        elif (request.month == self._last_published_month and self._simulation is not None
              and self._status in {"paused", "completed"} and not self.is_waiting_in_month()):
            detail = entity_detail(self._simulation.state, request)
        else:
            detail = closed_entity_detail(published[0].snapshot.state, request)
        self.detail_ready.emit(request, detail)

    @Slot(object)
    def inspect_finance(self, request: FinanceLookup) -> None:
        if request.run_id != self._run_id:
            return
        try:
            if request.month is None:
                if self._simulation is None or self._status not in {"ready", "paused", "completed"}:
                    report = "Current finance detail requires an idle worker boundary."
                else:
                    report = finance_report(self._simulation, request.section, request.identifier, request.offset)
            else:
                published = self._published_closes.get(request.month)
                report = (closed_finance_report(published[0], request, published[1]) if published else
                          "Published finance detail is unavailable for this month.")
        except (KeyError, ValueError) as error:
            report = str(error)
        self.finance_ready.emit(request, report)

    @Slot(str, object, int)
    def execute_finance(self, run_id: str, command: FinanceCommand, completed_months: int | None = None) -> None:
        if run_id != self._run_id or self._simulation is None:
            return
        if command.token in self._operations:
            self.command_finished.emit(run_id, self._operations[command.token])
            return
        sim = self._simulation
        sequence = len(self._operations) + 1
        month = sim.scheduler.clock.current_month.isoformat()
        try:
            if completed_months is not None and completed_months != self._months_completed:
                raise ValueError("The confirmed month boundary has expired. Review the operation again.")
            outcome = apply_finance_command(sim, command, sequence, self._status)
            if outcome is None:
                failure = sim.event_failures[-1]
                record = OperationRecord(sequence, month, command, failure.status.value,
                                         failure.event_id, reason=failure.reason)
            else:
                record = OperationRecord(sequence, month, command, outcome.status.value,
                                         outcome.event_id, outcome.transaction_id, outcome.reason)
        except (TypeError, ValueError) as error:
            record = OperationRecord(sequence, month, command, "rejected", reason=str(error))
        self._operations[command.token] = record
        self.command_finished.emit(run_id, record)

    @Slot()
    def start_or_resume(self) -> None:
        if self._simulation is None or self._status not in {"ready", "paused"}:
            return
        if self._months_completed >= self._simulation.config.months:
            return
        with self._control:
            self._pause_pending = self._single_month = False
        self._status = "running"
        self.status_changed.emit(
            self._status,
            self._months_completed,
            self._simulation.config.months,
        )
        self._timer.start()

    @Slot()
    def pause(self) -> None:
        if self._status != "running":
            return
        with self._control:
            if not self._pause_pending:
                return
            self._pause_pending = False
        self._timer.stop()
        self._status = "paused"
        self.status_changed.emit(
            self._status,
            self._months_completed,
            self._simulation.config.months,
        )

    @Slot()
    def step(self) -> None:
        if self._simulation is None or self._status not in {"ready", "paused"}:
            return
        self._single_month = True
        self._emit_status("running")
        self._advance_one_month()

    @Slot()
    def reset(self) -> None:
        if self._configuration is None:
            return
        self.initialize(self._configuration, self._government_config, self._modules)

    @Slot()
    def _advance_one_month(self) -> None:
        if self._simulation is None:
            return
        month = self._simulation.scheduler.clock.current_month
        try:
            self._checkpoint("Preparing month")
            close, metrics = self._simulation.run_month(checkpoint=self._checkpoint)
            self._checkpoint("Publishing monthly snapshot")
            position = self._simulation.bank_position if self._simulation.banking_config is not None else None
            ward_summary = self._simulation.published_ward_summary(metrics.month)
            self._months_completed += 1
            count = self._months_completed
            total = self._simulation.config.months
            employment_status = tuple(sorted(
                ((str(person_id), person.status.value) for person_id, person in self._simulation.state.individuals.items()),
                key=lambda item: item[0],
            ))
            updates = ()
            update_count = 0
            if self._simulation.config.adaptive_behavior_enabled:
                records = self._simulation.state.behaviour_parameter_updates
                update_count = sum(item.update_month == metrics.month for item in records)
                updates = tuple(islice((item for item in records if item.update_month == metrics.month), 25))
            state = self._simulation.state
            desired = {}
            for record in state.demand.values():
                if record.month == metrics.month:
                    desired[record.product_id] = desired.get(record.product_id, 0) + record.desired_units
            snapshot = replace(
                MonthlySnapshot.from_metrics(metrics, employment_status),
                run_id=self._run_id,
                event_diagnostics=event_diagnostics(self._simulation, metrics.month),
                configuration_fingerprint=metrics.metadata.configuration_fingerprint,
                adaptation_updates=updates, adaptation_update_count=update_count,
                adaptation_enabled=self._simulation.config.adaptive_behavior_enabled,
                desired_demand=tuple(desired.items()),
                price_observations=tuple(state.price_history.get(metrics.month, {}).values()),
                ward_summary=ward_summary,
            )
            self._last_published_month = metrics.month
            self._published_closes[metrics.month] = (close, position)
            self.month_completed.emit(snapshot, count, total)
            if count >= total:
                # run() returns the established completed-run object. It is kept
                # in this thread; its mutable final state never crosses to Qt UI.
                self._completed_run = self._simulation.run()
                self._timer.stop()
                self._status = "completed"
                self.status_changed.emit(self._status, count, total)
                self.completed.emit()
            elif self._single_month:
                self._timer.stop()
                self._single_month = False
                self._emit_status("paused")
            else:
                if not self._timer.isActive():
                    self._timer.start()
                self.status_changed.emit(self._status, count, total)
        except MonthCancelled:
            self.cancel()
        except Exception as error:
            self._timer.stop()
            self._status = "failed"
            count = self._months_completed
            total = self._simulation.config.months
            diagnostics = event_diagnostics(self._simulation, month)
            message = str(error) or type(error).__name__
            lines = [f"Run failure while processing {month:%Y-%m}. Stage: {self._phase or 'unavailable'}.", message]
            for item in diagnostics:
                lines.append(
                    f"{item.event_type} {item.event_id}: {item.status}, {item.reason} "
                    f"(journal: {item.transaction_id or 'unavailable'}, "
                    f"engine retry eligible: {'yes' if item.retry_eligible else 'no'})"
                )
            if any(item.retry_eligible for item in diagnostics):
                lines.append("Desktop retry is unavailable. Preserve published results and reset to rerun.")
            if self._simulation.sale_failure_capture is not None:
                self.sale_failure_captured.emit(self._simulation.sale_failure_capture)
                lines.append("Export the captured sale from File → Export sale failure.")
            self.failure_details.emit("\n".join(lines))
            self.failed.emit(message)
            self.status_changed.emit(self._status, count, total)
