"""Phase 4 diagnostics, spatial query and desktop data-flow checks."""

import hashlib
import json
import os
from pathlib import Path
from time import monotonic
from uuid import UUID

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from urbansim.economy.metrics import IndividualMetrics
from urbansim.geography import load_south_study_area
from urbansim_app import map_widget
from urbansim_app.dashboard_views import EntityTable, InfrastructurePanel
from urbansim_app.diagnostics import environment_checks
from urbansim_app.feature_repository import GeoFeatureRepository
from urbansim_app.main_window import MainWindow
from urbansim_app.spatial_lookup import SpatialLookup, SpatialRequest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_manifest_status_distinguishes_missing_corrupt_and_valid(tmp_path):
    (tmp_path / "data").mkdir()
    directory = tmp_path / "data"
    assert any(check.status == "Unavailable" and "manifest" in check.name
               for check in environment_checks(tmp_path, directory))
    (directory / "fixture").write_bytes(b"input")
    entry = {"data/fixture": {"bytes": 5, "sha256": hashlib.sha256(b"input").hexdigest()}}
    (directory / "distribution-v1.json").write_text(json.dumps({"files": {
        "m4_git": entry, "m4_git_reuse_terms_unresolved": entry, "m6_git": entry,
    }}), encoding="utf-8")
    checks = {check.name: check.status for check in environment_checks(tmp_path, directory)}
    assert checks["Archived M6"] == checks["Export directory"] == "Passed"
    (directory / "fixture").write_bytes(b"changed")
    checks = {check.name: check.status for check in environment_checks(tmp_path, directory / "missing")}
    assert checks["Archived M6"] == checks["Export directory"] == "Failed"


def test_map_missing_dependency_keeps_explicit_unavailable_state(app, monkeypatch):
    monkeypatch.setattr(map_widget, "QWebEngineView", None)
    workspace = map_widget.MapWorkspace()
    assert workspace.web_view is None
    assert workspace.data_status == "Not checked"
    assert workspace.page_status == "Unavailable"
    assert "interpreter" in workspace.map_error


def test_m4_lookup_uses_display_axis_order_and_bounded_results(app):
    spatial = load_south_study_area(ROOT)
    repository = GeoFeatureRepository(spatial)
    ward = repository.inspect("wards", "ward:1")
    lookup = SpatialLookup(spatial)
    report = lookup.query(SpatialRequest(1, "nodes", longitude=ward["longitude"], latitude=ward["latitude"]))
    assert "Containing ward: 1" in report
    assert "EPSG:32643" in report and "WGS84" in report
    assert "undirected degree" in report and "source ward IDs" in report
    assert len(report.splitlines()) <= 13
    buildings = lookup.query(SpatialRequest(2, "footprints", ward_id=1))
    assert f"{len(spatial.buildings_in_ward(1)):,} assigned" in buildings
    assert len(buildings.splitlines()) == 21
    later = lookup.query(SpatialRequest(3, "footprints", ward_id=1, offset=20))
    assert set(buildings.splitlines()[1:]).isdisjoint(later.splitlines()[1:])
    with pytest.raises(ValueError, match="WGS84"):
        lookup.query(SpatialRequest(4, "nodes", longitude=float("nan"), latitude=12.9))
    with pytest.raises(ValueError, match="Radius"):
        lookup.query(SpatialRequest(5, "nodes", longitude=77.59, latitude=12.9, radius_m=2000))


def test_spatial_ui_ignores_replaced_requests(app):
    panel = InfrastructurePanel()
    panel.show_coverage(({"wards": 1, "roads": 0, "buildings": 0, "landuse": 0}, (("Ward 1", []),)))
    requests = []
    panel.spatial_requested.connect(requests.append)
    panel._request_spatial("footprints")
    panel._request_spatial("nodes")
    panel.show_spatial_result(requests[0], "old")
    assert "old" not in panel.spatial_result.text()
    panel.show_spatial_result(requests[1], "current")
    assert panel.spatial_result.text() == "current"


def test_large_model_shares_immutable_records_and_filters_full_identity(app):
    rows = tuple(IndividualMetrics(UUID(int=i), 111, 0, 222, 222) for i in range(10_000))
    table = EntityTable(("Individual", "Employment status", "Income"), ("individual_id", "employment_status", "income_paise"))
    model = table.model()
    statuses = tuple((str(row.individual_id), "employed" if n % 2 else "unemployed") for n, row in enumerate(rows))
    model.set_rows(rows, statuses)
    assert model.rows is rows
    assert model.rowCount() == 10000
    model.set_filter("employed")
    assert model.rowCount() == 5000
    model.set_filter(str(rows[-1].individual_id))
    assert model.rowCount() == 1
    assert model.index(0, 0).data(Qt.ItemDataRole.UserRole) == rows[-1].individual_id
    assert model.index(0, 0).data(Qt.ItemDataRole.UserRole + 1) is rows[-1]
    assert model.index(0, 2).data() == "₹1.11"
    model.set_filter("")
    assert model.rowCount() == 10000


def test_desktop_diagnostics_and_scoped_inspection_exports(app, tmp_path, monkeypatch):
    monkeypatch.setattr(map_widget, "QWebEngineView", None)
    window = MainWindow()
    window.show()

    def wait_until(predicate):
        limit = monotonic() + 20
        while not predicate() and monotonic() < limit:
            QTest.qWait(10)
        assert predicate()

    def export_to(path, action):
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(path), "JSON (*.json)"))
        action()
        wait_until(lambda: window._pending_export is None)
        return json.loads(path.read_text(encoding="utf-8"))

    try:
        window._export_directory = tmp_path
        window._show_diagnostics()
        wait_until(lambda: window._diagnostics_dialog.save.isEnabled())
        report = window._diagnostics_dialog.report_view.toPlainText()
        assert "Unavailable · Qt map imports" in report
        assert "Passed · Archived M6" in report
        assert "Not checked · Offline isolation" in report
        window._diagnostics_dialog.close()
        panel = window.configuration_panel
        panel.population.setValue(6)
        panel.firm_count.setValue(1)
        panel.positions.setValue(1)
        panel.months.setValue(2)
        panel.initialize_button.click()
        wait_until(window.step_button.isEnabled)
        accepted = export_to(tmp_path / "configuration.json", window._export_effective_configuration)
        assert accepted["scope"] == "accepted_configuration"
        assert accepted["configuration"]["economy"]["population"] == 6
        window.step_button.click()
        wait_until(lambda: window._simulation_status == "paused")
        snapshot = window._simulation_history[0]
        window.dashboard.tabs.setCurrentIndex(1)
        first = snapshot.individuals[0]
        window.dashboard.entity_filter.setText(str(first.individual_id))
        window.dashboard.people_table.selectRow(0)
        wait_until(lambda: "Latest month close" in window.dashboard.person_detail.text())
        inspection = export_to(tmp_path / "person.json", window._export_inspection)
        assert inspection["scope"] == "published_entity_month"
        assert inspection["run_id"] == accepted["run_id"] == snapshot.run_id
        assert inspection["metrics"]["income_paise"] == first.income_paise
        window.dashboard.tabs.setCurrentIndex(4)
        finance = window.dashboard.finance_panel
        finance.section.setCurrentText("Journals")
        finance.inspect_button.click()
        wait_until(lambda: finance.inspection_report() is not None)
        ledger = export_to(tmp_path / "journals.json", window._export_inspection)
        assert ledger["scope"] == "finance_boundary_lookup"
        assert ledger["run_id"] == accepted["run_id"]
        assert "debits" in ledger["report"] and "credits" in ledger["report"]
    finally:
        window.close()
        wait_until(lambda: not window.isVisible() and not window._workers_running())
