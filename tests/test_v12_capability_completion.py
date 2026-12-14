"""Verify supplementary paths from engine records through native desktop controls."""

from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from urbansim.economy.banking import BankingConfig
from urbansim.economy.experiments import M6_EXPERIMENT_IDS
from urbansim.economy.model import DynamicPriceConfig, EconomyConfig, ExternalTradeConfig, GovernmentConfig, ShockConfig, ShockKind
from urbansim_app.dashboard_views import ConfigurationPanel, EconomicDashboard, ExperimentDashboard
from urbansim_app.financial_inspection import FinanceCommand
from urbansim_app.module_settings import RunModules
from urbansim_app.simulation_worker import SimulationWorker


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_configured_synthetic_attributes_reach_engine(app):
    panel = ConfigurationPanel()
    panel.population.setValue(6)
    worker = SimulationWorker()
    panel.run_requested.connect(worker.initialize)
    panel.skill_categories.setText("engineering, engineering")
    panel.initialize_button.click()
    assert "unique" in panel.configuration_summary.text() and worker._simulation is None
    panel.skill_categories.setText("engineering")
    panel.productivity_levels.setText("invalid")
    panel.initialize_button.click()
    assert "positive integer" in panel.configuration_summary.text() and worker._simulation is None
    panel.productivity_levels.setText("1050")
    panel.advanced_inputs["skill_preference_weight"].setValue(175)
    panel.advanced_inputs["productivity_score_weight"].setValue(2)
    panel.advanced_inputs["preference_units_min"].setValue(4)
    panel.advanced_inputs["preference_units_max"].setValue(4)
    panel.initialize_button.click()
    simulation = worker._simulation
    assert simulation.config.skill_preference_weight == 175
    assert simulation.config.productivity_score_weight == 2
    assert {(p.skill_category, p.productivity_permille) for p in simulation.state.individuals.values()} == {("engineering", 1050)}
    assert not simulation.config.adaptive_behavior_enabled
    assert {p.preferred_units_per_month for p in simulation.state.individuals.values()} == {4}
    assert '"engineering"' in panel._effective_text(simulation.config, None, RunModules())


def test_market_shock_and_historical_detail_are_selected_month_records(app):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    config = EconomyConfig(population=14, firm_count=2, positions_per_firm=4, months=2,
                           monthly_household_contribution_paise=37,
                           dynamic_price_config=DynamicPriceConfig(1000, 1, 5000, 50000, start))
    shock = ShockConfig(UUID(int=5), ShockKind.DEMAND, 3500, start, 1)
    worker = SimulationWorker()
    dashboard = EconomicDashboard()
    dashboard.detail_requested.connect(worker.inspect_entity)
    worker.detail_ready.connect(dashboard.show_entity_detail)
    history = []
    worker.month_completed.connect(lambda snapshot, *_: history.append(snapshot))
    worker.initialize(config, None, RunModules(shocks=(shock,)))
    worker.step()
    worker.step()
    dashboard.set_history(history)
    dashboard.month_selector.setCurrentIndex(0)
    sim = worker._simulation
    close = sim.closed_month(start).snapshot.state
    assert dashboard.market_table.item(0, 6).text() == str(sum(row[3] for row in close["demand"]))
    assert dashboard.market_table.item(0, 7).text() == str(close["price_history"][0][4])
    assert dashboard.market_table.item(0, 0).toolTip() == close["price_history"][0][1]
    targets = history[0].shock_applications[0].target_ids
    assert len(targets) == 14
    assert str(targets[0]) in dashboard.shock_targets.toPlainText()
    dashboard.shock_offset.setValue(10)
    assert str(targets[10]) in dashboard.shock_targets.toPlainText()
    assert str(targets[0]) not in dashboard.shock_targets.toPlainText()

    dashboard.tabs.setCurrentIndex(1)
    dashboard.people_table.selectRow(0)
    uid = str(history[0].individuals[0].individual_id)
    row = next(item for item in close["demand"] if item[0] == uid)
    assert f"{row[3]} / {row[4]} / {row[5]}" in dashboard.person_detail.text()
    assert "Membership" in dashboard.person_detail.text()
    assert dashboard.inspection_report()["month"] == start
    prior = dashboard._detail_request
    dashboard.household_table.selectRow(0)
    assert "Membership" in dashboard.household_detail.text()
    dashboard.tabs.setCurrentIndex(2)
    dashboard.firm_table.selectRow(0)
    assert "Closing stock" in dashboard.firm_detail.text()
    dashboard.month_selector.setCurrentIndex(1)
    dashboard.show_entity_detail(prior, "STALE")
    assert "STALE" not in dashboard.person_detail.text()
    assert dashboard.shock_detail.isHidden()


def test_finance_worker_pages_report_ground_truth_and_clear_stale_results(app):
    config = EconomyConfig(population=8, firm_count=2, positions_per_firm=4, months=2, wage_offer_paise=250_000)
    banking = BankingConfig(100000, 365, 2, 1, 365, 5000, 0, 1, False,
                            initial_reserves_paise=100_000, reserve_opening_source="bank_equity")
    government = GovernmentConfig(wage_tax_rate_basis_points=500, annual_budget_paise=20000, borrowing_limit_paise=60000)
    trade = ExternalTradeConfig("USD", 100, 8001, 3, "Synthetic quoted rate", config.start_month, 101, 99, 5, 2)
    worker = SimulationWorker()
    worker.initialize(config, government, RunModules(banking=banking, trade=trade))
    history = []
    worker.month_completed.connect(lambda snapshot, *_: history.append(snapshot))
    sim = worker._simulation
    firm = next(iter(sim.state.firms))
    worker.execute_finance(worker._run_id, FinanceCommand(UUID(int=1), "loan", firm, 20000, repayment_weights=(1, 1)))
    worker.execute_finance(worker._run_id, FinanceCommand(UUID(int=2), "debt", firm, 30000))
    worker.step()
    worker.step()
    dashboard = EconomicDashboard()
    dashboard.set_history(history)
    panel = dashboard.finance_panel
    panel.set_run(worker._run_id)
    panel.set_status("completed")
    panel.lookup.connect(worker.inspect_finance)
    worker.finance_ready.connect(panel.show_report)

    def read(section, identifier, offset=0):
        panel.section.setCurrentText(section)
        panel.lookup_id.setText(str(identifier) if identifier is not None else "")
        panel.offset.setValue(offset)
        panel.inspect_button.click()
        result = panel.inspection_report()
        assert result["record_id"] == identifier and result["offset"] == offset
        return result["report"]

    loan = next(iter(sim.state.loans.values()))
    schedule = read("Loan schedules", loan.loan_id, 1)
    assert f"2. {loan.installments[1].due_at.isoformat()}" in schedule
    assert f"1. {loan.installments[0].due_at.isoformat()}" not in schedule
    rounding = sim.state.interest_rounding_records[-1]
    assert f"{rounding.unrounded_numerator}/{rounding.unrounded_denominator} paise" in read("Loan accruals", loan.loan_id)
    event = next(item for item in sim.state.events if item.event_type == "loan_origination")
    assert str(event.transaction_id) in read("Loan events", loan.loan_id)
    account = sim.state.firms[firm].cash_account_id
    expected = next(tx for tx in reversed(sim.ledger.posted_transactions) if any(entry.account_id == account for entry in tx.entries))
    assert str(expected.transaction_id) in read("Account journals", account)
    deposit = next(d for d in sim.state.deposit_accounts.values() if d.depositor.party_id == firm)
    assert str(deposit.bank_liability_account_id) in read("Deposits", firm)
    tax = next(iter(sim.state.government_tax_liabilities.values()))
    assert f"outstanding {tax.outstanding_paise} paise" in read("Wage tax", tax.individual_id)
    assert "wage-tax-assessment" in read("Fiscal events", tax.individual_id)
    original = sim.state.opening_balances[0]
    assert str(original.transaction_id) in read("Opening balances", original.account_id)
    trade_record = sim.state.external_trade_records[0]
    trade_report = read("External trade", trade_record.event_id)
    assert f"Converted {trade_record.converted_value_paise} paise" in trade_report
    assert "8001/3 paise per USD" in trade_report
    counterparty, units = trade_record.firm_quantities[0]
    assert f"{counterparty} · {units} units" in read("Trade allocations", trade_record.event_id)
    dashboard.month_selector.setCurrentIndex(0)
    panel.section.setCurrentText("Loans")
    panel.use_published_month.setChecked(True)
    historical = sim.closed_month(config.start_month).snapshot.state["m3_financial_records"]
    assert f"outstanding {historical['loans'][0][3]}" in read("Loans", loan.loan_id)
    assert panel.inspection_report()["inspection_scope"] == "published_finance_month"
    assert panel.inspection_report()["month"] == config.start_month
    assert f"Closing debt: {sim.metrics[0].government_actual.closing_debt_paise} paise" in read("Government", None)
    tax_at_close = next(item for item in historical["government_tax_liabilities"] if item[0] == str(tax.individual_id))
    assert f"outstanding {tax_at_close[1] - tax_at_close[2]} paise" in read("Wage tax", tax.individual_id)
    request = panel.request
    dashboard.month_selector.setCurrentIndex(1)
    panel.show_report(request, "OLD MONTH")
    assert panel.inspection_report() is None and "OLD MONTH" not in panel.result.toPlainText()
    panel.set_status("running")
    panel.show_report(request, "STALE")
    assert panel.inspection_report() is None and "STALE" not in panel.result.toPlainText()
    assert all(item.ledger_reconciled and item.inventory_reconciled for item in sim.metrics)


def test_m6_subset_runs_through_desktop_controls(app, tmp_path):
    dashboard = ExperimentDashboard()
    dashboard.show()
    dashboard.source.setCurrentIndex(1)
    controls = dashboard.controls
    controls.directory.setText(str(tmp_path / "subset"))
    controls.individuals.setValue(6)
    controls.firms.setValue(1)
    controls.positions.setValue(1)
    controls.scenario.setCurrentText("Choose a subset")
    controls.buttons[0].click()
    assert controls.worker is None
    assert "Select at least one" in controls.message.text()
    scenarios = M6_EXPERIMENT_IDS[:2]
    for scenario in scenarios:
        controls.scenario_choices[scenario].setChecked(True)
    loop = QEventLoop()
    timer = QTimer(interval=20)
    ticks = []
    timer.timeout.connect(lambda: ticks.append(monotonic()))
    controls.buttons[0].click()
    assert controls.worker.request.scenarios == scenarios
    controls.worker.finished.connect(loop.quit)
    timer.start()
    QTimer.singleShot(30000, loop.quit)
    loop.exec()
    timer.stop()
    if controls.worker is not None:
        controls.stop()
        assert controls.worker.wait(30_000)
        pytest.fail("The M6 subset did not finish within the native test deadline")
    result = dashboard.comparison["experiment_provenance"]
    assert result["status"] == "completed"
    assert result["completed_pairs"] == sorted((scenario, 2026) for scenario in scenarios)
    assert result["validation"]["ledger_reconciled"] and result["validation"]["inventory_reconciled"]
    assert len(ticks) >= 2
    dashboard.close()
