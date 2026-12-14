"""UI shell checks; skip cleanly when the optional desktop extra is absent."""

from __future__ import annotations

import os
import json
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("PySide6.QtWebEngineWidgets")

from PySide6.QtCore import QEventLoop, QPoint, QPointF, QSize, QTimer, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QScrollArea, QTabWidget
from PySide6.QtTest import QTest

from urbansim_app.main_window import MainWindow, NAVIGATION_ITEMS
from urbansim_app.map_data import EXPECTED_FEATURES, MAP_DATA_DIR, ensure_display_data, schematic_height_metres


@pytest.fixture(scope="session")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(application):
    instance = MainWindow()
    instance.show()
    application.processEvents()
    yield instance
    _close_window(instance)


def _wait_until(predicate, timeout=60):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(20)
    assert predicate()


def _close_window(window):
    window.close()
    loop = QEventLoop()
    poll = QTimer(interval=20)
    poll.timeout.connect(lambda: loop.quit() if not window.isVisible() else None)
    poll.start()
    if window.isVisible():
        QTimer.singleShot(60_000, loop.quit)
        loop.exec()
    assert not window.isVisible(), (
        window.month_label.text(), window._simulation_thread.isRunning(),
        window.map_widget._worker.isRunning(), window._shutdown_clock.isActive(),
    )
    assert not window._workers_running()
    assert window.map_widget.web_view is None


def test_window_renders_and_has_requested_navigation_and_timeline(window):
    assert window.windowTitle() == "UrbanSim"
    assert tuple(window._navigation_buttons) == NAVIGATION_ITEMS
    assert window._navigation_buttons["Overview"].isChecked()
    assert window.central_workspace.isVisible()
    assert window.map_widget.isVisible()
    assert window.map_widget.web_view is not None
    assert window.month_label.text() == "No simulation loaded"
    assert all(
        not button.isEnabled()
        for button in (window.play_button, window.pause_button, window.step_button, window.reset_button)
    )
    assert not window.progress.isEnabled()
    assert not window.grab().isNull()


def test_sidebars_collapse_independently_and_workspace_expands(window, application):
    window.workspace_splitter.setSizes([270, 900, 310])
    application.processEvents()
    before = window.central_workspace.width()

    assert window.collapse_left_button.arrowType() == Qt.ArrowType.LeftArrow
    assert window.collapse_right_button.arrowType() == Qt.ArrowType.RightArrow
    assert window.expand_left_button.arrowType() == Qt.ArrowType.RightArrow
    assert window.expand_right_button.arrowType() == Qt.ArrowType.LeftArrow

    window.collapse_left_button.click()
    application.processEvents()
    after_left = window.central_workspace.width()
    assert not window.left_sidebar.isVisible()
    assert window.expand_left_button.isVisible()
    assert window.right_sidebar.isVisible()
    assert after_left > before

    window.collapse_right_button.click()
    application.processEvents()
    after_both = window.central_workspace.width()
    assert not window.right_sidebar.isVisible()
    assert window.expand_right_button.isVisible()
    assert after_both > after_left

    window.expand_left_button.click()
    application.processEvents()
    assert window.left_sidebar.isVisible()
    assert not window.right_sidebar.isVisible()
    assert not window.expand_left_button.isVisible()
    assert window.expand_right_button.isVisible()
    assert window.central_workspace.width() > before

    window.toggle_right_action.trigger()
    application.processEvents()
    assert window.right_sidebar.isVisible()
    assert window.toggle_left_action.isChecked()
    assert window.toggle_right_action.isChecked()
    assert not window.expand_right_button.isVisible()


def test_navigation_and_theme_switch_keep_the_same_workspace(window, application):
    window.set_theme("dark")
    workspace = window.central_workspace
    window._navigation_buttons["Experiments"].click()
    assert window.section_label.text() == "EXPERIMENTS"
    assert window.central_workspace is workspace

    dark_stylesheet = application.styleSheet()
    window.theme_button.click()
    assert window.light_theme_action.isChecked()
    assert application.styleSheet() != dark_stylesheet
    assert window.central_workspace is workspace
    window.dark_theme_action.trigger()
    assert window.dark_theme_action.isChecked()
    assert window.central_workspace is workspace


def test_horizontal_splitter_resizes_all_three_sections(window, application):
    window.workspace_splitter.setSizes([320, 880, 280])
    application.processEvents()
    left, centre, right = window.workspace_splitter.sizes()
    assert left >= window.left_sidebar.minimumWidth()
    assert centre >= window.central_workspace.minimumWidth()
    assert right >= window.right_sidebar.minimumWidth()


def test_workspace_content_stays_reachable_when_resized(window, application):
    window.set_theme("dark")
    compact = window.minimumSize()
    default = window.size()
    for size in (default, compact, QSize(1024, 640), QSize(1280, 720), QSize(1760, 1000)):
        window.resize(size)
        application.processEvents()
        assert window.timeline.isVisible()
        for button in (window.play_button, window.pause_button, window.step_button, window.reset_button):
            assert button.isVisible()
            assert button.height() >= button.sizeHint().height()

    window.resize(compact)
    for name, panel, target in (
        ("Configuration", window.configuration_panel, window.configuration_panel.initialize_button),
        ("Experiments", window.experiment_dashboard, window.experiment_dashboard.month_table),
        ("Agents and households", window.dashboard, window.dashboard.household_table),
    ):
        window._navigation_buttons[name].click()
        if name == "Experiments":
            panel.findChild(QTabWidget).setCurrentIndex(1)
        application.processEvents()
        assert window.workspace_stack.currentWidget() is panel
        scroll = panel.findChild(QScrollArea, "PanelScroll")
        assert scroll.horizontalScrollBar().maximum() == 0, name
        assert scroll.verticalScrollBar().maximum() > 0
        scroll.ensureWidgetVisible(target, 0, 0)
        application.processEvents()
        assert scroll.verticalScrollBar().value() > 0
        target_center = target.mapTo(scroll.viewport(), target.rect().center())
        assert scroll.viewport().rect().contains(target_center)
        assert window.timeline.isVisible()


def test_m74_configuration_timeline_dashboard_and_reset(window, application):
    panel = window.configuration_panel
    editor = panel.population.lineEdit()
    editor.selectAll()
    QTest.keyClicks(editor, "12")
    assert panel.population.value() == 12
    wheel = QWheelEvent(
        QPointF(5, 5), QPointF(panel.population.mapToGlobal(QPoint(5, 5))),
        QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False,
    )
    QApplication.sendEvent(panel.population, wheel)
    assert panel.population.value() == 12
    panel.firm_count.setValue(3)
    panel.positions.setValue(2)
    panel.months.setValue(2)
    panel.seed.setValue(17)
    panel.government_enabled.setChecked(True)
    panel.tax_rate.setValue(5)
    panel.initialize_button.click()

    def wait_until(predicate, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not predicate():
            application.processEvents()
            QTest.qWait(5)
        assert predicate(), f"timed out in state {window.simulation_status.text()}"

    wait_until(lambda: window.simulation_status.text() == "Ready")
    assert "first monthly results" in window.dashboard.results_notice.text()
    assert window.dashboard.market_table.rowCount() == 0
    assert "seed 17" in panel.active_configuration.text()
    assert window.play_button.isEnabled()
    window.step_button.click()
    wait_until(lambda: window.progress.value() == 1 and window.simulation_status.text() == "Paused")
    assert len(window.dashboard._history) == 1
    first = window.dashboard._history[0]
    for index, table, expected_rows in (
        (0, window.dashboard.overview_table, None),
        (1, window.dashboard.people_table, len(first.individuals)),
        (1, window.dashboard.household_table, len(first.households)),
        (2, window.dashboard.firm_table, len(first.firms)),
        (3, window.dashboard.market_table, len(first.markets)),
        (4, window.dashboard.government_table, None),
    ):
        window.dashboard.tabs.setCurrentIndex(index)
        assert table.rowCount() > 0
        if expected_rows is not None:
            assert table.rowCount() == expected_rows
    market = first.markets[0]
    assert [window.dashboard.market_table.item(0, col).text() for col in (1, 2, 3)] == [
        str(market.aggregate_demand_units), str(market.fulfilled_units), str(market.unmet_demand_units)
    ]
    assert first.government_actual is not None
    assert window.dashboard.government_table.item(1, 0).text() == "Tax collected"
    assert f"{first.government_actual.tax_collected_paise / 100:,.2f}" in (
        window.dashboard.government_table.item(1, 1).text()
    )

    window.play_button.click()
    wait_until(lambda: window.simulation_status.text() == "Completed")
    assert window.progress.value() == 2
    assert len(window.dashboard._history) == 2
    assert all(item.population == 12 for item in window.dashboard._history)

    window._navigation_buttons["Economy"].click()
    assert window.workspace_stack.currentWidget() is window.dashboard
    assert window.dashboard.overview_table.rowCount() > 0
    snapshot = window.dashboard._history[-1]
    output_paise = sum(firm.production_units for firm in snapshot.firms) * snapshot.markets[0].nominal_price_paise
    assert window.dashboard.overview_table.item(0, 0).text() == "Model GDP estimate"
    assert f"{output_paise / 100:,.2f}" in window.dashboard.overview_table.item(0, 1).text()
    assert window.map_widget is not None
    window.dashboard.month_selector.setCurrentIndex(0)
    assert window.dashboard._selected() is first

    window.reset_button.click()
    wait_until(lambda: window.simulation_status.text() == "Ready")
    assert window.progress.value() == 0
    assert not window.dashboard._history
    assert window.map_widget is not None
    window.step_button.click()
    wait_until(lambda: window.simulation_status.text() == "Paused")
    window.reset_button.click()
    wait_until(lambda: window.simulation_status.text() == "Cancelled")
    assert len(window.dashboard._history) == 1
    assert window.dashboard.market_table.rowCount() == 1
    window.dashboard.set_run_status("failed")
    assert "Failed" in window.dashboard.results_notice.text()
    assert window.dashboard.market_table.rowCount() == 1
    window.dashboard.clear_history()
    assert "failed before any monthly results" in window.dashboard.results_notice.text()
    assert window.dashboard.market_table.rowCount() == 0


def _run_javascript(window, source: str, timeout_ms: int = 5000):
    """Run one small assertion query in WebEngine and wait for its callback."""
    page = window.map_widget.web_view.page()
    loop = QEventLoop()
    result = []
    page.runJavaScript(source, lambda value: (result.append(value), loop.quit()))
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return result[0] if result else None


def test_target_initialization_keeps_gui_running_and_can_cancel(window, application):
    panel = window.configuration_panel
    for control, value in (
        (panel.population, 10_000), (panel.firm_count, 500), (panel.positions, 20),
        (panel.months, 24), (panel.seed, 2026),
    ):
        control.setValue(value)

    def wait_for_status(expected):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and window.simulation_status.text() != expected:
            QTest.qWait(20)
        assert window.simulation_status.text() == expected

    panel.initialize_button.click()
    window.reset_button.click()
    wait_for_status("Cancelled")
    assert not window.play_button.isEnabled()
    assert not window._simulation_history

    labels = []
    phases = []
    window._simulation_worker.initialization_phase.connect(phases.append)
    heartbeat = QTimer(interval=20)
    heartbeat.timeout.connect(lambda: labels.append(window.month_label.text()))
    heartbeat.start()
    panel.initialize_button.click()
    wait_for_status("Ready")
    heartbeat.stop()
    assert window._simulation_config.population == 10_000
    assert window._simulation_config.months == 24
    assert "Preparing scheduler and state snapshots" in phases
    assert len(labels) >= 2

    window.play_button.click()
    _wait_until(window._execution_clock.isActive)
    window.pause_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Paused")
    assert window.progress.value() == 0
    window.play_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Running")
    window.reset_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Cancelled")

    panel.initialize_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Ready")
    window.play_button.click()
    _wait_until(window._execution_clock.isActive)
    window.close()
    assert window.simulation_status.text() == "Shutting down"
    _close_window(window)


def test_close_during_initialization(window):
    window.configuration_panel.population.setValue(10_000)
    window.configuration_panel.initialize_button.click()
    assert window.simulation_status.text().startswith("Initializing")
    _close_window(window)


def test_pause_and_step_an_inflight_month(window, monkeypatch):
    from urbansim.economy.simulation import MinimalEconomySimulation

    original = MinimalEconomySimulation.run_month
    simulations = []

    def slow_month(simulation, *, checkpoint=None):
        simulations.append(simulation)
        for _ in range(30):
            time.sleep(0.02)
            checkpoint("Test workload")
        return original(simulation, checkpoint=checkpoint)

    monkeypatch.setattr(MinimalEconomySimulation, "run_month", slow_month)
    panel = window.configuration_panel
    panel.population.setValue(8)
    panel.firm_count.setValue(2)
    panel.months.setValue(3)
    panel.initialize_button.click()
    _wait_until(window.play_button.isEnabled)
    window.play_button.click()
    _wait_until(lambda: "Test workload" in window.month_label.text())
    window.pause_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Paused")
    assert window.progress.value() == 0
    window.step_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Paused" and window.progress.value() == 1)
    QTest.qWait(350)
    assert len(simulations) == 1
    window.play_button.click()
    _wait_until(lambda: len(simulations) == 2)
    assert simulations[0] is simulations[1]
    _close_window(window)


def _wait_for_map(window, timeout_seconds: float = 60.0):
    """Let Qt dispatch map worker and WebEngine signals until the page is ready."""
    page = window.map_widget.web_view.page()
    loop = QEventLoop()

    def finished(title):
        return title.startswith("UrbanSim map ready") or "error" in title.lower()

    def stop_on_result(title):
        if finished(title):
            loop.quit()

    if not finished(page.title()):
        page.titleChanged.connect(stop_on_result)
        QTimer.singleShot(round(timeout_seconds * 1000), loop.quit)
        loop.exec()
        page.titleChanged.disconnect(stop_on_result)
    if page.title().startswith("UrbanSim map ready"):
        return
    raise AssertionError(
        f"MapLibre did not become ready: title={page.title()!r}, url={page.url().toString()!r}, "
        f"loading={window.map_widget._loading_label.text()!r}, "
        f"bridge={hasattr(window.map_widget, '_bridge')}"
    )


def test_map_data_cache_has_verified_m4_counts_and_wgs84_features():
    manifest = ensure_display_data()
    assert manifest["feature_counts"] == EXPECTED_FEATURES
    assert manifest["source_crs"] == "EPSG:32643"
    assert manifest["display_crs"] == "EPSG:4326"
    assert set(manifest["feature_counts"]) == {"wards", "roads", "landuse", "buildings"}
    for layer, expected_count in EXPECTED_FEATURES.items():
        data = json.loads((MAP_DATA_DIR / f"{layer}.geojson").read_text(encoding="utf-8"))
        assert len(data["features"]) == expected_count
        assert data["features"][0]["id"] == data["features"][0]["properties"]["spatial_id"]
        if layer == "buildings":
            heights = {feature["id"]: feature["properties"]["schematic_height_m"] for feature in data["features"]}
            assert heights == {identifier: schematic_height_metres(identifier) for identifier in heights}
            assert min(heights.values()) == 3 and max(heights.values()) == 36
            assert 0.78 < sum(height <= 12 for height in heights.values()) / expected_count < 0.82
            assert 0.02 < sum(height >= 25 for height in heights.values()) / expected_count < 0.04
        coordinates = data["features"][0]["geometry"]["coordinates"]
        while isinstance(coordinates[0], list):
            coordinates = coordinates[0]
        longitude, latitude = coordinates[:2]
        assert 77.4 < longitude < 77.8
        assert 12.7 < latitude < 13.1


def test_maplibre_loads_offline_layers_and_supports_theme_camera_and_lazy_buildings(window):
    if QApplication.platformName().lower() == "offscreen":
        pytest.skip("MapLibre WebGL rendering needs a native Qt graphical platform")
    _wait_for_map(window)
    page = window.map_widget.web_view.page()
    assert page.url().scheme() == "urbansim"
    assert _run_javascript(window, "document.body.dataset.theme") == "dark"
    assert _run_javascript(window, "document.getElementById('ward-legend').hidden") is True
    assert _run_javascript(window, "window.UrbanSimMap.metrics().backgroundColor") == "#080B14"
    assert _run_javascript(window, "document.getElementById('map-status').textContent").startswith("8 wards · 1,906 roads · offline")
    assert window.map_widget.request_interceptor.blocked_requests == []
    window.resize(window.minimumSize())
    QTest.qWait(250)
    assert _run_javascript(window, """
        (() => {
          const layers = document.querySelector('.layer-panel').getBoundingClientRect();
          const camera = document.querySelector('.camera-panel').getBoundingClientRect();
          const search = document.querySelector('.search-box').getBoundingClientRect();
          return layers.right <= search.left && camera.bottom <= search.top &&
            search.right <= innerWidth && layers.bottom <= innerHeight;
        })()
    """) is True
    assert window.map_widget.web_view.page() is page
    page_destroyed = []
    profile = page.profile()
    page.destroyed.connect(lambda: page_destroyed.append(profile.isOffTheRecord()))
    _close_window(window)
    assert page_destroyed == [True]


def _publish_spatial_closes(window, count=2, *, complete=False):
    def wait_for(predicate):
        loop = QEventLoop()
        poll = QTimer(interval=20)
        poll.timeout.connect(lambda: loop.quit() if predicate() else None)
        deadline = QTimer(singleShot=True, interval=15_000)
        deadline.timeout.connect(loop.quit)
        if not predicate():
            poll.start()
            deadline.start()
            loop.exec()
        assert predicate(), (window.simulation_status.text(), window.month_label.text(),
                             window.simulation_status.toolTip())

    panel = window.configuration_panel
    panel.population.setValue(24)
    panel.firm_count.setValue(8)
    panel.positions.setValue(3)
    panel.months.setValue(count if complete else count + 1)
    panel.scenarios.spatial.setChecked(True)
    panel.initialize_button.click()
    assert window._simulation_status == "initializing", panel.configuration_summary.text()
    wait_for(lambda: window.simulation_status.text() in {"Ready", "Failed"})
    assert window.simulation_status.text() == "Ready", window.simulation_status.toolTip()
    for month in range(1, count + 1):
        window.step_button.click()
        status = "Completed" if complete and month == count else "Paused"
        wait_for(lambda: window.progress.value() == month and window.simulation_status.text() == status)


def test_ward_inspector_and_filtered_tables_follow_history_after_cancellation(window, monkeypatch, tmp_path):
    _publish_spatial_closes(window)
    first, second = window._simulation_history
    ward = max(first.ward_summary.wards, key=lambda row: row.individuals)
    window._show_feature_details({"layer": "wards", "ward_id": ward.ward_id,
                                  "feature_id": f"ward:{ward.ward_id}", "label": f"Ward {ward.ward_id}"})
    assert f"{second.month:%b %Y}" in window.ward_readout.text()
    window.reset_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Cancelled")
    destination = tmp_path / "selected-close.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(destination), "JSON (*.json)"))
    window.export_month_action.trigger()
    _wait_until(lambda: window._pending_export is None)
    exported = json.loads(destination.read_text(encoding="utf-8"))
    assert exported["run_status"] == "cancelled"
    assert exported["scope"] == "selected_month" and len(exported["months"]) == 1
    assert exported["configuration"]["spatial"]["seed"] == second.ward_summary.config.seed
    close = exported["months"][0]
    assert close["month_number"] == 2 and close["month"] == second.month.isoformat()
    assert close["ward_summary"]["method"] == second.ward_summary.method
    assert close["ward_summary"]["provenance"] == second.ward_summary.provenance
    assert sum(row["individuals"] for row in close["ward_summary"]["wards"]) == second.population
    window.previous_month_button.click()
    assert window._selected_ward_summary is first.ward_summary
    assert f"{first.month:%b %Y}" in window.ward_readout.text()
    for label, value in (
        ("People", ward.individuals), ("Households", ward.households), ("Firms", ward.firms),
        ("Employed residents", ward.employed_residents), ("Workplace jobs", ward.workplace_jobs),
        ("Open positions", ward.open_positions),
    ):
        assert f"{label}  {value}" in window.ward_readout.text().splitlines()
    assert "Precise historical entity positions are unavailable" in window.ward_readout.text()
    other = next(row for row in first.ward_summary.wards if row.ward_id != ward.ward_id)
    window.ward_compare.setCurrentIndex(window.ward_compare.findData(other.ward_id))
    assert f"People  {ward.individuals} / {other.individuals}" in window.ward_readout.text().splitlines()
    window.ward_entity_buttons[0].click()
    assert window.dashboard.tabs.currentIndex() == 1
    for table, kind, count in (
        (window.dashboard.people_table, "individuals", ward.individuals),
        (window.dashboard.household_table, "households", ward.households),
        (window.dashboard.firm_table, "firms", ward.firms),
    ):
        model = table.model()
        assert model.rowCount() == count
        assert {model.data(model.index(row, 0), Qt.ItemDataRole.UserRole) for row in range(count)} == {
            key for key, ward_id in getattr(first.ward_summary.membership, kind) if ward_id == ward.ward_id
        }
    person = window.dashboard.people_table.model().index(0, 0)
    window.dashboard.people_table.setCurrentIndex(person)
    assert window.dashboard._detail_request is not None
    assert window.dashboard._detail_request.month == first.month
    window.dashboard.entity_filter.setText("no such entity")
    assert window.dashboard.people_table.rowCount() == 0
    window.dashboard.entity_filter.clear()
    window.ward_entity_buttons[1].click()
    assert window.dashboard.tabs.currentIndex() == 2
    window.dashboard.entity_ward.setCurrentIndex(0)
    assert window.dashboard.people_table.rowCount() == first.population
    window._clear_feature_details()
    assert window.ward_inspection.isHidden()


def test_maplibre_renders_each_published_overlay_and_historical_close(window):
    if QApplication.platformName().lower() == "offscreen":
        pytest.skip("MapLibre WebGL rendering needs a native Qt graphical platform")
    _wait_for_map(window)

    def show_overlay(metric):
        return _run_javascript(window, f"""
            (() => {{
              const select = document.getElementById("ward-overlay");
              select.value = {json.dumps(metric)};
              select.dispatchEvent(new Event("change"));
              return document.getElementById("ward-legend").textContent;
            }})()
        """)

    assert "No published" in show_overlay("individuals")
    _publish_spatial_closes(window)
    _wait_until(lambda: _run_javascript(window, "window.UrbanSimMap.metrics().spatialMonth") == "Feb 2026")
    summary = window._simulation_history[1].ward_summary
    for metric, unit in (
        ("households", "households"), ("individuals", "people"), ("firms", "firms"),
        ("population_per_km2", "people/km²"), ("employed_residents", "employed residents"),
        ("workplace_jobs", "workplace jobs"), ("firms_per_km2", "firms/km²"),
    ):
        assert f"Synthetic · Feb 2026 · {unit}" in show_overlay(metric)
        expression = json.loads(_run_javascript(window, "JSON.stringify(window.UrbanSimMap.metrics().wardFill)"))
        assert expression[:2] == ["match", ["get", "ward_id"]]
        colors = {ward_id: color for ids, color in zip(expression[2:-1:2], expression[3:-1:2])
                  for ward_id in ids}
        shades = ["#203950", "#20627A", "#178EAA", "#32D9EC", "#505063"]
        peak = max(getattr(row, metric) or 0 for row in summary.wards)
        if peak and not metric.endswith("_km2"):
            assert _run_javascript(window, f"""
                Array.from(document.querySelectorAll('#ward-legend > div')).at(-1)
                    .textContent.endsWith(({peak}).toLocaleString())
            """) is True
        for ward in summary.wards:
            value = getattr(ward, metric)
            band = (4 if value is None else 0 if value == 0 else
                    1 if 3 * value <= peak else 2 if 3 * value <= 2 * peak else 3)
            assert colors[ward.ward_id] == shades[band]
    window.reset_button.click()
    _wait_until(lambda: window.simulation_status.text() == "Cancelled")
    window.previous_month_button.click()
    _wait_until(lambda: _run_javascript(window, "window.UrbanSimMap.metrics().spatialMonth") == "Jan 2026")
    assert "Jan 2026" in show_overlay("workplace_jobs")
    window.theme_button.click()
    _wait_until(lambda: _run_javascript(window, "document.body.dataset.theme") == "light")
    assert "Jan 2026" in show_overlay("workplace_jobs")
    snapshot = window._simulation_history[0]
    window._navigation_buttons["Agents and households"].click()
    table = window.dashboard.people_table
    index = table.model().index(0, 0)
    table.setCurrentIndex(index)
    person = index.data(Qt.ItemDataRole.UserRole)
    ward_id = dict(snapshot.ward_summary.membership.individuals)[person]
    window.dashboard.locate_entity_ward.click()
    assert window.workspace_stack.currentWidget() is window.map_widget
    _wait_until(lambda: (window._selected_feature or {}).get("ward_id") == ward_id, timeout=10)
    assert _run_javascript(window, "window.UrbanSimMap.metrics().selectedFeature.featureId") == f"ward:{ward_id}"
    assert window.map_widget.request_interceptor.blocked_requests == []


def test_maplibre_renders_and_filters_all_twelve_compact_closes(window):
    if QApplication.platformName().lower() == "offscreen":
        pytest.skip("MapLibre WebGL rendering needs a native Qt graphical platform")
    _wait_for_map(window)
    _publish_spatial_closes(window, 12, complete=True)
    assert len(window._simulation_history) == 12
    assert _run_javascript(window, """(() => {
        const select = document.getElementById('ward-overlay');
        select.value = 'individuals';
        select.dispatchEvent(new Event('change'));
        return true;
    })()""")
    for index, snapshot in enumerate(window._simulation_history):
        assert snapshot.ledger_reconciled and snapshot.inventory_reconciled
        assert not (snapshot.failed_events or snapshot.rejected_events)
        window.dashboard.month_selector.setCurrentIndex(index)
        month = snapshot.month.strftime("%b %Y")
        ward = next(row for row in snapshot.ward_summary.wards if row.individuals)
        window.dashboard.entity_ward.setCurrentIndex(window.dashboard.entity_ward.findData(ward.ward_id))
        assert window.dashboard.people_table.model().rowCount() == ward.individuals
        assert window.dashboard.household_table.model().rowCount() == ward.households
        assert window.dashboard.firm_table.model().rowCount() == ward.firms
        _wait_until(lambda: _run_javascript(window, f"""
            (() => {{ const m = window.UrbanSimMap.metrics();
                return m.spatialMonth === {json.dumps(month)} && m.loaded &&
                    m.wardFill[0] === 'match' &&
                    document.getElementById('ward-legend').textContent.includes({json.dumps(month)});
            }})()
        """) is True, timeout=12)
    assert window.map_widget.request_interceptor.blocked_requests == []


def test_map_search_inspector_selection_and_layer_reset(window):
    if QApplication.platformName().lower() == "offscreen":
        pytest.skip("MapLibre WebGL rendering needs a native Qt graphical platform")
    _wait_for_map(window)
    page = window.map_widget.web_view.page()
    initial_zoom = _run_javascript(window, "window.UrbanSimMap.metrics().zoom")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if _run_javascript(window, "window.UrbanSimMap.metrics().bridgeReady"):
            break
        QTest.qWait(50)
    assert _run_javascript(window, "window.UrbanSimMap.metrics().bridgeReady") is True
    _run_javascript(window, "(()=>{const e=document.getElementById('geo-search');e.value='ward 1';e.dispatchEvent(new Event('input'));return true})()")
    deadline = time.monotonic() + 3
    results_visible = False
    while time.monotonic() < deadline:
        QApplication.processEvents()
        results_visible = bool(_run_javascript(window, "!document.getElementById('search-results').hidden"))
        if results_visible:
            break
        QTest.qWait(80)
    assert results_visible
    _run_javascript(window, "document.querySelector('#search-results button').click()")
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and window._selected_feature is None:
        QApplication.processEvents()
        QTest.qWait(50)
    assert window._selected_feature["layer"] == "wards"
    assert window._selected_feature["feature_id"] == "ward:1"
    assert window._selected_feature["ward_id"] == 1
    assert _run_javascript(window, "window.UrbanSimMap.metrics().selectedFeature.featureId") == "ward:1"
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if _run_javascript(window, "window.UrbanSimMap.metrics().zoom") > initial_zoom + 0.1:
            break
        QTest.qWait(50)
    assert _run_javascript(window, "window.UrbanSimMap.metrics().zoom") > initial_zoom + 0.1
    labels = {label.text() for label in window.infrastructure.findChildren(QLabel)}
    assert {"26,615", "Google Open Buildings v3", "WARD COVERAGE"} <= labels
    window.infrastructure._request_spatial("nodes")
    _wait_until(lambda: "Containing ward: 1" in window.infrastructure.spatial_result.text(), timeout=10)
    assert "EPSG:32643" in window.infrastructure.spatial_result.text()
    window.infrastructure._request_spatial("footprints")
    _wait_until(lambda: "Ward 1:" in window.infrastructure.spatial_result.text(), timeout=10)
    window.resize(window.minimumSize())
    window._navigation_buttons["Infrastructure"].click()
    QApplication.processEvents()
    scroll = window.infrastructure.findChild(QScrollArea, "PanelScroll")
    assert scroll.verticalScrollBar().maximum() > 0
    assert scroll.horizontalScrollBar().maximum() == 0
    window._navigation_buttons["Overview"].click()

    _run_javascript(window, "(()=>{document.getElementById('landuse-toggle').checked=true;document.getElementById('landuse-toggle').dispatchEvent(new Event('change'));document.getElementById('reset-layers').click();return true})()")
    visible = json.loads(_run_javascript(window, "JSON.stringify(window.UrbanSimMap.metrics().visibleLayers)"))
    assert visible == {"wards": True, "roads": True, "landuse": False, "buildings": False}
    assert _run_javascript(window, "window.UrbanSimMap.metrics().selectedFeature.featureId") == "ward:1"

    window.map_widget.clear_selection()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and window._selected_feature is not None:
        QApplication.processEvents()
        QTest.qWait(50)
    assert window._selected_feature is None

    window.set_theme("light")
    QTest.qWait(100)
    assert _run_javascript(window, "document.body.dataset.theme") == "light"
    assert _run_javascript(window, "window.UrbanSimMap.metrics().backgroundColor") == "#EAF0F6"
    assert page is window.map_widget.web_view.page()

    for control, layer, enabled in (
        ("wards-toggle", "wards", False),
        ("roads-toggle", "roads", False),
        ("landuse-toggle", "landuse", True),
    ):
        _run_javascript(
            window,
            f"(()=>{{const e=document.getElementById('{control}');e.checked={str(enabled).lower()};e.dispatchEvent(new Event('change'));return true}})()",
        )
        visible = json.loads(_run_javascript(window, "JSON.stringify(window.UrbanSimMap.metrics().visibleLayers)"))
        assert visible[layer] is enabled

    _run_javascript(window, "document.getElementById('topdown-camera').click()")
    deadline = time.monotonic() + 3
    pitch = float(_run_javascript(window, "window.UrbanSimMap.metrics().pitch"))
    while time.monotonic() < deadline and pitch >= 1:
        QTest.qWait(50)
        pitch = float(_run_javascript(window, "window.UrbanSimMap.metrics().pitch"))
    assert pitch < 1
    _run_javascript(window, "document.getElementById('hybrid-camera').click()")
    deadline = time.monotonic() + 3
    pitch = float(_run_javascript(window, "window.UrbanSimMap.metrics().pitch"))
    while time.monotonic() < deadline and pitch <= 40:
        QTest.qWait(50)
        pitch = float(_run_javascript(window, "window.UrbanSimMap.metrics().pitch"))
    assert pitch > 40

    assert _run_javascript(window, "window.UrbanSimMap.metrics().buildingRenderMs") in (None, "")
    _run_javascript(window, "(()=>{const e=document.getElementById('buildings-toggle');e.checked=true;e.dispatchEvent(new Event('change'));return true})()")
    deadline = time.monotonic() + 30
    building_ms = None
    while time.monotonic() < deadline:
        QApplication.processEvents()
        value = _run_javascript(window, "window.UrbanSimMap.metrics().buildingRenderMs", 1000)
        if value not in (None, ""):
            building_ms = float(value)
            break
        QTest.qWait(100)
    assert building_ms is not None
    assert building_ms < 15000
    assert _run_javascript(window, "window.UrbanSimMap.metrics().schematicBuildingsVisible") is False
    _run_javascript(window, "document.getElementById('extrusion-toggle').click()")
    assert _run_javascript(window, "window.UrbanSimMap.metrics().schematicBuildingsVisible") is True
    assert "not measured" in _run_javascript(window, "document.getElementById('extrusion-toggle').parentElement.textContent")
    _run_javascript(window, "document.getElementById('extrusion-toggle').click()")
    assert _run_javascript(window, "window.UrbanSimMap.metrics().schematicBuildingsVisible") is False
    assert window.map_widget.request_interceptor.blocked_requests == []
