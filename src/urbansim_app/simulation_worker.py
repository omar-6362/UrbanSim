"""Thread-owned adapter for stepping the existing economy by month."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from threading import Condition, Event

from PySide6.QtCore import QObject, QTimer, Qt, Signal, Slot

from urbansim.economy.metrics import (
    ExternalTradeMetrics,
    FirmMetrics,
    HouseholdMetrics,
    IndividualMetrics,
    MonthlyMetrics,
    ProductMarketMetrics,
)
from urbansim.economy.model import (
    EconomyConfig,
    GovernmentConfig,
    GovernmentMonthlyActual,
    ShockApplicationRecord,
)
from urbansim.economy.simulation import MonthCancelled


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
    initialize_requested = Signal(object, object)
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
        self.start_requested.connect(self.start_or_resume, Qt.ConnectionType.QueuedConnection)
        self.pause_requested.connect(self.request_pause, Qt.ConnectionType.DirectConnection)
        self.pause_requested.connect(self.pause, Qt.ConnectionType.QueuedConnection)
        self.step_requested.connect(self.step, Qt.ConnectionType.QueuedConnection)
        self.reset_requested.connect(self.reset, Qt.ConnectionType.QueuedConnection)
        self.cancel_requested.connect(self.cancel, Qt.ConnectionType.QueuedConnection)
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
    def initialize(
        self,
        config: EconomyConfig,
        government_config: GovernmentConfig | None,
    ) -> None:
        """Create a fresh simulation entirely inside the worker thread."""
        self._timer.stop()
        self._configuration = config
        self._government_config = government_config
        self._simulation = None
        self._completed_run = None
        self._months_completed = 0
        self._status = "initializing"
        self.status_changed.emit(self._status, 0, config.months)
        try:
            from urbansim.economy.simulation import MinimalEconomySimulation

            simulation = MinimalEconomySimulation(
                config,
                government_config=government_config,
                report_phase=self._report_initialization_phase,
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
            self.failed.emit(str(error))
            self.status_changed.emit(self._status, 0, config.months)
            return
        finally:
            self._cancel_initialization.clear()

        self._simulation = simulation
        self._completed_run = None
        self._months_completed = 0
        self._status = "ready"
        self.initialized.emit(config, government_config)
        self.status_changed.emit(self._status, 0, config.months)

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
        self.initialize(self._configuration, self._government_config)

    @Slot()
    def _advance_one_month(self) -> None:
        if self._simulation is None:
            return
        try:
            self._checkpoint("Preparing month")
            _, metrics = self._simulation.run_month(checkpoint=self._checkpoint)
            self._checkpoint("Publishing monthly snapshot")
            self._months_completed += 1
            count = self._months_completed
            total = self._simulation.config.months
            employment_status = tuple(sorted(
                ((str(person_id), person.status.value) for person_id, person in self._simulation.state.individuals.items()),
                key=lambda item: item[0],
            ))
            snapshot = MonthlySnapshot.from_metrics(metrics, employment_status)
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
            self.failed.emit(str(error))
            self.status_changed.emit(self._status, count, total)
