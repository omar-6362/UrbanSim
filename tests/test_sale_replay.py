import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, replace

import pytest

from urbansim.economy import simulation
from urbansim.economy.market import SalePlan
from urbansim.economy.model import EconomyConfig
from urbansim.economy.sale_replay import SaleCapture, SaleReplay, capture_json, load_capture
from urbansim.finance.ledger import TransactionStatus
from urbansim.simulation.event_transaction import EconomicEventStatus


def small_run():
    return simulation.MinimalEconomySimulation(EconomyConfig(population=24, firm_count=4, months=1))


def invalid_sale():
    engine = small_run()
    state = engine.state
    person = next(iter(state.individuals))
    firm = next(iter(state.firms.values()))
    engine._settle_sale(SalePlan(person, firm.firm_id, firm.product_id, 1, 25_000))
    return engine.sale_failure_capture


def test_captured_inventory_failure_replays_in_an_independent_process(tmp_path):
    capture = invalid_sale()
    assert capture.context.inventory_units == 0
    assert capture.context.demand is None
    assert capture.context.household_ids
    assert capture.failure.exception_type == "ValueError"
    assert capture.failure.message == "sale quantity exceeds available inventory"
    assert "in apply_sale" in capture.failure.traceback
    assert capture.failure.phase == "preparation"
    assert capture.failure.journal_status_after is None and not capture.failure.state_committed
    path = tmp_path / "capture.json"
    path.write_text(capture_json(capture), encoding="utf-8")
    assert load_capture(path.read_text(encoding="utf-8")) == capture
    replay = SaleReplay(capture.context)
    before = tuple(replay.ledger.posted_transactions)
    with pytest.raises(ValueError, match="exceeds available inventory"):
        replay.execute()
    assert replay.state.value.inventory_units == {(capture.context.plan.firm_id, capture.context.plan.product_id): 0}
    assert not replay.state.value.events and not replay.state.value.demand
    assert replay.ledger.posted_transactions == before
    assert replay.ledger.get_transaction(capture.context.journal.transaction_id) is None
    replay.ledger.assert_invariants()
    cli = subprocess.run([sys.executable, "-m", "urbansim.economy.sale_replay", str(path)],
                         capture_output=True, text=True, timeout=15, check=True)
    assert json.loads(cli.stdout)["matched_recorded_failure"]


def test_empty_exception_capture_retains_preparation_inputs_and_replays_a_valid_sale(monkeypatch, tmp_path):
    engine = small_run()
    normal_sale = simulation.apply_sale

    def inject(state, plan, month, event_id, transaction_id):
        candidate = normal_sale(state, plan, month, event_id, transaction_id)
        assert candidate.inventory_units != state.inventory_units
        raise MemoryError

    with monkeypatch.context() as patch:
        patch.setattr(simulation, "apply_sale", inject)
        with pytest.raises(simulation.EconomyInvariantError, match="failed event"):
            engine.run_month()
    capture = engine.sale_failure_capture
    c = load_capture(capture_json(capture)).context
    assert capture.failure.exception_type == "MemoryError"
    assert capture.failure.message == "" and "in inject" in capture.failure.traceback
    assert capture.failure.phase == "preparation"
    assert c.inventory_units >= c.plan.quantity_units
    assert c.demand.fulfilled_units + c.plan.quantity_units <= c.demand.affordable_units
    assert c.plan.amount_paise == c.plan.quantity_units * c.price_paise
    assert len(c.accounts) == 4
    with pytest.raises(FrozenInstanceError):
        c.inventory_units = 0

    first = SaleReplay(c)
    second = SaleReplay(c)
    outcome = first.execute()
    assert outcome.status is EconomicEventStatus.COMMITTED
    assert first.execute() == outcome == second.execute()
    assert first.state.value == second.state.value
    assert first.ledger.balances_paise() == second.ledger.balances_paise()
    assert first.ledger.posted_transactions == second.ledger.posted_transactions
    assert first.state.value.inventory_units[(c.plan.firm_id, c.plan.product_id)] == c.inventory_units - c.plan.quantity_units
    assert first.state.value.demand[c.plan.individual_id].fulfilled_units == c.demand.fulfilled_units + c.plan.quantity_units
    assert [item.event_id for item in first.state.value.events] == [c.event_id]
    journal = first.ledger.get_transaction(c.journal.transaction_id)
    assert journal.status is TransactionStatus.POSTED
    assert journal.debits_paise == journal.credits_paise == c.plan.amount_paise * 2
    assert first.failure is None  # The isolated replay did not repeat the injected runtime fault.
    first.ledger.assert_invariants()

    assert engine.retry_failed_events()
    _, metrics = engine.run_month()
    assert metrics.ledger_reconciled and metrics.inventory_reconciled
    assert len([tx for tx in engine.ledger.posted_transactions if tx.transaction_id == c.journal.transaction_id]) == 1
    assert engine.sale_failure_capture == capture
    assert engine.ledger.get_transaction(c.journal.transaction_id) == journal
    success_path = tmp_path / "successful-sale.json"
    success_path.write_text(capture_json(SaleCapture(c, None)), encoding="utf-8")
    cli = subprocess.run([sys.executable, "-m", "urbansim.economy.sale_replay", str(success_path)],
                         capture_output=True, text=True, timeout=15, check=True)
    assert json.loads(cli.stdout)["outcome"] == "committed"

    successful = small_run()
    _, metrics = successful.run_month()
    assert successful.sale_failure_capture is None
    assert metrics.ledger_reconciled and metrics.inventory_reconciled


def test_missing_dependencies_are_reported():
    capture = invalid_sale()
    data = json.loads(capture_json(capture))
    del data["context"]["demand"]
    with pytest.raises(ValueError, match="Missing sale replay dependency: demand"):
        load_capture(json.dumps(data))
    with pytest.raises(ValueError, match="Missing sale replay account dependency"):
        SaleReplay(replace(capture.context, accounts=()))


def test_ledger_post_failure_capture_distinguishes_pending_from_posted(monkeypatch):
    engine = small_run()
    post = engine.ledger.post
    failed = []

    def fail_once(transaction_id):
        txn = engine.ledger.get_transaction(transaction_id)
        if txn.description == "Citywide goods purchase and sale" and not failed:
            failed.append(transaction_id)
            raise RuntimeError("injected post failure")
        return post(transaction_id)

    monkeypatch.setattr(engine.ledger, "post", fail_once)
    with pytest.raises(simulation.EconomyInvariantError, match="failed event"):
        engine.run_month()
    capture = engine.sale_failure_capture
    assert capture.failure.phase == "ledger_post"
    assert capture.failure.message == "injected post failure"
    assert capture.failure.journal_status_after == "pending"
    assert capture.failure.no_posted_sale and not capture.failure.state_committed
    assert capture.context.journal_before is None
    assert failed == [capture.context.journal.transaction_id]
    assert all(item.transaction_id != failed[0] for item in engine.ledger.posted_transactions)
    assert engine.retry_failed_events()[0].status is EconomicEventStatus.COMMITTED
    assert engine.ledger.get_transaction(failed[0]).status is TransactionStatus.POSTED


def test_successful_month_matches_execution_without_observer(monkeypatch):
    observed = small_run()
    control = small_run()
    execute = control.event_transactions.execute_event

    def without_observer(*args, **kwargs):
        kwargs.pop("_on_failure", None)
        return execute(*args, **kwargs)

    monkeypatch.setattr(control.event_transactions, "execute_event", without_observer)
    close, metrics = observed.run_month()
    control_close, control_metrics = control.run_month()
    assert metrics == control_metrics
    assert close.metadata == control_close.metadata
    assert close.snapshot.state == control_close.snapshot.state
    assert observed.state == control.state
    assert observed.ledger.posted_transactions == control.ledger.posted_transactions
    assert observed.sale_failure_capture is control.sale_failure_capture is None
