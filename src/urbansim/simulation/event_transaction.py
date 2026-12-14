"""In-memory coordination of one Ledger post and one state replacement.

The supported atomicity boundary is one :class:`StateCell` and one
``EconomicEventTransaction`` manager in one process. Preparation callbacks
must be pure: they receive a private state copy and must return a candidate
without writing to the Ledger, a database, or another external service.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum
from logging import getLogger
from threading import RLock
from typing import Callable, Generic, TypeVar
from uuid import UUID

from urbansim.finance.ledger import JournalTransaction, Ledger, TransactionStatus

State = TypeVar("State")
_PREPARED_TOKEN = object()
_OUTCOME_RESERVED = object()
_LOG = getLogger(__name__)


class EconomicEventError(ValueError):
    """Raised when an economic event cannot safely be committed."""


class EconomicEventStatus(Enum):
    COMMITTED = "committed"
    REJECTED = "rejected"
    FAILED_BEFORE_COMMIT = "failed_before_commit"
    RECOVERY_REQUIRED = "recovery_required"


@dataclass(frozen=True, slots=True)
class EconomicEventOutcome:
    event_id: UUID
    payload_fingerprint: str
    status: EconomicEventStatus
    transaction_id: UUID | None
    result: object = None
    reason: str | None = None


@dataclass(frozen=True, slots=True, init=False)
class PreparedEconomicEvent(Generic[State]):
    """Candidate tied to one cell and the exact version it was derived from.

    Instances are created by :meth:`StateCell.prepare`. The candidate is
    stored privately and the public property returns a defensive copy.
    """

    event_id: UUID
    payload_fingerprint: str
    _candidate_state: State
    transaction: JournalTransaction | None
    result: object
    _cell_token: object
    _state_version: int

    def __init__(
        self,
        event_id: UUID,
        payload_fingerprint: str,
        candidate_state: State,
        transaction: JournalTransaction | None,
        result: object,
        *,
        _token: object,
        _cell_token: object,
        _state_version: int,
    ) -> None:
        if _token is not _PREPARED_TOKEN:
            raise EconomicEventError("prepared events must be created by StateCell.prepare")
        object.__setattr__(self, "event_id", event_id)
        object.__setattr__(self, "payload_fingerprint", payload_fingerprint)
        object.__setattr__(self, "_candidate_state", candidate_state)
        object.__setattr__(self, "transaction", transaction)
        object.__setattr__(self, "result", result)
        object.__setattr__(self, "_cell_token", _cell_token)
        object.__setattr__(self, "_state_version", _state_version)

    @property
    def candidate_state(self) -> State:
        """Return an isolated view; mutating it cannot alter the prepared value."""
        return deepcopy(self._candidate_state)


class StateCell(Generic[State]):
    """Versioned state with lock-protected preparation and reference commit.

    Reads return defensive copies. All supported writes happen through
    ``EconomicEventTransaction.execute`` while this cell's lock is held.
    State values therefore need to support ``deepcopy``; domain objects with
    external mutation hooks are outside this in-memory contract.
    """

    __slots__ = ("_value", "_version", "_lock", "_identity")

    def __init__(self, initial_state: State) -> None:
        self._lock = RLock()
        self._value = deepcopy(initial_state)
        self._version = 0
        self._identity = object()

    @property
    def value(self) -> State:
        with self._lock:
            return deepcopy(self._value)

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def prepare(
        self,
        event_id: UUID,
        payload_fingerprint: str,
        prepare_state: Callable[[State], State],
        transaction: JournalTransaction | None = None,
        result: object = None,
    ) -> PreparedEconomicEvent[State]:
        """Capture version and compute an isolated candidate under the lock.

        ``prepare_state`` is controlled domain code and must be pure. It sees
        only a deep copy, so mutation of that input cannot change live state.
        """
        _validate_event_metadata(event_id, payload_fingerprint, prepare_state, transaction)
        with self._lock:
            expected_version = self._version
            source = deepcopy(self._value)
            candidate = deepcopy(prepare_state(source))
            return PreparedEconomicEvent(
                event_id,
                payload_fingerprint,
                candidate,
                transaction,
                result,
                _token=_PREPARED_TOKEN,
                _cell_token=self._identity,
                _state_version=expected_version,
            )


def _validate_event_metadata(
    event_id: UUID,
    payload_fingerprint: str,
    prepare_state: Callable[[State], State],
    transaction: JournalTransaction | None,
) -> None:
    if not isinstance(event_id, UUID):
        raise TypeError("event_id must be a UUID")
    if not isinstance(payload_fingerprint, str) or not payload_fingerprint.strip():
        raise ValueError("payload_fingerprint must be non-empty")
    if not callable(prepare_state):
        raise TypeError("prepare_state must be callable")
    if transaction is not None and not isinstance(transaction, JournalTransaction):
        raise TypeError("transaction must be a JournalTransaction or None")


class EconomicEventTransaction(Generic[State]):
    """Commit a prepared candidate and optional journal through one Ledger.

    The manager lock serializes event identity/idempotency. The cell lock
    serializes state versions and is held from stale-candidate validation
    through the Ledger post and final state-reference replacement.
    """

    def __init__(self, ledger: Ledger, state: StateCell[State]) -> None:
        if not isinstance(ledger, Ledger):
            raise TypeError("ledger must be a Ledger")
        if not isinstance(state, StateCell):
            raise TypeError("state must be a StateCell")
        self._ledger = ledger
        self._state = state
        self._lock = RLock()
        self._outcomes: dict[UUID, EconomicEventOutcome | object] = {}

    @property
    def outcomes(self) -> tuple[EconomicEventOutcome, ...]:
        with self._lock:
            return tuple(
                outcome for outcome in self._outcomes.values()
                if isinstance(outcome, EconomicEventOutcome)
            )

    def execute(
        self,
        prepared: PreparedEconomicEvent[State],
        *,
        validate: Callable[[], str | None],
        _mark_phase: Callable[[str], None] | None = None,
    ) -> EconomicEventOutcome:
        if not isinstance(prepared, PreparedEconomicEvent):
            raise TypeError("prepared must be a PreparedEconomicEvent")
        if not callable(validate):
            raise TypeError("validate must be callable")

        with self._lock:
            prior = self._outcomes.get(prepared.event_id)
            if isinstance(prior, EconomicEventOutcome):
                if prior.payload_fingerprint != prepared.payload_fingerprint:
                    raise EconomicEventError("event ID was reused with a different payload")
                if prior.status in (EconomicEventStatus.COMMITTED, EconomicEventStatus.REJECTED):
                    return prior
                # FAILED_BEFORE_COMMIT can be retried with the same payload.
                if prior.status is EconomicEventStatus.RECOVERY_REQUIRED:
                    raise EconomicEventError("event requires manual recovery")

            if prepared._cell_token is not self._state._identity:
                raise EconomicEventError("prepared candidate belongs to a different StateCell")

            # Reserve the dictionary slot and construct the eventual success
            # record before any irreversible Ledger operation.
            committed = EconomicEventOutcome(
                prepared.event_id,
                prepared.payload_fingerprint,
                EconomicEventStatus.COMMITTED,
                prepared.transaction.transaction_id if prepared.transaction else None,
                result=prepared.result,
            )
            self._outcomes[prepared.event_id] = _OUTCOME_RESERVED

            with self._state._lock:
                if prepared._state_version != self._state._version:
                    outcome = EconomicEventOutcome(
                        prepared.event_id, prepared.payload_fingerprint,
                        EconomicEventStatus.FAILED_BEFORE_COMMIT, None,
                        reason="prepared candidate is stale",
                    )
                    self._outcomes[prepared.event_id] = outcome
                    raise EconomicEventError("prepared candidate is stale; prepare again")

                try:
                    if _mark_phase is not None:
                        _mark_phase("validation")
                    reason = validate()
                    if reason:
                        outcome = EconomicEventOutcome(
                            prepared.event_id, prepared.payload_fingerprint,
                            EconomicEventStatus.REJECTED, None, reason=reason,
                        )
                        self._outcomes[prepared.event_id] = outcome
                        return outcome

                    if prepared.transaction is not None:
                        self._post_transaction(prepared.transaction, _mark_phase)

                    # No callback, copy, validation, or version check follows
                    # Ledger.post: this is the non-failing commit sequence.
                    self._state._value = prepared._candidate_state
                    self._state._version += 1
                    self._outcomes[prepared.event_id] = committed
                    return committed
                except Exception as exc:
                    posted = self._is_posted(prepared.transaction)
                    status = (
                        EconomicEventStatus.RECOVERY_REQUIRED
                        if posted
                        else EconomicEventStatus.FAILED_BEFORE_COMMIT
                    )
                    outcome = EconomicEventOutcome(
                        prepared.event_id,
                        prepared.payload_fingerprint,
                        status,
                        prepared.transaction.transaction_id if posted and prepared.transaction else None,
                        reason=str(exc) or type(exc).__name__,
                    )
                    self._outcomes[prepared.event_id] = outcome
                    raise

    def execute_event(
        self,
        event_id: UUID,
        payload_fingerprint: str,
        prepare_state: Callable[[State], State],
        *,
        transaction: JournalTransaction | None = None,
        result: object = None,
        validate: Callable[[], str | None],
        _on_failure: Callable[[int, str, Exception, JournalTransaction | None], None] | None = None,
    ) -> EconomicEventOutcome:
        """Prepare and commit under one uninterrupted StateCell lock.

        This is the preferred API when the entire preparation-to-commit
        critical section must be serialized. The preparation callback runs
        while the cell lock is held and must be pure and bounded.
        The internal failure observer runs under the same locks.
        """
        _validate_event_metadata(event_id, payload_fingerprint, prepare_state, transaction)
        if not callable(validate):
            raise TypeError("validate must be callable")
        with self._lock:
            prior = self._outcomes.get(event_id)
            if isinstance(prior, EconomicEventOutcome):
                if prior.payload_fingerprint != payload_fingerprint:
                    raise EconomicEventError("event ID was reused with a different payload")
                if prior.status in (EconomicEventStatus.COMMITTED, EconomicEventStatus.REJECTED):
                    return prior
                if prior.status is EconomicEventStatus.RECOVERY_REQUIRED:
                    raise EconomicEventError("event requires manual recovery")
            with self._state._lock:
                journal_before = (
                    self._ledger.get_transaction(transaction.transaction_id)
                    if _on_failure is not None and transaction is not None else None
                )
                phase = "input_copy"

                observe_failure = mark_phase = None
                if _on_failure is not None:
                    def observe_failure(error: Exception) -> None:
                        try:
                            _on_failure(self._state._version, phase, error, journal_before)
                        except Exception:
                            _LOG.exception("Could not capture event failure %s", event_id)

                    def mark_phase(value: str) -> None:
                        nonlocal phase
                        phase = value

                try:
                    source = deepcopy(self._state._value)
                    phase = "preparation"
                    try:
                        candidate = prepare_state(source)
                    finally:
                        del source
                    phase = "candidate_copy"
                    candidate = deepcopy(candidate)
                except Exception as exc:
                    failed = EconomicEventOutcome(
                        event_id, payload_fingerprint,
                        EconomicEventStatus.FAILED_BEFORE_COMMIT, None,
                        reason=str(exc) or type(exc).__name__,
                    )
                    self._outcomes[event_id] = failed
                    if observe_failure is not None:
                        observe_failure(exc)
                    raise

                phase = "pre_commit"
                try:
                    prepared = PreparedEconomicEvent(
                        event_id,
                        payload_fingerprint,
                        candidate,
                        transaction,
                        result,
                        _token=_PREPARED_TOKEN,
                        _cell_token=self._state._identity,
                        _state_version=self._state._version,
                    )
                    # Keep both locks across validation, posting and the state swap.
                    return self.execute(prepared, validate=validate, _mark_phase=mark_phase)
                except Exception as exc:
                    if observe_failure is not None:
                        observe_failure(exc)
                    raise

    def _post_transaction(self, transaction: JournalTransaction, mark_phase: Callable[[str], None] | None) -> None:
        if mark_phase is not None:
            mark_phase("journal_check_or_stage")
        existing = self._ledger.get_transaction(transaction.transaction_id)
        if existing is None:
            self._ledger.stage(transaction)
        elif replace(existing, status=TransactionStatus.PENDING) != transaction:
            raise EconomicEventError("Ledger transaction ID already has a different payload")
        elif existing.status is TransactionStatus.POSTED:
            raise EconomicEventError("Ledger transaction is already posted outside this event")
        if mark_phase is not None:
            mark_phase("ledger_post")
        self._ledger.post(transaction.transaction_id)

    def _is_posted(self, transaction: JournalTransaction | None) -> bool:
        if transaction is None:
            return False
        existing = self._ledger.get_transaction(transaction.transaction_id)
        return existing is not None and existing.status is TransactionStatus.POSTED


def prepare_economic_event(
    event_id: UUID,
    payload_fingerprint: str,
    state: StateCell[State],
    prepare_state: Callable[[State], State],
    transaction: JournalTransaction | None,
    result: object = None,
) -> PreparedEconomicEvent[State]:
    """Prepare against a StateCell, binding the result to its captured version."""
    if not isinstance(state, StateCell):
        raise TypeError("state must be a StateCell; candidates must be version-bound")
    return state.prepare(event_id, payload_fingerprint, prepare_state, transaction, result)
