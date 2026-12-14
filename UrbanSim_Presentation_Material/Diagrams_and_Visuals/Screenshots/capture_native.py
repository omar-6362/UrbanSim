"""Capture actual UrbanSim widgets from the project Windows environment."""

from pathlib import Path

from PySide6.QtCore import QEventLoop, QPoint, QTimer
from PySide6.QtWidgets import QApplication, QScrollArea

from urbansim_app.main_window import MainWindow
from urbansim_app.theme import apply_theme


HERE = Path(__file__).resolve().parent


def wait_for(predicate, label, limit_ms=20000):
    loop = QEventLoop()
    timer = QTimer(interval=25)
    timer.timeout.connect(lambda: loop.quit() if predicate() else None)
    timer.start()
    if not predicate():
        QTimer.singleShot(limit_ms, loop.quit)
        loop.exec()
    timer.stop()
    if not predicate():
        raise RuntimeError(f"Timed out waiting for {label}")


def main():
    app = QApplication([])
    if app.platformName() != "windows":
        raise RuntimeError("Use native Windows Qt for the presentation captures.")
    app.setApplicationName("UrbanSim")
    app.setStyle("Fusion")
    apply_theme(app, "dark")
    window = MainWindow()
    window.resize(1440, 900)
    window.show()

    def save(name):
        loop = QEventLoop()
        QTimer.singleShot(120, loop.quit)
        loop.exec()
        target = HERE / name
        if not window.grab().save(str(target)):
            raise OSError(f"Could not write {target}")
        print(f"Captured {name}: {window.width()} × {window.height()}", flush=True)

    try:
        workspace = window.map_widget
        wait_for(lambda: workspace.page_status in {"Passed", "Failed", "Unavailable"}, "map", 90000)
        if workspace.page_status != "Passed":
            raise RuntimeError(workspace.map_error)
        rendered = []
        poll = QTimer(interval=200)
        poll.timeout.connect(lambda: workspace.web_view.page().runJavaScript(
            """(() => {
                const map = window.UrbanSimMap?.metrics();
                if (!map?.initialRenderMs || !map.bridgeReady) return false;
                const buildings = document.getElementById('buildings-toggle');
                const landuse = document.getElementById('landuse-toggle');
                if (!buildings.checked) buildings.click();
                if (!landuse.checked) landuse.click();
                const search = document.getElementById('geo-search');
                if (!search.value) {
                    search.value = 'ward 1';
                    search.dispatchEvent(new Event('input'));
                }
                if (!map.selectedFeature) document.querySelector('#search-results button')?.click();
                return Boolean(map.buildingRenderMs && Object.values(map.visibleLayers).every(Boolean)
                    && map.selectedFeature?.featureId === 'ward:1');
            })()""",
            rendered.append,
        ))
        poll.start()
        wait_for(lambda: any(rendered), "rendered MapLibre layers and Ward 1", 60000)
        poll.stop()
        save("offline_map_dark.png")

        panel = window.configuration_panel
        for control, value in ((panel.population, 24), (panel.firm_count, 4), (panel.positions, 3), (panel.months, 3)):
            control.setValue(value)
        panel.government_enabled.setChecked(True)
        panel.tax_rate.setValue(5)
        panel.scenarios.bank.setChecked(True)
        panel.initialize_button.click()
        wait_for(window.play_button.isEnabled, "initialization")
        window.play_button.click()
        wait_for(lambda: window._simulation_status == "completed", "three published closes")
        assert all(item.ledger_reconciled and item.inventory_reconciled for item in window._simulation_history)
        window._navigation_buttons["Economy"].click()
        window.previous_month_button.click()
        assert len(window.dashboard.chart.series[0][1]) == 2
        save("historical_month_dark.png")

        window.set_theme("light")
        window.dashboard.tabs.setCurrentIndex(4)
        finance = window.dashboard.finance_panel
        finance.inspect_button.click()
        wait_for(lambda: "Published month close" in finance.result.toPlainText(), "historical banking")
        scroll = window.dashboard.findChild(QScrollArea, "PanelScroll")
        app.processEvents()
        report_y = finance.result.mapTo(scroll.widget(), QPoint()).y()
        scroll.verticalScrollBar().setValue(report_y - 220)
        save("historical_bank_light.png")
    finally:
        window.close()
        wait_for(lambda: not window.isVisible(), "safe application shutdown")


if __name__ == "__main__":
    main()
