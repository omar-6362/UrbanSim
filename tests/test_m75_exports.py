"""Check M7.5 export provenance, display parity, and Windows data discovery."""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import time
from decimal import Decimal

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from urbansim.economy.model import EconomyConfig, GovernmentConfig
from urbansim.economy import simulation
from urbansim.economy.sale_replay import load_capture
from urbansim.economy.simulation import MinimalEconomySimulation
from urbansim_app import map_widget
from urbansim_app.dashboard_views import EconomicDashboard, ExperimentDashboard, M6_OUTPUT
from urbansim_app.data_paths import DATA_ROOT, desktop_data_root
from urbansim_app.exports import json_text, simulation_export, write_new_export
from urbansim_app.main_window import MainWindow
from urbansim_app.simulation_worker import MonthlySnapshot


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_history_csv_and_selected_json_follow_engine_metrics(app):
    config = EconomyConfig(population=8, firm_count=2, positions_per_firm=2, months=3, seed=29)
    government = GovernmentConfig(wage_tax_rate_basis_points=525)
    engine = MinimalEconomySimulation(config, government_config=government)
    snapshots = []
    for _ in range(2):
        _, metrics = engine.run_month()
        statuses = tuple((str(person_id), person.status.value) for person_id, person in engine.state.individuals.items())
        snapshots.append(MonthlySnapshot.from_metrics(metrics, statuses))
    history = tuple(snapshots)
    repeat = MinimalEconomySimulation(config, government_config=government)
    first_metrics = repeat.run_month()[1]
    assert first_metrics.individuals == history[0].individuals
    assert first_metrics.firms == history[0].firms
    assert first_metrics.government_actual == history[0].government_actual

    rows = list(csv.DictReader(io.StringIO(simulation_export(history, config, government, csv_format=True))))
    assert [row["month_number"] for row in rows] == ["1", "2"]
    assert rows[0]["months_configured"] == "3"
    assert rows[0]["months_completed"] == "2"
    assert rows[0]["seed"] == "29"
    assert rows[0]["ledger_reconciled"] == rows[0]["inventory_reconciled"] == "True"
    assert rows[0]["failed_events_count"] == rows[0]["rejected_events_count"] == "0"
    assert json.loads(rows[0]["configuration_json"])["government"]["wage_tax_rate_basis_points"] == 525
    assert int(rows[0]["consumer_spending_paise"]) == sum(person.consumption_paise for person in first_metrics.individuals)
    assert int(rows[0]["wage_tax_assessed_paise"]) == first_metrics.government_actual.tax_assessed_paise

    selected = json.loads(simulation_export(history, config, government, selected_index=0))
    complete = json.loads(simulation_export(history, config, government))
    assert selected["scope"] == "selected_month"
    assert selected["months"] == complete["months"][:1]
    detail = selected["months"][0]
    assert detail["individuals"][0]["individual_id"] == str(first_metrics.individuals[0].individual_id)
    assert detail["firms"][0]["profit_paise"] == first_metrics.firms[0].profit_paise
    assert detail["markets"][0]["real_price_basis_points"] == first_metrics.markets[0].real_price_basis_points
    assert detail["government_actual"]["tax_assessed_paise"] == first_metrics.government_actual.tax_assessed_paise
    assert detail["external_trade"] is None

    dashboard = EconomicDashboard()
    dashboard.set_history(snapshots)
    dashboard.month_selector.setCurrentIndex(0)
    consumption_inr = Decimal(rows[0]["consumer_spending_paise"]) / 100
    assert dashboard.cards[2].value.text() == f"₹{consumption_inr:,.2f}"
    assert dashboard.market_table.item(0, 5).text() == f"{first_metrics.markets[0].real_price_basis_points / 100:.2f}%"


def test_export_sale_failure_before_any_close(app, tmp_path, monkeypatch):
    monkeypatch.setattr(map_widget, "QWebEngineView", None)

    def fail(*args):
        raise MemoryError

    monkeypatch.setattr(simulation, "apply_sale", fail)
    window = MainWindow()

    def wait_for(predicate):
        deadline = time.monotonic() + 15
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert predicate(), window.simulation_status.text()

    try:
        panel = window.configuration_panel
        panel.population.setValue(24)
        panel.firm_count.setValue(4)
        panel.months.setValue(1)
        panel.initialize_button.click()
        wait_for(window.step_button.isEnabled)
        window.step_button.click()
        wait_for(lambda: window._simulation_status == "failed")
        assert not window._simulation_history and not window.export_history_action.isEnabled()
        assert window.export_sale_failure_action.isEnabled()
        path = tmp_path / "sale.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(path), "JSON (*.json)"))
        window.export_sale_failure_action.trigger()
        wait_for(lambda: window._pending_export is None)
        capture = load_capture(path.read_text(encoding="utf-8"))
        assert capture.failure.exception_type == "MemoryError"
        assert capture.failure.phase == "preparation"
        assert capture.context.event_type == "sale"
    finally:
        window.close()
        wait_for(lambda: not window._workers_running())


def test_file_actions_export_active_run_and_disable_after_reset(app, tmp_path, monkeypatch):
    # Exporting is also supported in the desktop-only install. Leave WebEngine
    # startup and shutdown to the tests that exercise the map.
    monkeypatch.setattr(map_widget, "QWebEngineView", None)
    window = MainWindow()
    panel = window.configuration_panel
    assert not window.export_history_action.isEnabled()
    assert not window.export_month_action.isEnabled()

    def wait_for(predicate):
        deadline = time.monotonic() + 15
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(10)
        assert predicate(), window.simulation_status.text()

    try:
        panel.population.setValue(8)
        panel.firm_count.setValue(2)
        panel.positions.setValue(2)
        panel.months.setValue(2)
        panel.seed.setValue(123)
        panel.initialize_button.click()
        wait_for(window.step_button.isEnabled)
        window.step_button.click()
        wait_for(lambda: window.progress.value() == 1)
        panel.seed.setValue(456)

        month_path = tmp_path / "month"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(month_path), "JSON (*.json)"))
        window.export_month_action.trigger()
        wait_for(lambda: window._pending_export is None)
        payload = json.loads(month_path.with_suffix(".json").read_text(encoding="utf-8"))
        assert payload["configuration"]["economy"]["seed"] == 123
        assert payload["months"][0]["month_number"] == 1
        assert payload["months"][0]["summary"]["wage_tax_assessed_paise"] is None
        window.dashboard.trend_selector.setCurrentIndex(10)
        assert not window.dashboard.chart.x_labels
        assert "unavailable" in window.dashboard.chart.empty_text

        history_path = tmp_path / "history.csv"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(history_path), "CSV (*.csv)"))
        window.export_history_action.trigger()
        wait_for(lambda: window._pending_export is None)
        row = next(csv.DictReader(io.StringIO(history_path.read_text(encoding="utf-8"))))
        assert row["seed"] == "123" and row["wage_tax_assessed_paise"] == ""

        comparison_path = tmp_path / "comparison.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(comparison_path), "JSON (*.json)"))
        window.export_experiment_action.trigger()
        wait_for(lambda: window._pending_export is None)
        comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
        assert comparison["scenario"] == window.experiment_dashboard.experiment_selector.currentData()
        assert len(comparison["monthly_comparison"]) == 12

        window.reset_button.click()
        wait_for(lambda: window.simulation_status.text() == "Cancelled")
        assert window.export_month_action.isEnabled()
        window.reset_button.click()
        wait_for(lambda: window.progress.value() == 0)
        assert not window.export_history_action.isEnabled()
        assert not window.export_month_action.isEnabled()
    finally:
        window.close()
        wait_for(lambda: not window.isVisible() and not window._workers_running())


def test_m6_comparison_uses_saved_points_and_checks_arm_coverage(app):
    experiments = ExperimentDashboard()
    experiments.experiment_selector.setCurrentIndex(experiments.experiment_selector.findData("demand_increase"))
    experiments.metric_selector.setCurrentIndex(experiments.metric_selector.findData("month12_nominal_price_paise"))
    assert experiments.month_table.rowCount() == 12
    assert "INR per unit" in experiments.baseline_chart.title
    assert "20/20 pairs reconcile" in experiments.integrity_label.text()

    experiments.seed_selector.setCurrentIndex(experiments.seed_selector.findData("2028"))
    result = json.loads(json_text(experiments.comparison))
    assert result["selected_monthly_seed"] == 2028
    assert result["unit"] == "paise per unit"
    assert len(result["per_seed"]) == len(result["paired_run_configurations"]) == 5
    assert len(result["monthly_comparison"]) == 12
    assert all(row["seed_count"] == 1 for row in result["monthly_comparison"])
    with (M6_OUTPUT / "m6_monthly_paired_differences.csv").open(newline="", encoding="utf-8") as source:
        original = [row for row in csv.DictReader(source)
                    if row["experiment_id"] == result["scenario"] and row["metric"] == result["monthly_metric"]]
    expected = [row for row in original if row["seed"] == "2028"]
    for saved, exported in zip(expected, result["monthly_comparison"], strict=True):
        assert exported["month"] == saved["month"]
        for field in ("baseline", "intervention", "difference"):
            assert Decimal(exported[field]) == Decimal(saved[field])
    assert experiments.baseline_chart.series[0][1][0] == float(Decimal(expected[0]["baseline"]) / 100)

    experiments.seed_selector.setCurrentIndex(0)
    first = experiments.comparison["monthly_comparison"][0]
    peers = [row for row in original if row["month"] == first["month"]]
    assert first["seed_count"] == len(peers) == 5
    assert first["baseline"] == sum(Decimal(row["baseline"]) for row in peers) / 5

    experiments._scenario_monthly.pop()
    assert "not complete" in experiments._integrity_summary()


def test_exports_refuse_overwrite_and_bundle_uses_executable_directory(tmp_path, monkeypatch):
    output = tmp_path / "report.json"
    write_new_export(output, '{"value":"₹"}\n')
    with pytest.raises(FileExistsError):
        write_new_export(output, "different")
    assert output.read_text(encoding="utf-8") == '{"value":"₹"}\n'
    assert (DATA_ROOT / "pyproject.toml").is_file()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "UrbanSim.exe"))
    assert desktop_data_root() == tmp_path
