from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from types import MappingProxyType
from uuid import UUID

import pytest

from urbansim.simulation.scheduler import _ValidatedSnapshotTuple

from urbansim.simulation import (
    EventQueue,
    EventStatus,
    FreezeAdapterRegistry,
    DEFAULT_FREEZE_REGISTRY,
    MonthlyClock,
    Scheduler,
    SchedulerError,
    SnapshotFreezeError,
    SimulationEvent,
    SimulationStage,
    SubsystemRngs,
    register_freeze_adapter,
    transition_event,
)


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def event(identifier: int, day: int, priority: int = 0, *, month: int = 1):
    return SimulationEvent(
        UUID(int=identifier),
        datetime(2026, month, day, tzinfo=timezone.utc),
        priority,
        "increment",
        "test",
        {"amount": identifier},
    )


def test_monthly_clock_advances_year_and_rejects_non_month_start() -> None:
    assert MonthlyClock(datetime(2026, 12, 1, tzinfo=timezone.utc)).advance().current_month == datetime(
        2027, 1, 1, tzinfo=timezone.utc
    )
    with pytest.raises(ValueError, match="start of a month"):
        MonthlyClock(datetime(2026, 1, 2, tzinfo=timezone.utc))


def test_event_queue_orders_same_timestamp_by_priority_then_uuid() -> None:
    queue = EventQueue()
    for item in (event(5, 2), event(3, 1, 5), event(2, 1, 1), event(1, 1, 1)):
        queue.schedule(item)
    assert [item.event_id.int for item in queue.pop_through(datetime(2026, 1, 1, tzinfo=timezone.utc))] == [1, 2, 3]
    assert len(queue) == 1


def test_queue_cutoff_methods_document_and_obey_inclusive_boundary() -> None:
    boundary = datetime(2026, 1, 2, tzinfo=timezone.utc)
    exclusive = EventQueue()
    inclusive = EventQueue()
    exclusive.schedule(event(1, 2))
    inclusive.schedule(event(1, 2))
    assert exclusive.pop_before(boundary) == ()
    assert [item.event_id.int for item in inclusive.pop_through(boundary)] == [1]


def test_failed_event_rejects_only_failed_event_and_preserves_later_order() -> None:
    scheduler = Scheduler({"seen": []}, START, seed=1)

    def handler(state, queued):
        if queued.event_id.int == 1:
            raise RuntimeError("bad event")
        state["seen"].append(queued.event_id.int)
        return state, "ok"

    scheduler.register_event_handler("increment", handler)
    scheduler.schedule(event(1, 2))
    scheduler.schedule(event(2, 2))
    scheduler.schedule(event(3, 2))
    with pytest.raises(RuntimeError, match="bad event"):
        scheduler.process_due_events(datetime(2026, 1, 3, tzinfo=timezone.utc))

    assert scheduler.state == {"seen": []}
    assert [item.event_id.int for item in scheduler.queue.events] == [2, 3]
    assert [item.status for item in scheduler.history] == [EventStatus.PENDING, EventStatus.REJECTED]
    assert [item.event_id.int for item in scheduler.process_due_events(datetime(2026, 1, 3, tzinfo=timezone.utc))] == [2, 3]
    assert scheduler.state == {"seen": [2, 3]}
    assert [item.status for item in scheduler.history] == [
        EventStatus.PENDING, EventStatus.REJECTED,
        EventStatus.PENDING, EventStatus.EXECUTED, EventStatus.COMPLETED,
        EventStatus.PENDING, EventStatus.EXECUTED, EventStatus.COMPLETED,
    ]


def test_missing_handler_preserves_later_events_for_retry() -> None:
    scheduler = Scheduler([], START, seed=2)
    scheduler.schedule(event(1, 2))
    scheduler.schedule(event(2, 2))
    with pytest.raises(SchedulerError, match="no handler"):
        scheduler.process_due_events(datetime(2026, 1, 3, tzinfo=timezone.utc))
    assert [item.event_id.int for item in scheduler.queue.events] == [2]
    assert [item.event_id.int for item in scheduler.history] == [1, 1]
    assert [item.status for item in scheduler.history] == [EventStatus.PENDING, EventStatus.REJECTED]


def test_lifecycle_records_pending_executed_and_completed_transitions() -> None:
    scheduler = Scheduler({"value": 0}, START, seed=1)
    scheduler.register_event_handler(
        "increment",
        lambda state, queued: ({"value": state["value"] + queued.inputs["amount"]}, "ok"),
    )
    scheduler.schedule(event(4, 2))
    result = scheduler.process_due_events(datetime(2026, 1, 3, tzinfo=timezone.utc))
    assert scheduler.state == {"value": 4}
    assert result[0].status is EventStatus.COMPLETED
    assert [item.status for item in scheduler.history] == [
        EventStatus.PENDING, EventStatus.EXECUTED, EventStatus.COMPLETED
    ]


def test_lifecycle_table_allows_only_documented_edges():
    original = event(40, 2)
    for source, targets in {
        EventStatus.SCHEDULED: (EventStatus.PENDING, EventStatus.CANCELLED),
        EventStatus.PENDING: (EventStatus.EXECUTED, EventStatus.REJECTED),
        EventStatus.EXECUTED: (EventStatus.COMPLETED,),
    }.items():
        for target in targets:
            assert transition_event(
                replace(original, status=source), target
            ).status is target


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (EventStatus.SCHEDULED, EventStatus.COMPLETED),
        (EventStatus.PENDING, EventStatus.CANCELLED),
        (EventStatus.EXECUTED, EventStatus.REJECTED),
        (EventStatus.COMPLETED, EventStatus.PENDING),
        (EventStatus.REJECTED, EventStatus.EXECUTED),
        (EventStatus.CANCELLED, EventStatus.PENDING),
    ],
)
def test_invalid_lifecycle_transition_does_not_mutate_event_history(source, target):
    from dataclasses import replace

    original = event(41, 2)
    current = replace(original, status=source)
    history = [current]
    before = history.copy()
    with pytest.raises(SchedulerError, match="invalid event lifecycle transition"):
        history.append(transition_event(current, target))
    assert history == before


def test_decision_snapshot_is_deeply_immutable_between_handlers() -> None:
    scheduler = Scheduler({"order": ["start"]}, START, seed=1)
    seen = []

    def first(state, snapshot, rngs):
        with pytest.raises(TypeError):
            snapshot.state["new"] = "mutation"
        with pytest.raises(AttributeError):
            snapshot.state["order"].append("mutation")
        state["order"].append("first")
        return state

    def second(state, snapshot, rngs):
        seen.append(snapshot.state["order"])
        state["order"].append("second")
        return state

    scheduler.on_stage(SimulationStage.DECISIONS, first)
    scheduler.on_stage(SimulationStage.DECISIONS, second)
    scheduler.run_month()
    assert seen == [("start",)]


def test_snapshot_freezes_nested_standard_containers():
    scheduler = Scheduler({"nested": [{"items": [1, {"x", "y"}, (2, [3])]}]}, START, 1)
    snapshot = scheduler.snapshot(SimulationStage.DECISIONS)
    frozen = snapshot.state["nested"][0]
    assert isinstance(snapshot.state, type(MappingProxyType({})))
    assert isinstance(frozen["items"], tuple)
    assert isinstance(frozen["items"][1], frozenset)
    assert frozen["items"][2] == (2, (3,))
    with pytest.raises(TypeError):
        frozen["new"] = 1
    with pytest.raises(AttributeError):
        frozen["items"].append(4)


def test_snapshot_can_reuse_flat_immutable_tuple():
    row = ("firm", 42, None, False, 1.5)
    scheduler = Scheduler({"row": row}, START, 1)
    snapshot = scheduler.snapshot(SimulationStage.DECISIONS)
    assert snapshot.state["row"] is row


def test_snapshot_does_not_use_custom_metaclass_equality_to_reuse_tuple():
    class ClaimsToBeComparableToInt(type):
        def __eq__(cls, other):
            return other is int

        __hash__ = type.__hash__

    class Mutable(metaclass=ClaimsToBeComparableToInt):
        pass

    scheduler = Scheduler({"row": (Mutable(),)}, START, 1)
    with pytest.raises(SnapshotFreezeError, match="unsupported snapshot value"):
        scheduler.snapshot(SimulationStage.DECISIONS)


def test_validated_snapshot_tuple_rejects_mutable_descendants():
    with pytest.raises(SnapshotFreezeError, match="exact immutable values"):
        _ValidatedSnapshotTuple(("event", ([],)))


def test_snapshot_rejects_unknown_mutable_object():
    class Mutable:
        def __init__(self):
            self.value = []

    scheduler = Scheduler({"value": Mutable()}, START, 1)
    with pytest.raises(SnapshotFreezeError, match="register a freeze adapter"):
        scheduler.snapshot(SimulationStage.DECISIONS)


def test_registered_snapshot_adapter_produces_frozen_representation():
    class Mutable:
        def __init__(self, values):
            self.values = values

    registry = register_freeze_adapter(DEFAULT_FREEZE_REGISTRY, Mutable, lambda item: {"values": item.values})
    scheduler = Scheduler({"value": Mutable([1, 2])}, START, 1, freeze_registry=registry)
    snapshot = scheduler.snapshot(SimulationStage.DECISIONS)
    assert snapshot.state["value"]["values"] == (1, 2)


def test_freeze_registries_are_isolated_and_scheduler_keeps_configuration():
    class Mutable:
        def __init__(self, value):
            self.value = value

    first_registry = register_freeze_adapter(DEFAULT_FREEZE_REGISTRY, Mutable, lambda item: {"first": item.value})
    second_registry = register_freeze_adapter(DEFAULT_FREEZE_REGISTRY, Mutable, lambda item: {"second": item.value})
    first_scheduler = Scheduler({"x": Mutable([1])}, START, 1, freeze_registry=first_registry)
    second_scheduler = Scheduler({"x": Mutable([1])}, START, 1, freeze_registry=second_registry)
    assert "first" in first_scheduler.snapshot(SimulationStage.DECISIONS).state["x"]
    assert "second" in second_scheduler.snapshot(SimulationStage.DECISIONS).state["x"]
    replacement = first_registry.replacing(Mutable, lambda item: {"replacement": item.value})
    new_scheduler = Scheduler({"x": Mutable([1])}, START, 1, freeze_registry=replacement)
    assert "first" in first_scheduler.snapshot(SimulationStage.DECISIONS).state["x"]
    assert "replacement" in new_scheduler.snapshot(SimulationStage.DECISIONS).state["x"]


def test_freeze_registry_duplicate_rejected_and_replacement_is_copy():
    class Mutable:
        pass

    adapter_a = lambda item: {"a": 1}
    adapter_b = lambda item: {"b": 2}
    original = DEFAULT_FREEZE_REGISTRY.with_adapter(Mutable, adapter_a)
    with pytest.raises(SnapshotFreezeError, match="already registered"):
        original.with_adapter(Mutable, adapter_b)
    replaced = original.replacing(Mutable, adapter_b)
    assert original.get(Mutable) is adapter_a
    assert replaced.get(Mutable) is adapter_b
    assert DEFAULT_FREEZE_REGISTRY.get(Mutable) is None


def test_default_registry_freezes_builtin_containers_without_adapters():
    snapshot = Scheduler({"a": [1, {2, 3}]}, START, 1).snapshot(SimulationStage.DECISIONS)
    assert snapshot.state["a"] == (1, frozenset({2, 3}))


def test_snapshot_rejects_mutable_array_like_value():
    class ArrayLike:
        def __init__(self):
            self.values = [1, 2]

    with pytest.raises(SnapshotFreezeError, match="ArrayLike"):
        Scheduler(ArrayLike(), START, 1).snapshot(SimulationStage.DECISIONS)


def test_failed_stage_rolls_back_state_rng_history_queue_and_can_retry() -> None:
    scheduler = Scheduler({"values": []}, START, seed=9)
    scheduler.rngs.get("agents").random()
    rng_checkpoint = dict(scheduler.rngs.getstate())
    calls = 0

    def stage(state, snapshot, rngs):
        nonlocal calls
        state["values"].append(rngs.get("agents").random())
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary stage failure")
        return state

    scheduler.on_stage(SimulationStage.INFORMATION_UPDATE, stage)
    before = deepcopy(scheduler.state)
    with pytest.raises(RuntimeError, match="temporary"):
        scheduler.run_month()
    assert scheduler.state == before
    assert dict(scheduler.rngs.getstate()) == rng_checkpoint
    assert scheduler.clock.current_month == START
    assert scheduler.snapshots == ()
    scheduler.run_month()
    assert scheduler.clock.current_month == datetime(2026, 2, 1, tzinfo=timezone.utc)


def test_pipeline_orders_scheduled_events_settlement_and_stock_updates() -> None:
    scheduler = Scheduler([], START, seed=1)
    observed = []
    scheduler.register_event_handler(
        "increment", lambda state, queued: (state + ["event"], None)
    )
    scheduler.schedule(event(1, 3))
    scheduler.on_stage(SimulationStage.SETTLEMENT, lambda state, snap, rng: state + ["settlement"])
    scheduler.on_stage(SimulationStage.STATE_UPDATE, lambda state, snap, rng: state + ["stocks"])
    scheduler.add_invariant(lambda state: observed.append(tuple(state)))
    close = scheduler.run_month()
    assert close.snapshot.state == ("event", "settlement", "stocks")
    assert observed == [("event", "settlement", "stocks")]


def test_close_records_seed_and_rng_states_and_restoration_replays_draws() -> None:
    scheduler = Scheduler({}, START, seed=77)
    scheduler.on_stage(
        SimulationStage.INFORMATION_UPDATE,
        lambda state, snap, rngs: (rngs.get("economy").random(), state)[1],
    )
    close = scheduler.run_month()
    assert close.metadata.seed == 77
    assert "economy" in close.metadata.rng_states
    restored = SubsystemRngs(close.metadata.seed)
    restored.setstate(close.metadata.rng_states)
    assert restored.get("economy").random() == scheduler.rngs.get("economy").random()


def test_events_before_current_month_or_past_next_boundary_are_rejected() -> None:
    scheduler = Scheduler({}, START, seed=1)
    with pytest.raises(SchedulerError, match="precedes"):
        scheduler.schedule(
            SimulationEvent(
                UUID(int=1), datetime(2025, 12, 31, 12, tzinfo=timezone.utc),
                0, "increment", "test"
            )
        )
    with pytest.raises(SchedulerError, match="cannot cross"):
        scheduler.process_due_events(datetime(2026, 3, 1, tzinfo=timezone.utc))


def test_exact_month_boundary_event_executes_in_following_period() -> None:
    scheduler = Scheduler([], START, seed=1)
    scheduler.register_event_handler("increment", lambda state, queued: (state + [queued.event_id.int], None))
    exact = SimulationEvent(
        UUID(int=20), datetime(2026, 2, 1, tzinfo=timezone.utc), 0, "increment", "test"
    )
    scheduler.schedule(exact)
    january = scheduler.run_month()
    assert january.snapshot.state == ()
    assert [item.event_id for item in scheduler.queue.events] == [exact.event_id]
    february = scheduler.run_month()
    assert february.snapshot.state == (20,)
    assert [item.status for item in scheduler.history] == [
        EventStatus.PENDING, EventStatus.EXECUTED, EventStatus.COMPLETED
    ]


def test_event_ids_remain_unique_after_terminal_states_and_cancellation() -> None:
    scheduler = Scheduler([], START, seed=1)
    scheduler.register_event_handler("increment", lambda state, queued: (state, None))
    completed = event(1, 2)
    scheduler.schedule(completed)
    scheduler.run_month()
    with pytest.raises(SchedulerError, match="already exists"):
        scheduler.schedule(completed)
    cancelled = event(2, 10, month=2)
    scheduler.schedule(cancelled)
    cancelled_record = scheduler.cancel(cancelled.event_id)
    assert cancelled_record.event_id == cancelled.event_id
    assert cancelled_record.status is EventStatus.CANCELLED
    assert [item.event_id for item in scheduler.history] == [
        completed.event_id, completed.event_id, completed.event_id, cancelled.event_id
    ]
    assert [item.status for item in scheduler.history] == [
        EventStatus.PENDING, EventStatus.EXECUTED, EventStatus.COMPLETED, EventStatus.CANCELLED
    ]
    with pytest.raises(SchedulerError, match="already exists"):
        scheduler.schedule(cancelled)


def test_identical_seeded_runs_have_identical_closes_history_and_rng_states() -> None:
    def run():
        scheduler = Scheduler({"total": 0}, START, seed=1234)
        scheduler.register_event_handler(
            "increment",
            lambda state, queued: (
                {"total": state["total"] + queued.inputs["amount"] + scheduler.rngs.get("economy").randint(0, 9)},
                "done",
            ),
        )
        scheduler.schedule(event(1, 8))
        scheduler.schedule(event(2, 8))
        close = scheduler.run_month()
        return close, scheduler.history, scheduler.snapshots

    assert run() == run()


def test_close_invariant_failure_rolls_back_and_does_not_advance_month() -> None:
    scheduler = Scheduler({"value": 0}, START, seed=1)
    scheduler.add_invariant(lambda state: (_ for _ in ()).throw(ValueError("bad state")))
    with pytest.raises(ValueError, match="bad state"):
        scheduler.run_month()
    assert scheduler.clock.current_month == START
    assert all(snapshot.stage is not SimulationStage.INVARIANTS for snapshot in scheduler.snapshots)
    assert scheduler.snapshots[-1].stage is SimulationStage.STATE_UPDATE
