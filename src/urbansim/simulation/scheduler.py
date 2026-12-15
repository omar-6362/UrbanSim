"""Deterministic monthly clock and event scheduler.

Handlers contain domain behavior supplied by callers. Event handlers must
return a candidate state and result; they must not post ledger entries or
make decisions on behalf of agents. Stage handlers follow M1's explicit
pipeline order. History stores immutable transition records (pending,
executed, then completed; or pending then rejected).
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import hashlib
import heapq
import math
import random
from types import MappingProxyType
from typing import Callable, Generic, Mapping, TypeVar
from uuid import UUID

State = TypeVar("State")
Result = TypeVar("Result")


class SchedulerError(ValueError):
    """Raised when a clock, event, or simulation transition is invalid."""


class EventStatus(Enum):
    SCHEDULED = "scheduled"
    PENDING = "pending"
    EXECUTED = "executed"
    COMPLETED = "completed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


EVENT_STATUS_TRANSITIONS: Mapping[EventStatus, frozenset[EventStatus]] = MappingProxyType(
    {
        EventStatus.SCHEDULED: frozenset({EventStatus.PENDING, EventStatus.CANCELLED}),
        EventStatus.PENDING: frozenset({EventStatus.EXECUTED, EventStatus.REJECTED}),
        EventStatus.EXECUTED: frozenset({EventStatus.COMPLETED}),
        EventStatus.COMPLETED: frozenset(),
        EventStatus.REJECTED: frozenset(),
        EventStatus.CANCELLED: frozenset(),
    }
)


class SimulationStage(Enum):
    INFORMATION_UPDATE = "information_update"
    DECISIONS = "decisions"
    SUBMISSION = "submission"
    VALIDATION = "validation"
    INTERACTIONS = "interactions"
    SCHEDULED_EVENTS = "scheduled_events"
    SETTLEMENT = "settlement"
    STATE_UPDATE = "state_update"
    INVARIANTS = "invariants"
    MONTHLY_CLOSE = "monthly_close"


MONTHLY_PIPELINE = (
    SimulationStage.INFORMATION_UPDATE,
    SimulationStage.DECISIONS,
    SimulationStage.SUBMISSION,
    SimulationStage.VALIDATION,
    SimulationStage.INTERACTIONS,
    SimulationStage.SCHEDULED_EVENTS,
    SimulationStage.SETTLEMENT,
    SimulationStage.STATE_UPDATE,
    SimulationStage.INVARIANTS,
    SimulationStage.MONTHLY_CLOSE,
)


def _require_aware(value: datetime, name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")


class SnapshotFreezeError(TypeError):
    """Raised when a value has no registered immutable snapshot form."""


class FreezeAdapterRegistry:
    """Immutable adapter configuration. Changes return a new registry."""

    def __init__(self, adapters: Mapping[type[object], Callable[[object], object]] = MappingProxyType({})) -> None:
        copied = dict(adapters)
        if any(not isinstance(key, type) or not callable(adapter) for key, adapter in copied.items()):
            raise TypeError("registry keys must be types and adapters must be callable")
        self._adapters = MappingProxyType(copied)

    @property
    def adapters(self) -> Mapping[type[object], Callable[[object], object]]:
        return self._adapters

    def with_adapter(self, value_type: type[object], adapter: Callable[[object], object]) -> FreezeAdapterRegistry:
        if value_type in self._adapters:
            raise SnapshotFreezeError(f"freeze adapter already registered for {value_type.__qualname__}")
        return FreezeAdapterRegistry({**self._adapters, value_type: adapter})

    def replacing(self, value_type: type[object], adapter: Callable[[object], object]) -> FreezeAdapterRegistry:
        if value_type not in self._adapters:
            raise SnapshotFreezeError(f"no freeze adapter registered for {value_type.__qualname__}")
        return FreezeAdapterRegistry({**self._adapters, value_type: adapter})

    def get(self, value_type: type[object]) -> Callable[[object], object] | None:
        return self._adapters.get(value_type)


_IMMUTABLE_TYPES = (type(None), bool, int, float, complex, str, bytes, range)
# Type identity cannot be overridden by a custom metaclass.
_IMMUTABLE_TYPE_IDS = frozenset(map(id, _IMMUTABLE_TYPES))
DEFAULT_FREEZE_REGISTRY = FreezeAdapterRegistry()


def _is_immutable_tuple_value(value: object) -> bool:
    return id(type(value)) in _IMMUTABLE_TYPE_IDS or (
        type(value) is tuple and all(map(_is_immutable_tuple_value, value))
    )


@dataclass(frozen=True, slots=True)
class _ValidatedSnapshotTuple:
    """Cache a plain tuple after checking all descendants exactly once."""

    value: tuple[object, ...]

    def __post_init__(self) -> None:
        if type(self.value) is not tuple or not _is_immutable_tuple_value(self.value):
            raise SnapshotFreezeError("validated snapshot tuples require exact immutable values")


def register_freeze_adapter(registry: FreezeAdapterRegistry, value_type: type[object], adapter: Callable[[object], object]) -> FreezeAdapterRegistry:
    """Return a new registry with an adapter; the input registry is unchanged."""
    if not isinstance(value_type, type):
        raise TypeError("value_type must be a type")
    if not callable(adapter):
        raise TypeError("adapter must be callable")
    return registry.with_adapter(value_type, adapter)


def _freeze(value: object, registry: FreezeAdapterRegistry = DEFAULT_FREEZE_REGISTRY) -> object:
    """Freeze supported primitives/containers or reject unknown object types."""
    if isinstance(value, _IMMUTABLE_TYPES):
        if isinstance(value, float) and not math.isfinite(value):
            return value
        return value
    if isinstance(value, (Enum, datetime)):
        return value
    if isinstance(value, dict):
        return MappingProxyType({_freeze(key, registry): _freeze(item, registry) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item, registry) for item in value)
    if isinstance(value, tuple):
        if type(value) is tuple and all(id(type(item)) in _IMMUTABLE_TYPE_IDS for item in value):
            return value
        return tuple(_freeze(item, registry) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze(item, registry) for item in value)
    if isinstance(value, frozenset):
        return frozenset(_freeze(item, registry) for item in value)
    if type(value) is _ValidatedSnapshotTuple:
        return value.value
    adapter = registry.get(type(value))
    if adapter is not None:
        frozen = adapter(value)
        if frozen is value:
            raise SnapshotFreezeError("freeze adapter returned the original mutable object")
        return _freeze(frozen)
    raise SnapshotFreezeError(
        f"unsupported snapshot value type {type(value).__qualname__}; register a freeze adapter"
    )


@dataclass(frozen=True, slots=True)
class MonthlyClock:
    """Monthly accounting clock whose timestamps are month starts."""

    current_month: datetime

    def __post_init__(self) -> None:
        _require_aware(self.current_month, "current_month")
        if self.current_month.day != 1 or any(
            (self.current_month.hour, self.current_month.minute,
             self.current_month.second, self.current_month.microsecond)
        ):
            raise ValueError("current_month must be the start of a month")

    def advance(self) -> MonthlyClock:
        year = self.current_month.year + (self.current_month.month == 12)
        month = 1 if self.current_month.month == 12 else self.current_month.month + 1
        return MonthlyClock(self.current_month.replace(year=year, month=month))


@dataclass(frozen=True, slots=True)
class SimulationEvent(Generic[Result]):
    """Immutable event metadata, payload, and lifecycle state."""

    event_id: UUID
    timestamp: datetime
    priority: int
    event_type: str
    origin: str
    inputs: object = None
    status: EventStatus = EventStatus.SCHEDULED
    result: Result | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, UUID):
            raise TypeError("event_id must be a UUID")
        _require_aware(self.timestamp, "timestamp")
        if isinstance(self.priority, bool) or not isinstance(self.priority, int):
            raise TypeError("priority must be an integer")
        if not isinstance(self.event_type, str) or not self.event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        if not isinstance(self.origin, str) or not self.origin.strip():
            raise ValueError("origin must be a non-empty string")
        if not isinstance(self.status, EventStatus):
            raise TypeError("status must be an EventStatus")
        object.__setattr__(self, "inputs", deepcopy(self.inputs))


def transition_event(
    event: SimulationEvent[object], target: EventStatus
) -> SimulationEvent[object]:
    """Validate a lifecycle edge before returning its immutable record."""
    if not isinstance(target, EventStatus):
        raise SchedulerError("target lifecycle status must be an EventStatus")
    if target not in EVENT_STATUS_TRANSITIONS[event.status]:
        raise SchedulerError(
            f"invalid event lifecycle transition: {event.status.value} -> {target.value}"
        )
    return replace(event, status=target)


class EventQueue:
    """Queue events by (timestamp, priority, event_id).

    ``pop_through`` includes events exactly at its timestamp; ``pop_before``
    excludes them. Scheduler month processing uses ``pop_before`` because
    accounting periods are [month_start, next_month_start).
    """

    def __init__(self) -> None:
        self._heap: list[tuple[datetime, int, int, UUID]] = []
        self._events: dict[UUID, SimulationEvent[object]] = {}

    def __len__(self) -> int:
        return len(self._heap)

    @property
    def events(self) -> tuple[SimulationEvent[object], ...]:
        return tuple(sorted(self._events.values(), key=self._key))

    @staticmethod
    def _key(event: SimulationEvent[object]) -> tuple[datetime, int, int]:
        return event.timestamp.astimezone(timezone.utc), event.priority, event.event_id.int

    def schedule(self, event: SimulationEvent[object]) -> None:
        if event.status is not EventStatus.SCHEDULED:
            raise SchedulerError("only scheduled events can enter the event queue")
        if event.event_id in self._events:
            raise SchedulerError(f"event {event.event_id} already exists")
        self._events[event.event_id] = event
        heapq.heappush(self._heap, (*self._key(event), event.event_id))

    def _pop(self, boundary: datetime, inclusive: bool) -> tuple[SimulationEvent[object], ...]:
        _require_aware(boundary, "boundary")
        utc_boundary = boundary.astimezone(timezone.utc)
        selected: list[SimulationEvent[object]] = []
        while self._heap:
            timestamp = self._heap[0][0]
            if timestamp > utc_boundary or (timestamp == utc_boundary and not inclusive):
                break
            *_, event_id = heapq.heappop(self._heap)
            selected.append(self._events.pop(event_id))
        return tuple(selected)

    def pop_through(self, through: datetime) -> tuple[SimulationEvent[object], ...]:
        """Remove all events timestamped at or before ``through``."""
        return self._pop(through, inclusive=True)

    def pop_before(self, boundary: datetime) -> tuple[SimulationEvent[object], ...]:
        """Remove all events strictly earlier than ``boundary``."""
        return self._pop(boundary, inclusive=False)

    def restore(self, events: tuple[SimulationEvent[object], ...]) -> None:
        """Put unprocessed events back without changing their sort order."""
        for event in events:
            if event.event_id in self._events:
                raise SchedulerError(f"event {event.event_id} already exists")
            self.schedule(event)

    def cancel(self, event_id: UUID) -> SimulationEvent[object]:
        event = self._events.pop(event_id, None)
        if event is None:
            raise SchedulerError(f"event {event_id} is not scheduled")
        self._heap = [item for item in self._heap if item[-1] != event_id]
        heapq.heapify(self._heap)
        return transition_event(event, EventStatus.CANCELLED)


class SubsystemRngs:
    """Independent deterministic random streams derived by subsystem name."""

    def __init__(self, seed: int, subsystems: tuple[str, ...] = ()) -> None:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise TypeError("seed must be an integer")
        self.seed = seed
        self._rngs: dict[str, random.Random] = {}
        for name in sorted(set(subsystems)):
            self.get(name)

    def get(self, subsystem: str) -> random.Random:
        if not isinstance(subsystem, str) or not subsystem:
            raise ValueError("subsystem must be a non-empty string")
        if subsystem not in self._rngs:
            digest = hashlib.sha256(subsystem.encode("utf-8")).digest()
            name_seed = int.from_bytes(digest[:8], "big")
            self._rngs[subsystem] = random.Random((self.seed << 64) ^ name_seed)
        return self._rngs[subsystem]

    def getstate(self) -> Mapping[str, object]:
        return MappingProxyType({name: rng.getstate() for name, rng in self._rngs.items()})

    def setstate(self, states: Mapping[str, object]) -> None:
        restored: dict[str, random.Random] = {}
        for name, state in states.items():
            if not isinstance(name, str) or not name:
                raise ValueError("RNG state names must be non-empty strings")
            rng = random.Random()
            try:
                rng.setstate(state)  # type: ignore[arg-type]
            except (TypeError, ValueError) as error:
                raise ValueError(f"invalid RNG state for subsystem {name!r}") from error
            restored[name] = rng
        self._rngs = restored


@dataclass(frozen=True, slots=True)
class StateSnapshot(Generic[State]):
    timestamp: datetime
    stage: SimulationStage
    state: State
    freeze_registry: FreezeAdapterRegistry = DEFAULT_FREEZE_REGISTRY

    def __post_init__(self) -> None:
        _require_aware(self.timestamp, "timestamp")
        object.__setattr__(self, "state", _freeze(self.state, self.freeze_registry))


@dataclass(frozen=True, slots=True)
class ReproducibilityMetadata:
    seed: int
    rng_states: Mapping[str, object]
    configuration_version: str | None = None
    configuration_fingerprint: str | None = None
    software_version: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "rng_states", MappingProxyType(deepcopy(dict(self.rng_states))))
        if self.configuration_version is not None and not self.configuration_version.strip():
            raise ValueError("configuration_version cannot be empty")
        if self.configuration_fingerprint is not None and not self.configuration_fingerprint.strip():
            raise ValueError("configuration_fingerprint cannot be empty")
        if self.software_version is not None and not self.software_version.strip():
            raise ValueError("software_version cannot be empty")


@dataclass(frozen=True, slots=True)
class MonthlyClose(Generic[State]):
    month: datetime
    snapshot: StateSnapshot[State]
    events_processed: int
    metadata: ReproducibilityMetadata


EventHandler = Callable[[State, SimulationEvent[object]], tuple[State, Result]]
StageHandler = Callable[[State, StateSnapshot[State], SubsystemRngs], State]
Invariant = Callable[[State], None]


class Scheduler(Generic[State]):
    """Single-process scheduler with transactional monthly stages.

    Each stage is atomic: it operates on a candidate state and RNG checkpoint.
    On any exception, the stage's state, RNG draws, queue changes, history,
    snapshots, and counters are restored. A failed month can therefore be
    retried or resumed without an undocumented partial month.
    """

    def __init__(self, initial_state: State, start_month: datetime, seed: int, *, freeze_registry: FreezeAdapterRegistry = DEFAULT_FREEZE_REGISTRY) -> None:
        self.clock = MonthlyClock(start_month)
        self.state = deepcopy(initial_state)
        self.seed = seed
        self.freeze_registry = freeze_registry
        self.rngs = SubsystemRngs(seed)
        self.queue = EventQueue()
        self.history: list[SimulationEvent[object]] = []
        self._event_ids: set[UUID] = set()
        self._event_handlers: dict[str, EventHandler[State, object]] = {}
        self._stage_handlers: dict[SimulationStage, list[StageHandler[State]]] = {
            stage: [] for stage in MONTHLY_PIPELINE
        }
        self._invariants: list[Invariant[State]] = []
        self._snapshots: list[StateSnapshot[State]] = []
        self._event_count = 0
        self._stage_index = 0

    @property
    def snapshots(self) -> tuple[StateSnapshot[State], ...]:
        return tuple(self._snapshots)

    def schedule(self, event: SimulationEvent[object]) -> None:
        if event.event_id in self._event_ids:
            raise SchedulerError(f"event {event.event_id} already exists in scheduler history")
        if event.timestamp.astimezone(timezone.utc) < self.clock.current_month.astimezone(timezone.utc):
            raise SchedulerError("event timestamp precedes the current month")
        self.queue.schedule(event)
        self._event_ids.add(event.event_id)

    def cancel(self, event_id: UUID) -> SimulationEvent[object]:
        cancelled = self.queue.cancel(event_id)
        self.history.append(cancelled)
        return cancelled

    def register_event_handler(self, event_type: str, handler: EventHandler[State, object]) -> None:
        if not event_type or event_type in self._event_handlers:
            raise SchedulerError("event type must be non-empty and registered only once")
        self._event_handlers[event_type] = handler

    def on_stage(self, stage: SimulationStage, handler: StageHandler[State]) -> None:
        if not isinstance(stage, SimulationStage):
            raise TypeError("stage must be a SimulationStage")
        self._stage_handlers[stage].append(handler)

    def add_invariant(self, invariant: Invariant[State]) -> None:
        self._invariants.append(invariant)

    def snapshot(self, stage: SimulationStage) -> StateSnapshot[State]:
        snap = StateSnapshot(self.clock.current_month, stage, self.state, self.freeze_registry)
        self._snapshots.append(snap)
        return snap

    def _process_due_events(self, through: datetime) -> tuple[SimulationEvent[object], ...]:
        due = self.queue.pop_before(through)
        completed: list[SimulationEvent[object]] = []
        for index, event in enumerate(due):
            pending = transition_event(event, EventStatus.PENDING)
            self.history.append(pending)
            handler = self._event_handlers.get(event.event_type)
            if handler is None:
                self.history.append(transition_event(pending, EventStatus.REJECTED))
                self.queue.restore(due[index + 1 :])
                raise SchedulerError(f"no handler registered for event type {event.event_type}")
            try:
                candidate, result = handler(deepcopy(self.state), pending)
            except Exception:
                self.history.append(transition_event(pending, EventStatus.REJECTED))
                self.queue.restore(due[index + 1 :])
                raise
            self.state = candidate
            executed = transition_event(pending, EventStatus.EXECUTED)
            executed = replace(executed, result=result)
            self.history.append(executed)
            completed_event = replace(transition_event(executed, EventStatus.COMPLETED), result=result)
            self.history.append(completed_event)
            completed.append(completed_event)
            self._event_count += 1
        return tuple(completed)

    def process_due_events(self, through: datetime) -> tuple[SimulationEvent[object], ...]:
        """Process events strictly before a validated month boundary.

        Explicit processing may not cross the next month start. The exact
        boundary event remains queued for processing during that next month.
        """
        _require_aware(through, "through")
        boundary = self._next_month_boundary()
        if through.astimezone(timezone.utc) > boundary.astimezone(timezone.utc):
            raise SchedulerError("event processing cannot cross the next month boundary")
        if through.astimezone(timezone.utc) < self.clock.current_month.astimezone(timezone.utc):
            raise SchedulerError("event processing cannot precede the current month")
        for queued in self.queue.events:
            if queued.timestamp.astimezone(timezone.utc) < self.clock.current_month.astimezone(timezone.utc):
                raise SchedulerError("queued event timestamp precedes the current month")
        return self._process_due_events(through)

    def run_month(self, *, checkpoint: Callable[[str], None] | None = None) -> MonthlyClose[State]:
        if self._stage_index == 0:
            self._event_count = 0
        while self._stage_index < len(MONTHLY_PIPELINE):
            stage = MONTHLY_PIPELINE[self._stage_index]
            if checkpoint:
                checkpoint(stage.name.replace("_", " ").title())
            state_before = deepcopy(self.state)
            rng_before = deepcopy(dict(self.rngs.getstate()))
            queue_before = self.queue.events
            history_length = len(self.history)
            snapshot_length = len(self._snapshots)
            count_before = self._event_count
            snapshot = self.snapshot(stage)
            try:
                for handler in self._stage_handlers[stage]:
                    candidate = handler(deepcopy(self.state), snapshot, self.rngs)
                    self.state = candidate
                if stage is SimulationStage.SCHEDULED_EVENTS:
                    self._process_due_events(self._next_month_boundary())
                elif stage is SimulationStage.INVARIANTS:
                    self._run_invariants()
            except Exception:
                self.state = state_before
                self.rngs.setstate(rng_before)
                self.queue = EventQueue()
                self.queue.restore(queue_before)
                del self.history[history_length:]
                del self._snapshots[snapshot_length:]
                self._event_count = count_before
                raise
            self._stage_index += 1

        month = self.clock.current_month
        close_snapshot = self.snapshot(SimulationStage.MONTHLY_CLOSE)
        close = MonthlyClose(
            month=month,
            snapshot=close_snapshot,
            events_processed=self._event_count,
            metadata=ReproducibilityMetadata(self.seed, self.rngs.getstate()),
        )
        self._event_count = 0
        self._stage_index = 0
        self.clock = self.clock.advance()
        return close

    def _run_invariants(self) -> None:
        for invariant in self._invariants:
            invariant(self.state)

    def _next_month_boundary(self) -> datetime:
        return self.clock.advance().current_month


