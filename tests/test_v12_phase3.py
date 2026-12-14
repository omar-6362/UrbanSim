"""Phase 3 integration contracts using compact synthetic runs."""

from dataclasses import asdict, replace
import json
from time import monotonic
from uuid import UUID

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from urbansim.economy.banking import BankingConfig
from urbansim.economy.experiments import run_adaptation_comparison, run_m6_experiments
from urbansim.economy.model import EconomyConfig, GovernmentConfig, ShockKind
from urbansim_app.dashboard_views import ConfigurationPanel, ExperimentDashboard
from urbansim_app.experiment_worker import ExperimentRequest, ExperimentWorker
from urbansim_app.exports import simulation_export
from urbansim_app.financial_inspection import FinanceCommand, finance_report
from urbansim_app.main_window import MainWindow
from urbansim_app import map_widget
from urbansim_app.module_settings import RunModules
from urbansim_app.simulation_worker import SimulationWorker


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def small(**kwargs):
    return replace(EconomyConfig(population=6, firm_count=1, positions_per_firm=1,
                                 household_size=3), **kwargs)


def bank_config():
    return BankingConfig(100000, 365, 2, 1, 365, 5000, 0, 1, False)


def test_scenario_configuration_reaches_worker_and_exports(app):
    panel = ConfigurationPanel()
    settings = panel.scenarios
    assert not settings.bank.isChecked() and not settings.adaptation.isChecked()
    settings.bank.setChecked(True)
    settings.trade.setChecked(True)
    settings.trade.controls["import_supply_units_per_month"][2].setText("2")
    settings.trade.controls["import_price_foreign_minor"][2].setText("100")
    settings.adaptation.setChecked(True)
    panel.population.setValue(6)
    panel.firm_count.setValue(1)
    panel.positions.setValue(1)
    panel.months.setValue(2)
    panel.advanced_inputs["production_capacity_per_firm"].setValue(0)
    panel.dynamic_pricing.setChecked(True)
    panel.price_ceiling.setValue(1000)
    panel.price_adjustment.setValue(1000)
    settings.shocks.setPlainText("financial, 2026-01, 1, 100")
    assert panel._validate_draft() is None
    settings.shocks.setPlainText("financial, 2026-01, 1, -5000")
    config, government, modules = panel._validate_draft()
    worker = SimulationWorker()
    worker.initialize(config, government, modules)
    simulation = worker._simulation
    assert simulation.banking_config == modules.banking
    assert simulation.external_trade_config == modules.trade
    assert simulation.shock_configs[0].kind is ShockKind.FINANCIAL
    assert simulation.config.adaptive_behavior_enabled
    history = []
    worker.month_completed.connect(lambda snapshot, *_: history.append(snapshot))
    worker.step()
    assert history[0].shock_applications[0].affected_entity_count == config.population
    assert history[0].external_trade.imports_quantity_units == 2
    assert history[0].external_trade.import_converted_value_paise == 16600
    worker.step()
    assert history[1].markets[0].nominal_price_paise != history[0].markets[0].nominal_price_paise
    assert all(event.transaction_id is None for event in simulation.state.events if event.event_type == "shock-application")
    payload = json.loads(simulation_export(tuple(history), config, government, modules=modules))
    assert payload["configuration"]["banking"]["maturity_months"] == 3
    assert payload["configuration"]["shocks"][0]["magnitude_basis_points"] == -5000
    assert payload["provenance"]["enabled_modules"]["configured_external_trade"]


def test_finance_commands_are_ordered_deduplicated_and_reconciled(app):
    worker = SimulationWorker()
    fiscal = GovernmentConfig(annual_budget_paise=20000, borrowing_limit_paise=60000,
                              monthly_principal_repayment_paise=5000)
    config = small(months=2)
    worker.initialize(config, fiscal, RunModules(banking=bank_config()))
    sim = worker._simulation
    firm = next(iter(sim.state.firms.values()))
    household = next(iter(sim.state.households.values()))
    output = []
    worker.command_finished.connect(lambda _, record: output.append(record))
    commands = (
        FinanceCommand(UUID(int=1), "loan", firm.firm_id, 20000, repayment_weights=(1, 1)),
        FinanceCommand(UUID(int=2), "debt", firm.firm_id, 30000),
        FinanceCommand(UUID(int=3), "procurement", firm.firm_id, 5000),
        FinanceCommand(UUID(int=4), "transfer", household.household_id, 4000),
    )
    for command in commands:
        worker.execute_finance(worker._run_id, command)
    assert [record.status for record in output] == ["committed"] * 4
    assert [record.sequence for record in output] == [1, 2, 3, 4]
    history = sim.ledger.posted_transactions
    worker.execute_finance(worker._run_id, commands[0])
    assert sim.ledger.posted_transactions == history
    assert output[-1] == output[0]
    deposit = next(value for value in sim.state.deposit_accounts.values() if value.depositor.party_id == firm.firm_id)
    assert sim.ledger.balance_paise(deposit.depositor_asset_account_id) == 20000
    assert sim.ledger.balance_paise(deposit.bank_liability_account_id) == 20000
    assert "Bank liability" in finance_report(sim, "Deposits", deposit.deposit_id, 0)
    assert "Owner reference: firm" in finance_report(sim, "Accounts", firm.cash_account_id, 0)
    journal = sim.ledger.get_transaction(output[0].journal_id)
    report = finance_report(sim, "Journals", journal.transaction_id, 0)
    assert f"debits {journal.debits_paise}, credits {journal.credits_paise}" in report
    assert "Accrued interest" in finance_report(sim, "Loans", None, 0)
    worker._status = "running"
    worker.execute_finance(worker._run_id, replace(commands[0], token=UUID(int=5)))
    assert output[-1].status == "rejected"
    worker._status = "ready"
    worker.step()
    assert sim.metrics[0].ledger_reconciled
    worker.execute_finance(worker._run_id, replace(commands[0], token=UUID(int=7)), 0)
    assert "boundary has expired" in output[-1].reason
    actual = sim.metrics[0].government_actual
    assert (actual.borrowing_paise, actual.purchases_paise, actual.transfers_paise) == (30000, 5000, 4000)
    assert actual.closing_debt_paise == 25000
    assert "Outstanding wage tax" in finance_report(sim, "Government", None, 0)
    worker.execute_finance(worker._run_id, replace(commands[1], token=UUID(int=6)))
    assert "before month one" in output[-1].reason
    sim.ledger.assert_invariants()


def test_recovery_is_allowed_only_after_a_completed_step(app):
    worker = SimulationWorker()
    worker.initialize(small(months=4), None, RunModules(banking=bank_config()))
    sim = worker._simulation
    target = next(iter(sim.state.firms))
    records = []
    worker.command_finished.connect(lambda _, record: records.append(record))
    worker.execute_finance(worker._run_id, FinanceCommand(UUID(int=1), "loan", target, 20000,
                                                         repayment_weights=(1, 1)))
    loan_id = next(iter(sim.state.loans))
    for _ in range(3):
        worker.step()
    loan = sim.state.loans[loan_id]
    assert loan.principal_arrears_paise == 10000
    assert loan.interest_arrears_paise > 0
    worker.execute_finance(worker._run_id, FinanceCommand(UUID(int=2), "recovery", loan_id, 9900,
                                                         interest_paise=loan.accrued_interest_paise))
    assert records[-1].status == "committed", records[-1].reason
    assert sim.state.loans[loan_id].principal_outstanding_paise == 100
    worker.step()
    assert sim.metrics[-1].ledger_reconciled
    assert any(event.event_type == "loan_recovery" and event.month == sim.metrics[-1].month for event in sim.state.events)


def run_job(request, cancel_on=None):
    received = []
    worker = ExperimentWorker(request)
    worker.result.connect(lambda *args: received.append(args))
    if cancel_on:
        # Cancel inside the actual progress boundary without relying on GUI timing.
        worker.progress.connect(lambda message: worker.cancel() if cancel_on(message) else None)
    worker.run()
    return received[0]


def test_m5_worker_matches_direct_result(app):
    config = small(population=8, firm_count=2, positions_per_firm=2, household_size=4, production_capacity_per_firm=2)
    report, files = run_job(ExperimentRequest("M5", config, (config.seed,)))
    direct = run_adaptation_comparison(config)
    assert files is None and report["status"] == "completed"
    assert report["initial_conditions_matched"]
    assert report["adaptation_triggered"] == direct.adaptation_triggered
    assert report["parameter_trajectory_differs"] == direct.parameter_trajectory_differs
    assert report["economic_trajectory_differs"] == direct.economic_trajectory_differs
    for row, expected in zip(report["months"], direct.months, strict=True):
        assert row["control"]["desired_units"] == expected.control_demand.desired_units
        assert row["adaptive"]["fulfilled_units"] == expected.adaptive_demand.fulfilled_units
        assert row["updates"] == [asdict(item) for item in expected.adaptive_updates]
    assert any(item["updates"] for item in report["months"])


def test_m6_worker_cancels_partial_pair_and_resumes_byte_identically(app, tmp_path):
    config = small()
    request = ExperimentRequest("M6", config, (2026, 2027), ("production_constraint",), tmp_path / "desktop")
    second_pair = False

    def cancel_on(message):
        nonlocal second_pair
        second_pair |= "seed=2027 started" in message
        return second_pair and "month=1/12 completed" in message

    report, files = run_job(request, cancel_on)
    assert files is None and report["status"] == "cancelled"
    assert report["completed_pairs"] == [("production_constraint", 2026)]
    assert report["incomplete_pairs"] == [("production_constraint", 2027)]
    assert not (request.directory / "m6_manifest.json").exists()
    assert not (request.directory / "checkpoints/production_constraint_2027.json").exists()
    report, files = run_job(replace(request, resume=True))
    assert report["status"] == "completed" and files is not None
    assert report["reused_pairs"] == [("production_constraint", 2026)]
    assert report["validation"]["ledger_reconciled"]
    direct = run_m6_experiments(seeds=request.seeds, output_directory=tmp_path / "direct",
                                config=config, experiment_ids=request.scenarios)
    for path in direct.output_files:
        assert path.read_bytes() == (request.directory / path.name).read_bytes()
    wrong, _ = run_job(replace(request, resume=True, config=replace(config, population=7)))
    assert wrong["status"] == "failed" and "different experiment" in wrong["reason"]


def test_native_experiment_source_keeps_archive_and_stops_worker(app, tmp_path):
    dashboard = ExperimentDashboard()
    assert dashboard.comparison is not None
    dashboard.source.setCurrentIndex(1)
    dashboard.controls.directory.setText(str(tmp_path / "gui"))
    dashboard.controls.start()
    assert dashboard.controls.worker is not None
    dashboard.controls.stop()
    deadline = monotonic() + 20
    while dashboard.controls.worker is not None and monotonic() < deadline:
        QTest.qWait(10)
    assert dashboard.controls.worker is None
    assert dashboard.comparison["experiment_provenance"]["status"] == "cancelled"
    dashboard.source.setCurrentIndex(0)
    assert dashboard.comparison["scenario"]


def test_background_m6_publishes_results_while_event_loop_ticks(app, tmp_path):
    dashboard = ExperimentDashboard()
    dashboard.show()
    dashboard.source.setCurrentIndex(1)
    controls = dashboard.controls
    controls.individuals.setValue(6)
    controls.firms.setValue(1)
    controls.positions.setValue(1)
    controls.scenario.setCurrentIndex(controls.scenario.findText("production_constraint"))
    controls.directory.setText(str(tmp_path / "gui-completed"))
    ticks = []
    timer = QTimer(interval=20)
    timer.timeout.connect(lambda: ticks.append(monotonic()))
    started = monotonic()
    timer.start()
    controls.start()
    deadline = started + 30
    while controls.worker is not None and monotonic() < deadline:
        QTest.qWait(10)
    timer.stop()
    if controls.worker is not None:
        controls.stop()
        assert controls.worker.wait(30000)
        pytest.fail("Background experiment did not publish within the test deadline")
    assert len(ticks) >= 2
    report = dashboard.comparison["experiment_provenance"]
    assert report["status"] == "completed" and report["initial_conditions_matched"]
    assert report["completed_pairs"] == [("production_constraint", 2026)]
    assert dashboard.month_table.rowCount() == 12
    peak_gap = max(b - a for a, b in zip(ticks, ticks[1:]))
    print(f"Compact M6 GUI: {monotonic() - started:.3f}s, {len(ticks)} heartbeats, max gap {peak_gap:.3f}s")
    dashboard.close()


def test_window_close_cancels_experiment_and_waits_for_worker(app, tmp_path, monkeypatch):
    monkeypatch.setattr(map_widget, "QWebEngineView", None)
    window = MainWindow()
    window.show()
    panel = window.experiment_dashboard
    panel.source.setCurrentIndex(1)
    panel.controls.directory.setText(str(tmp_path / "shutdown"))
    panel.controls.start()
    assert panel.controls.is_running()
    window.close()
    deadline = monotonic() + 30
    while (window.isVisible() or window._workers_running()) and monotonic() < deadline:
        QTest.qWait(10)
    assert not window._workers_running()
    assert not window.isVisible()
    assert panel.comparison["experiment_provenance"]["status"] == "cancelled"
