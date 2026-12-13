"""UI shell checks; skip cleanly when the optional desktop extra is absent."""

from __future__ import annotations

import os
import json
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("PySide6.QtWebEngineWidgets")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from urbansim_app.main_window import MainWindow, NAVIGATION_ITEMS
from urbansim_app.map_data import EXPECTED_FEATURES, MAP_DATA_DIR, ensure_display_data


@pytest.fixture(scope="session")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(application):
    instance = MainWindow()
    instance.show()
    application.processEvents()
    yield instance
    instance.close()
    application.processEvents()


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

    window.toggle_left_action.setChecked(False)
    application.processEvents()
    after_left = window.central_workspace.width()
    assert not window.left_sidebar.isVisible()
    assert window.right_sidebar.isVisible()
    assert after_left > before

    window.toggle_right_action.setChecked(False)
    application.processEvents()
    after_both = window.central_workspace.width()
    assert not window.right_sidebar.isVisible()
    assert after_both > after_left

    window.toggle_left_action.setChecked(True)
    application.processEvents()
    assert window.left_sidebar.isVisible()
    assert not window.right_sidebar.isVisible()


def test_navigation_and_theme_switch_keep_the_same_workspace(window, application):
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
    assert left >= 220
    assert centre >= 420
    assert right >= 240


def test_m74_configuration_timeline_dashboard_and_reset(window, application):
    panel = window.configuration_panel
    panel.population.setValue(12)
    panel.firm_count.setValue(3)
    panel.positions.setValue(2)
    panel.months.setValue(2)
    panel.seed.setValue(17)
    panel.initialize_button.click()

    def wait_until(predicate, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and not predicate():
            application.processEvents()
            QTest.qWait(5)
        assert predicate(), f"timed out in state {window.simulation_status.text()}"

    wait_until(lambda: window.simulation_status.text() == "Ready")
    assert "seed 17" in panel.active_configuration.text()
    assert window.play_button.isEnabled()
    window.step_button.click()
    wait_until(lambda: window.progress.value() == 1 and window.simulation_status.text() == "Paused")
    assert len(window.dashboard._history) == 1

    window.play_button.click()
    wait_until(lambda: window.simulation_status.text() == "Completed")
    assert window.progress.value() == 2
    assert len(window.dashboard._history) == 2
    assert all(item.population == 12 for item in window.dashboard._history)

    window._navigation_buttons["Economy"].click()
    assert window.workspace_stack.currentWidget() is window.dashboard
    assert window.dashboard.overview_table.rowCount() > 0
    assert window.map_widget is not None

    window.reset_button.click()
    wait_until(lambda: window.simulation_status.text() == "Ready")
    assert window.progress.value() == 0
    assert not window.dashboard._history
    assert window.map_widget is not None


def _run_javascript(window, source: str, timeout_ms: int = 5000):
    """Run one small assertion query in WebEngine and wait for its callback."""
    page = window.map_widget.web_view.page()
    loop = QEventLoop()
    result = []
    page.runJavaScript(source, lambda value: (result.append(value), loop.quit()))
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return result[0] if result else None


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
    assert _run_javascript(window, "window.UrbanSimMap.metrics().backgroundColor") == "#080B14"
    assert _run_javascript(window, "document.getElementById('map-status').textContent").startswith("8 wards · 1,906 roads · offline")
    assert window.map_widget.request_interceptor.blocked_requests == []


def test_map_search_inspector_selection_and_layer_reset(window):
    if QApplication.platformName().lower() == "offscreen":
        pytest.skip("MapLibre WebGL rendering needs a native Qt graphical platform")
    _wait_for_map(window)
    page = window.map_widget.web_view.page()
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
    assert _run_javascript(window, "window.UrbanSimMap.metrics().selectedFeature.featureId") == "ward:1"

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
    QTest.qWait(550)
    assert float(_run_javascript(window, "window.UrbanSimMap.metrics().pitch")) < 1
    _run_javascript(window, "document.getElementById('hybrid-camera').click()")
    QTest.qWait(550)
    assert float(_run_javascript(window, "window.UrbanSimMap.metrics().pitch")) > 40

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
    assert window.map_widget.request_interceptor.blocked_requests == []
