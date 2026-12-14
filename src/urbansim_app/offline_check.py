"""Verify the portable demo against the native window, map, and saved data."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from urbansim_app.data_paths import DATA_ROOT
from urbansim_app.exports import json_text, write_new_export
from urbansim_app.map_data import EXPECTED_FEATURES, MAP_DATA_DIR


def disable_browser_host_resolution() -> None:
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f'{flags} --host-resolver-rules="MAP * ~NOTFOUND"'.strip()


def verify_offline(window, report_path: Path) -> int:
    """Drive the existing demo controls and record observed results and failures."""
    workspace = window.map_widget
    results = {"data_root": str(DATA_ROOT), "qt_platform": QApplication.platformName()}
    loop = QEventLoop()
    timer = QTimer()
    waiting = False
    started = False

    def poll() -> None:
        nonlocal waiting, started
        if window._simulation_status == "failed" or workspace._loading_label.objectName() == "MapError":
            loop.quit()
            return
        # Poll the status already applied to the window on the GUI thread.
        if window._simulation_status == "ready" and not started:
            started = True
            window._start_or_resume_simulation()
        if workspace.web_view is None or waiting:
            return
        page = workspace.web_view.page()
        if page.url().scheme() != "urbansim":
            return
        waiting = True
        page.runJavaScript("""
            (() => {
              const map = window.UrbanSimMap?.metrics();
              if (!map?.initialRenderMs || !map.bridgeReady) return '';
              const buildings = document.getElementById('buildings-toggle');
              if (!buildings.checked) buildings.click();
              const landuse = document.getElementById('landuse-toggle');
              if (!landuse.checked) landuse.click();
              if (!document.getElementById('geo-search').value) {
                const search = document.getElementById('geo-search');
                search.value = 'ward 1';
                search.dispatchEvent(new Event('input'));
              }
              const hit = document.querySelector('#search-results button');
              if (hit && !map.selectedFeature) hit.click();
              return JSON.stringify(map);
            })()
        """, observed)

    def observed(value: str) -> None:
        nonlocal waiting
        waiting = False
        if not value:
            return
        metrics = json.loads(value)
        results["map"] = metrics
        feature = window._selected_feature or {}
        if (window._simulation_status == "completed" and metrics["loaded"] and metrics["buildingRenderMs"] is not None
                and all(metrics["visibleLayers"].values()) and feature.get("feature_id") == "ward:1"):
            loop.quit()

    panel = window.configuration_panel
    panel.population.setValue(12)
    panel.firm_count.setValue(3)
    panel.positions.setValue(2)
    panel.months.setValue(2)
    panel.initialize_button.click()
    timer.timeout.connect(poll)
    timer.start(200)
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    timeout.start(90_000)
    loop.exec()
    timer.stop()
    timeout.stop()

    results["map_status"] = workspace.web_view.page().title() if workspace.web_view else workspace._loading_label.text()
    if workspace._loading_label.objectName() == "MapError":
        results["map_error"] = workspace._loading_label.text()
    results["selected_feature"] = (window._selected_feature or {}).get("feature_id")
    interceptor = workspace.request_interceptor
    results["blocked_requests"] = interceptor.blocked_requests if interceptor else None
    try:
        manifest = json.loads((MAP_DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
        results["feature_counts"] = manifest.get("feature_counts")
    except (OSError, ValueError):
        results["feature_counts"] = None
    history = window._simulation_history
    results["simulation_status"] = window._simulation_status
    results["simulation_months"] = len(history)
    results["simulation_integrity"] = len(history) == 2 and all(
        month.ledger_reconciled and month.inventory_reconciled and not (month.failed_events or month.rejected_events)
        for month in history
    )
    results["saved_scenarios"] = window.experiment_dashboard.experiment_selector.count()
    results["m6_integrity"] = window.experiment_dashboard.integrity_label.text()
    metrics = results.get("map", {})
    results["passed"] = (
        results["feature_counts"] == EXPECTED_FEATURES and results["blocked_requests"] == []
        and metrics.get("buildingRenderMs") is not None and metrics.get("bridgeReady") is True
        and metrics.get("loaded") is True and metrics.get("sourceCount") == 4
        and len(metrics.get("visibleLayers", {})) == 4 and all(metrics["visibleLayers"].values())
        and results["selected_feature"] == "ward:1" and results["simulation_status"] == "completed"
        and results["simulation_integrity"] and results["saved_scenarios"] == 4
        and "20/20 pairs reconcile" in results["m6_integrity"]
        and "20/20 have zero failed/rejected events" in results["m6_integrity"]
    )
    write_new_export(report_path, json_text(results))
    return 0 if results["passed"] else 1
