"""M7.4 checks for the thread adapter and source-backed Qt views."""

from __future__ import annotations

import os
import time
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, QThread, Qt, Slot
from PySide6.QtWidgets import QApplication

from urbansim.economy.model import EconomyConfig
from urbansim.economy.simulation import MinimalEconomySimulation
from urbansim_app.dashboard_views import ConfigurationPanel, EconomicDashboard, ExperimentDashboard
from urbansim_app.simulation_worker import SimulationWorker


class _Observer(QObject):
    """Small signal sink used to wait for worker results without polling state."""

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.initialized = 0
        self.months = []
        self.status = None
        self.failure = None
        self.completed = False

    @Slot(object, object)
    def on_initialized(self, _config, _government) -> None:
        self.initialized += 1

    @Slot(object, int, int)
    def on_month(self, snapshot, _count: int, _total: int) -> None:
        self.months.append(snapshot)

    @Slot(str, int, int)
    def on_status(self, status: str, _count: int, _total: int) -> None:
        self.status = status

    @Slot(str)
    def on_failure(self, message: str) -> None:
        self.failure = message

    @Slot()
    def on_completed(self) -> None:
        self.completed = True

    def wait_for(self, predicate, timeout: float = 15.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not predicate():
            self.app.processEvents()
            time.sleep(0.005)
        assert predicate(), f"worker wait timed out (status={self.status}, error={self.failure})"


def test_configuration_controls_map_to_validated_engine_config():
    app = QApplication.instance() or QApplication([])
    del app
    panel = ConfigurationPanel()
    config, government = panel.configuration()
    defaults = EconomyConfig()
    assert config.population == defaults.population
    assert config.firm_count == defaults.firm_count
    assert config.positions_per_firm == defaults.positions_per_firm
    assert config.months == defaults.months
    assert config.seed == defaults.seed
    assert government is None

    panel.population.setValue(12)
    panel.firm_count.setValue(3)
    panel.positions.setValue(2)
    panel.months.setValue(2)
    panel.seed.setValue(17)
    panel.wage_offer.setValue(1_234.56)
    panel.government_enabled.setChecked(True)
    panel.tax_rate.setValue(5.25)
    selected, fiscal = panel.configuration()
    assert selected.population == 12
    assert selected.firm_count == 3
    assert selected.positions_per_firm == 2
    assert selected.months == 2
    assert selected.seed == 17
    assert selected.wage_offer_paise == 123_456
    assert fiscal is not None and fiscal.wage_tax_rate_basis_points == 525


def test_worker_reports_an_exception_type_when_the_message_is_empty(monkeypatch):
    app = QApplication.instance() or QApplication([])
    observer = _Observer(app)
    worker = SimulationWorker()
    worker.failed.connect(observer.on_failure)
    worker.status_changed.connect(observer.on_status)
    worker.month_completed.connect(observer.on_month)
    details = []
    worker.failure_details.connect(details.append)

    def fail(*args, **kwargs):
        raise MemoryError

    worker.initialize(EconomyConfig(population=8, firm_count=2), None)
    monkeypatch.setattr(MinimalEconomySimulation, "run_month", fail)
    worker.step()
    assert observer.status == "failed" and not observer.months
    assert observer.failure == "MemoryError"
    assert "Preparing month" in details[0] and "MemoryError" in details[0]


def test_worker_steps_pauses_resumes_resets_and_repeats_seeded_month():
    app = QApplication.instance() or QApplication([])
    observer = _Observer(app)
    thread = QThread()
    worker = SimulationWorker()
    worker._timer.setInterval(1000)
    worker.moveToThread(thread)
    worker.initialized.connect(observer.on_initialized, Qt.ConnectionType.QueuedConnection)
    worker.month_completed.connect(observer.on_month, Qt.ConnectionType.QueuedConnection)
    worker.status_changed.connect(observer.on_status, Qt.ConnectionType.QueuedConnection)
    worker.failed.connect(observer.on_failure, Qt.ConnectionType.QueuedConnection)
    worker.completed.connect(observer.on_completed, Qt.ConnectionType.QueuedConnection)
    thread.finished.connect(worker.deleteLater)
    thread.start()
    config = EconomyConfig(population=12, firm_count=3, positions_per_firm=2, months=3, seed=17)

    try:
        worker.initialize_requested.emit(config, None)
        observer.wait_for(lambda: observer.initialized == 1 and observer.status == "ready")
        assert observer.status == "ready"

        worker.step_requested.emit()
        observer.wait_for(lambda: len(observer.months) == 1)
        first_month = observer.months[0]
        observer.wait_for(lambda: observer.status == "paused")

        worker.start_requested.emit()
        observer.wait_for(lambda: observer.status == "running")
        observer.wait_for(lambda: len(observer.months) >= 2)
        worker.pause_requested.emit()
        observer.wait_for(lambda: observer.status == "paused")
        count_when_paused = len(observer.months)
        assert 2 <= count_when_paused < config.months

        worker.start_requested.emit()
        observer.wait_for(lambda: observer.completed)
        observer.wait_for(lambda: observer.status == "completed")
        assert len(observer.months) == config.months
        assert all(month.ledger_reconciled and month.inventory_reconciled for month in observer.months)
        assert all(month.failed_events == month.rejected_events == 0 for month in observer.months)

        worker.reset_requested.emit()
        observer.wait_for(lambda: observer.initialized == 2)
        observer.wait_for(lambda: observer.status == "ready")
        worker.step_requested.emit()
        observer.wait_for(lambda: len(observer.months) == 4)
        assert observer.months[3].run_id != first_month.run_id
        assert replace(observer.months[3], run_id=first_month.run_id) == first_month
    finally:
        thread.quit()
        thread.wait()


def test_worker_completes_a_default_scale_month():
    app = QApplication.instance() or QApplication([])
    observer = _Observer(app)
    thread = QThread()
    worker = SimulationWorker()
    worker._timer.setInterval(5)
    worker.moveToThread(thread)
    worker.initialized.connect(observer.on_initialized, Qt.ConnectionType.QueuedConnection)
    worker.month_completed.connect(observer.on_month, Qt.ConnectionType.QueuedConnection)
    worker.status_changed.connect(observer.on_status, Qt.ConnectionType.QueuedConnection)
    worker.failed.connect(observer.on_failure, Qt.ConnectionType.QueuedConnection)
    worker.completed.connect(observer.on_completed, Qt.ConnectionType.QueuedConnection)
    thread.finished.connect(worker.deleteLater)
    thread.start()
    config = replace(EconomyConfig(), months=1)

    try:
        worker.initialize_requested.emit(config, None)
        observer.wait_for(lambda: observer.initialized == 1)
        worker.start_requested.emit()
        observer.wait_for(lambda: observer.completed, timeout=90)
        assert len(observer.months) == 1
        assert all(month.population == 100 and len(month.firms) == 10 for month in observer.months)
        assert all(month.ledger_reconciled and month.inventory_reconciled for month in observer.months)
        assert all(month.failed_events == month.rejected_events == 0 for month in observer.months)
    finally:
        thread.quit()
        thread.wait()


def test_dashboard_reads_existing_m6_files_and_keeps_empty_run_honest():
    app = QApplication.instance() or QApplication([])
    del app
    dashboard = EconomicDashboard()
    assert dashboard.month_selector.count() == 0
    assert all(card.value.text() == "—" for card in dashboard.cards)

    experiments = ExperimentDashboard()
    assert experiments.experiment_selector.count() == 4
    assert experiments.seed_selector.count() == 6
    assert "20/20 pairs reconcile" in experiments.integrity_label.text()
    assert experiments.month_table.rowCount() == 12
