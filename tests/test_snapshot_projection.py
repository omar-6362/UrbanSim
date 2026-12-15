from dataclasses import replace
from datetime import datetime, timedelta, timezone, tzinfo
from uuid import UUID

import pytest

from urbansim.economy import EconomyConfig, MinimalEconomySimulation, simulation
from urbansim.economy.model import DomainEventRecord
from urbansim.simulation.scheduler import DEFAULT_FREEZE_REGISTRY, _freeze


def test_event_rows_reuse_immutable_records_and_follow_replacement_and_removal():
    rows = simulation._EventSnapshotRows()
    event = DomainEventRecord(UUID(int=1), "production", datetime(2026, 1, 1, tzinfo=timezone.utc),
                              (UUID(int=2),), quantity_units=3)
    first = _freeze(rows([event]))
    assert _freeze(rows([event]))[0] is first[0]

    replacement = replace(event, quantity_units=4)
    updated = _freeze(rows([replacement, event, replacement]))
    assert [row[4] for row in updated] == [3, 4, 4]
    assert updated[0] is first[0]
    assert _freeze(rows([replacement])) == (updated[1],)
    assert first[0][4] == 3


def test_event_rows_reproject_timestamps_with_dynamic_offsets():
    class ChangingZone(tzinfo):
        offset = timedelta(0)

        def utcoffset(self, timestamp):
            return self.offset

    zone = ChangingZone()
    event = DomainEventRecord(UUID(int=1), "production", datetime(2026, 1, 1, tzinfo=zone), ())
    rows = simulation._EventSnapshotRows()
    before = rows([event])
    zone.offset = timedelta(hours=1)
    assert before[0][2].endswith("+00:00")
    assert rows([event])[0][2].endswith("+01:00")


@pytest.mark.parametrize("seed", [2026, 2027])
def test_cached_projection_matches_full_history_through_sale_retry(seed, monkeypatch):
    config = EconomyConfig(population=24, firm_count=4, positions_per_firm=3, months=3, seed=seed)
    cached = MinimalEconomySimulation(config)
    monkeypatch.setattr(simulation, "_snapshot_registry", lambda: DEFAULT_FREEZE_REGISTRY.with_adapter(
        simulation.EconomyState, simulation._snapshot_projection))
    control = MinimalEconomySimulation(config)

    def evidence(engine):
        return (engine.state, engine.metrics, engine.ledger.posted_transactions,
                engine.ledger.pending_transactions, dict(engine.ledger.balances_paise()),
                engine.event_transactions.outcomes, engine.event_failures, engine.scheduler.rngs.getstate(),
                tuple((snap.timestamp, snap.stage, snap.state) for snap in engine.scheduler.snapshots))

    for engine in (cached, control):
        engine.run_month()
        historical = [(snap, snap.state["economic_events"]) for snap in engine.scheduler.snapshots]
        original_post = engine.ledger.post
        failed = []

        def fail_once(transaction_id):
            if not failed and engine.ledger.get_transaction(transaction_id).description == (
                    "Citywide goods purchase and sale"):
                failed.append(transaction_id)
                raise RuntimeError("injected sale-post failure")
            return original_post(transaction_id)

        monkeypatch.setattr(engine.ledger, "post", fail_once)
        with pytest.raises(simulation.EconomyInvariantError, match="failed event"):
            engine.run_month()
        assert len(engine.metrics) == 1
        if engine is cached:
            failed_evidence = evidence(engine)
        else:
            assert evidence(engine) == failed_evidence
        assert engine.retry_failed_events()
        for _ in range(2):
            _, metrics = engine.run_month()
            assert metrics.ledger_reconciled and metrics.inventory_reconciled
        assert sum(item.transaction_id == failed[0] for item in engine.ledger.posted_transactions) == 1
        for snap, event_rows in historical:
            assert snap.state["economic_events"] == event_rows
            with pytest.raises(TypeError):
                snap.state["economic_events"] = ()
    assert evidence(cached) == evidence(control)
    published = [snap.state["economic_events"] for snap in cached.scheduler.snapshots
                 if snap.state["economic_events"]]
    first_event_id = published[0][0][0]
    last_row = next(row for row in published[-1] if row[0] == first_event_id)
    assert type(last_row) is tuple
    assert published[0][0] is last_row
