"""Phase 2 desktop configuration, inspection and provenance contracts."""

from dataclasses import replace
import json
import os
from uuid import UUID

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from urbansim.economy.model import EconomyConfig, GovernmentConfig
from urbansim.economy.simulation import EventFailure, MinimalEconomySimulation
from urbansim.simulation.event_transaction import EconomicEventStatus
from urbansim_app.dashboard_views import ConfigurationPanel, EconomicDashboard
from urbansim_app.exports import simulation_export
from urbansim_app.inspection import event_diagnostics
from urbansim_app.simulation_worker import SimulationWorker


@pytest.fixture
def application():
    return QApplication.instance() or QApplication([])


def test_defaults_preserve_seeded_metrics_and_ordered_journals(application):
    panel = ConfigurationPanel()
    config, government = panel.configuration()
    assert config == EconomyConfig()
    assert government is None
    worker = SimulationWorker()
    snapshots = []
    worker.month_completed.connect(lambda snapshot, count, total: snapshots.append(snapshot))
    worker.initialize(config, government)
    worker.step()
    baseline = MinimalEconomySimulation()
    _, metrics = baseline.run_month()
    assert snapshots[0].individuals == metrics.individuals
    assert snapshots[0].firms == metrics.firms
    assert worker._simulation.metrics == baseline.metrics
    assert worker._simulation.ledger.posted_transactions == baseline.ledger.posted_transactions


def test_advanced_controls_and_validation_use_backend_configuration(application):
    panel = ConfigurationPanel()
    requests = []
    panel.initialize_requested.connect(lambda *request: requests.append(request))
    panel.dynamic_pricing.setChecked(True)
    panel.price_ceiling.setValue(1)
    panel.initialize_button.click()
    assert not requests
    assert "initial price" in panel.configuration_summary.text()
    panel.price_ceiling.setValue(1000)
    panel.price_adjustment.setValue(500)
    panel.advanced_inputs["household_size"].setValue(2)
    panel.advanced_inputs["monthly_household_contribution_paise"].setValue(1.25)
    panel.advanced_inputs["labour_hours_per_unit"].setValue(10)
    panel.initialize_button.click()
    worker = SimulationWorker()
    worker.initialize(*requests[0])
    accepted = worker._simulation.config
    panel.set_active_configuration(*requests[0])
    panel.advanced_inputs["household_size"].setValue(3)
    assert accepted.household_size == 2
    assert accepted.monthly_household_contribution_paise == 125
    assert accepted.labour_hours_per_unit == 10
    assert accepted.dynamic_price_config.adjustment_basis_points == 500
    assert '"household_size": 2' in panel.accepted_values.text()
    assert '"household_size": 3' in panel.draft_values.text()

    errors = []
    worker.failed.connect(errors.append)
    invalid_fiscal = GovernmentConfig(monthly_procurement_paise=100, procurement_firm_ids=(UUID(int=1),))
    worker.initialize(accepted, invalid_fiscal)
    assert worker._simulation is None
    assert any("unknown firm" in error for error in errors)


def test_full_uuid_detail_history_and_stale_reply(application):
    config = EconomyConfig(population=8, firm_count=2, positions_per_firm=2, months=2)
    worker = SimulationWorker()
    dashboard = EconomicDashboard()
    history = []
    worker.month_completed.connect(lambda snapshot, count, total: history.append(snapshot))
    dashboard.detail_requested.connect(worker.inspect_entity)
    worker.detail_ready.connect(dashboard.show_entity_detail)
    worker.initialize(config, None)
    worker.step()
    dashboard.set_history(history)
    first = history[0]

    for table, label, expected_id, key in (
        (dashboard.people_table, dashboard.person_detail, first.individuals[0].individual_id, "Employment status"),
        (dashboard.household_table, dashboard.household_detail, first.households[0].household_id, "Member:"),
        (dashboard.firm_table, dashboard.firm_detail, first.firms[0].firm_id, "Positions:"),
    ):
        model = table.model()
        index = model.index(0, 0)
        assert isinstance(index.data(Qt.ItemDataRole.UserRole), UUID)
        assert index.data(Qt.ItemDataRole.UserRole) == expected_id
        assert index.data() == str(expected_id)[:8]
        table.selectRow(0)
        assert str(expected_id) in label.text()
        assert key in label.text()
    previous = dashboard._detail_request
    worker.step()
    dashboard.set_history(history)
    dashboard.month_selector.setCurrentIndex(0)
    dashboard.people_table.selectRow(0)
    assert "Historical month close" in dashboard.person_detail.text()
    dashboard.show_entity_detail(previous, "STALE")
    assert "STALE" not in dashboard.firm_detail.text()
    history_payload = json.loads(simulation_export(tuple(history), config, None, run_status="completed"))
    assert history_payload["run_id"] == first.run_id
    assert history_payload["exported_at"].endswith("+00:00")
    assert history_payload["run_status"] == "completed"
    assert history_payload["provenance"]["configuration_fingerprint"]
    assert history_payload["provenance"]["published_history_validation"]["ledger_reconciled"]
    assert history_payload["provenance"]["enabled_modules"]["dynamic_pricing"] is False
    assert len(history_payload["months"]) == 2


def test_diagnostics_distinguish_zero_unavailable_and_rejected(application):
    config = EconomyConfig(population=4, firm_count=1, positions_per_firm=1, months=1)
    worker = SimulationWorker()
    history = []
    worker.month_completed.connect(lambda snapshot, count, total: history.append(snapshot))
    worker.initialize(config, None)
    worker.step()
    dashboard = EconomicDashboard()
    dashboard.set_history(history)
    assert dashboard.diagnostics.text() == "No failed or rejected events."
    snapshot = replace(history[0], event_diagnostics=None)
    dashboard.set_history([snapshot])
    assert "not captured" in dashboard.diagnostics.text()
    simulation = worker._simulation
    # Existing engine failure record shape, independent of how settlement arrived here.
    event_id = UUID(int=2)
    simulation._failures.append(EventFailure(
        event_id, "budget rejection", snapshot.month, EconomicEventStatus.REJECTED, "Budget exhausted",
    ))
    details = event_diagnostics(simulation, snapshot.month)
    dashboard.set_history([replace(snapshot, rejected_events=1, event_diagnostics=details)])
    assert "Budget exhausted" in dashboard.diagnostics.text()
    assert str(event_id) in dashboard.diagnostics.text()
    assert "Engine retry eligible: no" in dashboard.diagnostics.text()
