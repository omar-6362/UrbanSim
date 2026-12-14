"""Published navigation shares one selection and leaves the live economy intact."""

from dataclasses import replace
from datetime import UTC, datetime
import json
from uuid import UUID, uuid4

from PySide6.QtCore import QEventLoop, QSize, QTimer
from PySide6.QtWidgets import QApplication, QScrollArea

from urbansim.economy.banking import BankingConfig
from urbansim.economy.model import DynamicPriceConfig, EconomyConfig, ExternalTradeConfig, GovernmentConfig
from urbansim.economy.simulation import MinimalEconomySimulation
from urbansim_app import map_widget
from urbansim_app.exports import simulation_export
from urbansim_app.financial_inspection import FinanceCommand, FinanceLookup
from urbansim_app.inspection import DetailRequest
from urbansim_app.main_window import MainWindow
from urbansim_app.module_settings import RunModules
from urbansim_app.simulation_worker import SimulationWorker


def wait_until(predicate):
    loop = QEventLoop()
    timer = QTimer(interval=20)
    timer.timeout.connect(lambda: loop.quit() if predicate() else None)
    timer.start()
    if not predicate():
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
    timer.stop()
    assert predicate()


def test_timeline_selection_preserves_older_month_while_running_forward(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(map_widget, "QWebEngineView", None)
    window = MainWindow()
    window.show()
    try:
        panel = window.configuration_panel
        for control, value in ((panel.population, 12), (panel.firm_count, 2), (panel.positions, 2), (panel.months, 4)):
            control.setValue(value)
        panel.initialize_button.click()
        wait_until(window.step_button.isEnabled)
        for count in (1, 2):
            window.step_button.click()
            wait_until(lambda: window.progress.value() == count and window.step_button.isEnabled())
        sample = window._simulation_history[0]
        window.previous_month_button.click()
        assert window.dashboard.month_selector.currentIndex() == 0
        assert len(window.dashboard.chart.series[0][1]) == 1
        assert "Historical month 1" in window.history_label.text() and "Latest close 2" in window.history_label.text()
        assert window.dashboard.finance_panel.historical_selection
        assert not window.dashboard.finance_panel.command_button.isEnabled()
        window.step_button.click()
        wait_until(lambda: window.progress.value() == 3 and window.step_button.isEnabled())
        assert window.dashboard.month_selector.currentIndex() == 0
        assert "Latest close 3" in window.history_label.text()
        window.next_month_button.click()
        assert window.history_slider.value() == 1
        window.latest_month_button.click()
        assert window.dashboard.month_selector.currentIndex() == window.history_slider.value() == 2
        assert len(window.dashboard.chart.series[0][1]) == 3
        window.history_slider.setValue(0)
        assert window.dashboard.finance_panel.historical_selection
        payload = json.loads(simulation_export(
            tuple(window._simulation_history), window._simulation_config, None,
            selected_index=window.dashboard.month_selector.currentIndex(),
        ))
        assert payload["months"][0]["month"] == window._simulation_history[0].month.isoformat()
        assert payload["run_id"] == window._simulation_history[0].run_id
        window.reset_button.click()
        wait_until(lambda: window._simulation_status == "cancelled")
        assert len(window._simulation_history) == 3 and window.history_slider.isEnabled()
        window.reset_button.click()
        wait_until(lambda: window._simulation_status == "ready")
        assert not window.history_slider.isEnabled() and not window._simulation_history

        for theme in ("dark", "light"):
            window.set_theme(theme)
            for size in (window.minimumSize(), QSize(1280, 800)):
                window.resize(size)
                for name in ("Configuration", "Agents and households", "Businesses and institutions",
                             "Economy", "Infrastructure", "Experiments", "Overview"):
                    window._navigation_buttons[name].click()
                    app.processEvents()
                    assert window.history_slider.isVisible()
                    page = window.workspace_stack.currentWidget()
                    scroll = page.findChild(QScrollArea, "PanelScroll")
                    if scroll is not None:
                        assert scroll.horizontalScrollBar().maximum() == 0, (theme, size, name)

        # Exercise the supported selector length without treating mock closes as an engine run.
        window._simulation_history[:] = [
            replace(sample, month=datetime(2026 + index // 12, index % 12 + 1, 1, tzinfo=UTC))
            for index in range(120)
        ]
        window.dashboard.set_history(window._simulation_history)
        window._sync_history_timeline()
        assert window.history_slider.maximum() == 119
        window.history_slider.setValue(59)
        assert "Historical month 60" in window.history_label.text()
        assert len(window.dashboard.chart.x_labels) == 60
    finally:
        window.close()
        wait_until(lambda: not window.isVisible())


def test_published_queries_match_original_close_and_survive_cancellation():
    app = QApplication.instance() or QApplication([])
    start = datetime(2026, 1, 1, tzinfo=UTC)
    config = EconomyConfig(population=12, firm_count=3, positions_per_firm=2, months=4,
                           wage_offer_paise=250_000,
                           dynamic_price_config=DynamicPriceConfig(1000, 1, 5000, 50000, start))
    banking = BankingConfig(100_000, 365, 2, 1, 365, 5000, 0, 1, False)
    government = GovernmentConfig(wage_tax_rate_basis_points=500)
    trade = ExternalTradeConfig("USD", 100, 8001, 3, "Temporal test", start, 101, 99, 5, 2)
    modules = RunModules(banking=banking, trade=trade)
    worker = SimulationWorker()
    worker.initialize(config, government, modules)
    live = worker._simulation
    firm = next(iter(live.state.firms))
    worker.execute_finance(worker._run_id, FinanceCommand(UUID(int=5), "loan", firm, 20_000, repayment_weights=(1, 1)))
    worker.step()
    first_position = live.bank_position
    worker.step()
    original = live.closed_month(start)
    balances = live.ledger.balances_paise()
    metrics = live.metrics
    replay = MinimalEconomySimulation(config, government_config=government, **modules.engine_arguments())
    loan = next(iter(live.state.loans.values()))
    replay.originate_firm_loan(loan.loan_id, firm, 20_000, (1, 1))
    replay_close, replay_metrics = replay.run_month()
    assert replay_close.snapshot.state == original.snapshot.state
    assert (replay_close.month, replay_close.events_processed, replay_close.metadata) == (
        original.month, original.events_processed, original.metadata
    )
    assert replay_metrics == metrics[0]
    assert live.bank_position.loan_assets_paise != first_position.loan_assets_paise

    entity = []
    finance = []
    worker.detail_ready.connect(lambda _, data: entity.append(data))
    worker.finance_ready.connect(lambda _, data: finance.append(data))
    person = next(iter(live.state.individuals))
    request = DetailRequest(worker._run_id, start, "individual", person, 1)
    worker.inspect_entity(request)
    assert "Historical month close: 2026-01" in entity[-1]
    for section, expected in (("Bank", f"loan assets paise: {first_position.loan_assets_paise}"),
                              ("Loans", "outstanding 20000"), ("Wage tax", "cumulative assessed"),
                              ("Government", "Tax collected"), ("External trade", "FX 8001/3 paise per USD"),
                              ("Journals", "only at the current worker boundary")):
        worker.inspect_finance(FinanceLookup(worker._run_id, uuid4(), section, None, 0, start))
        assert expected in finance[-1]
    assert balances == live.ledger.balances_paise() and metrics == live.metrics
    worker.request_run_cancel()
    worker.cancel()
    worker.inspect_entity(request)
    assert entity[-1] == entity[0]
    worker.inspect_finance(FinanceLookup(worker._run_id, uuid4(), "Bank", None, 0, start))
    assert "loan assets paise: 20000" in finance[-1]
    assert worker._simulation is None
