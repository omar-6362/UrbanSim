from datetime import datetime, timezone
from threading import Event, Thread
from uuid import UUID

import pytest

from urbansim.finance import (
    Account,
    AccountCategory,
    EntrySide,
    JournalEntry,
    JournalTransaction,
    Ledger,
)
from urbansim.simulation.event_transaction import (
    EconomicEventError,
    EconomicEventStatus,
    EconomicEventTransaction,
    PreparedEconomicEvent,
    StateCell,
    prepare_economic_event,
)


def make_tx(txid=20):
    cash = Account(UUID(int=1), "Cash", AccountCategory.ASSET)
    income = Account(UUID(int=2), "Revenue", AccountCategory.INCOME)
    tx = JournalTransaction(
        UUID(int=txid), "sale", (
            JournalEntry(cash.account_id, EntrySide.DEBIT, 100),
            JournalEntry(income.account_id, EntrySide.CREDIT, 100),
        ), datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    return Ledger([cash, income]), tx, cash.account_id


def prepared(cell, transaction, state_delta=1, event_id=10, fingerprint="fp", entered=None, release=None):
    def prepare(old):
        if entered is not None:
            entered.set()
        if release is not None:
            assert release.wait(timeout=3)
        return old + state_delta

    return prepare_economic_event(
        UUID(int=event_id), fingerprint, cell, prepare, transaction, "ok"
    )


def test_validation_rejection_leaves_ledger_and_state_unchanged():
    ledger, tx, cash_id = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    result = manager.execute(prepared(cell, tx), validate=lambda: "invalid")
    assert result.status is EconomicEventStatus.REJECTED
    assert cell.value == 0 and ledger.balance_paise(cash_id) == 0
    assert ledger.transactions == ()


def test_success_posts_one_transaction_and_applies_candidate_once():
    ledger, tx, cash_id = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    item = prepared(cell, tx)
    first = manager.execute(item, validate=lambda: None)
    retry = manager.execute(item, validate=lambda: pytest.fail("must not revalidate committed event"))
    assert first == retry
    assert first.status is EconomicEventStatus.COMMITTED
    assert cell.value == 1 and ledger.balance_paise(cash_id) == 100
    assert len(ledger.posted_transactions) == 1
    assert cell.version == 1


def test_duplicate_event_id_with_different_payload_rejected():
    ledger, tx, _ = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    manager.execute(prepared(cell, tx), validate=lambda: None)
    altered = prepared(cell, None, fingerprint="other")
    with pytest.raises(EconomicEventError, match="different payload"):
        manager.execute(altered, validate=lambda: None)


def test_stale_candidate_is_rejected_before_ledger_post():
    ledger, first_tx, cash_id = make_tx(20)
    _, second_tx, _ = make_tx(21)
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    stale = prepared(cell, second_tx, event_id=11)
    manager.execute(prepared(cell, first_tx), validate=lambda: None)

    with pytest.raises(EconomicEventError, match="stale"):
        manager.execute(stale, validate=lambda: pytest.fail("stale candidate validated"))

    assert cell.value == 1
    assert ledger.balance_paise(cash_id) == 100
    assert [item.transaction_id for item in ledger.posted_transactions] == [first_tx.transaction_id]


def test_candidate_is_bound_to_its_cell_and_constructor_cannot_forge_it():
    ledger, tx, _ = make_tx()
    first_cell, second_cell = StateCell(0), StateCell(0)
    item = prepared(first_cell, tx)
    with pytest.raises(EconomicEventError, match="different StateCell"):
        EconomicEventTransaction(ledger, second_cell).execute(item, validate=lambda: None)
    with pytest.raises(EconomicEventError, match="created by StateCell"):
        PreparedEconomicEvent(
            UUID(int=1), "fp", 1, None, None,
            _token=None, _cell_token=object(), _state_version=0,
        )
    with pytest.raises(AttributeError):
        item.transaction = None


def test_cell_defensively_copies_initial_state_reads_and_candidate_view():
    ledger, tx, _ = make_tx()
    initial = {"items": [1]}
    cell = StateCell(initial)
    initial["items"].append(2)
    read = cell.value
    read["items"].append(3)
    item = prepare_economic_event(
        UUID(int=10), "fp", cell,
        lambda state: {"items": state["items"] + [4]}, tx,
    )
    item.candidate_state["items"].append(5)

    assert cell.value == {"items": [1]}
    assert item.candidate_state == {"items": [1, 4]}


def test_posting_failure_leaves_physical_state_unchanged():
    ledger, tx, _ = make_tx()
    ledger.stage(tx)
    ledger.post(tx.transaction_id)
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    with pytest.raises(EconomicEventError, match="already posted"):
        manager.execute(prepared(cell, tx), validate=lambda: None)
    assert cell.value == 0


def test_ledger_post_failure_leaves_state_unchanged_and_event_can_retry():
    ledger, tx, cash_id = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    item = prepared(cell, tx)
    original_post = ledger.post
    calls = 0

    def fail_once(transaction_id):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("injected posting failure")
        return original_post(transaction_id)

    ledger.post = fail_once
    with pytest.raises(RuntimeError, match="injected"):
        manager.execute(item, validate=lambda: None)
    assert cell.value == 0 and ledger.balance_paise(cash_id) == 0
    assert manager.outcomes[-1].status is EconomicEventStatus.FAILED_BEFORE_COMMIT

    result = manager.execute(item, validate=lambda: None)
    assert result.status is EconomicEventStatus.COMMITTED
    assert cell.value == 1 and ledger.balance_paise(cash_id) == 100


def test_preparation_failure_is_recorded_and_same_event_can_retry():
    ledger, tx, cash_id = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    first = True

    def prepare(state):
        nonlocal first
        if first:
            first = False
            raise RuntimeError("injected preparation failure")
        return state + 1

    with pytest.raises(RuntimeError, match="preparation"):
        manager.execute_event(UUID(int=88), "same-payload", prepare,
                              transaction=tx, validate=lambda: None)
    assert manager.outcomes[-1].status is EconomicEventStatus.FAILED_BEFORE_COMMIT
    assert cell.value == 0 and ledger.balance_paise(cash_id) == 0
    outcome = manager.execute_event(UUID(int=88), "same-payload", prepare,
                                    transaction=tx, validate=lambda: None)
    assert outcome.status is EconomicEventStatus.COMMITTED
    assert cell.value == 1 and ledger.balance_paise(cash_id) == 100


def test_two_events_prepared_at_same_version_do_not_lose_update():
    ledger, first_tx, _ = make_tx(20)
    _, second_tx, _ = make_tx(21)
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    first = prepared(cell, first_tx, event_id=10)
    second = prepared(cell, second_tx, event_id=11)
    manager.execute(first, validate=lambda: None)
    with pytest.raises(EconomicEventError, match="stale"):
        manager.execute(second, validate=lambda: None)
    assert cell.value == 1
    assert len(ledger.posted_transactions) == 1


def test_two_concurrent_events_cannot_overwrite_the_same_state_version():
    ledger, first_tx, _ = make_tx(20)
    _, second_tx, _ = make_tx(21)
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    items = (prepared(cell, first_tx, event_id=10), prepared(cell, second_tx, event_id=11))
    start = Event()
    results = []
    errors = []

    def deliver(item):
        start.wait(timeout=3)
        try:
            results.append(manager.execute(item, validate=lambda: None))
        except EconomicEventError as error:
            errors.append(error)

    threads = [Thread(target=deliver, args=(item,)) for item in items]
    for thread in threads:
        thread.start()
    start.set()
    for thread in threads:
        thread.join(timeout=3)

    assert all(not thread.is_alive() for thread in threads)
    assert len(results) == 1 and len(errors) == 1
    assert cell.value == 1 and cell.version == 1
    assert len(ledger.posted_transactions) == 1


def test_concurrent_preparation_is_serialized_with_commit_lock():
    ledger, tx, _ = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    entered, release = Event(), Event()
    errors = []

    def prepare_blocking():
        try:
            prepared(cell, tx, entered=entered, release=release)
        except Exception as error:  # surfaced in the main thread below
            errors.append(error)

    thread = Thread(target=prepare_blocking)
    thread.start()
    assert entered.wait(timeout=3)

    # A supported read blocks until candidate preparation exits the cell lock.
    read_finished = Event()
    read_thread = Thread(target=lambda: (cell.value, read_finished.set()))
    read_thread.start()
    assert not read_finished.wait(timeout=0.05)
    release.set()
    thread.join(timeout=3)
    read_thread.join(timeout=3)
    assert not thread.is_alive() and not read_thread.is_alive()
    assert not errors
    assert read_finished.is_set()


def test_cell_lock_covers_validation_post_and_state_commit():
    ledger, tx, _ = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    item = prepared(cell, tx)
    validation_entered, release_validation = Event(), Event()

    def validate():
        validation_entered.set()
        assert release_validation.wait(timeout=3)
        return None

    event_thread = Thread(
        target=lambda: manager.execute(item, validate=validate),
    )
    event_thread.start()
    assert validation_entered.wait(timeout=3)

    prepared_event = Event()
    prepare_thread = Thread(
        target=lambda: (
            prepare_economic_event(UUID(int=99), "other", cell, lambda state: state + 1, None),
            prepared_event.set(),
        ),
    )
    prepare_thread.start()
    assert not prepared_event.wait(timeout=0.05)
    release_validation.set()
    event_thread.join(timeout=3)
    prepare_thread.join(timeout=3)
    assert not event_thread.is_alive() and not prepare_thread.is_alive()
    assert prepared_event.is_set()
    assert cell.value == 1


def test_execute_event_holds_cell_lock_from_capture_through_commit():
    ledger, tx, _ = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    preparing, release_prepare = Event(), Event()
    validating, release_validation = Event(), Event()

    def prepare(state):
        preparing.set()
        assert release_prepare.wait(timeout=3)
        return state + 1

    def validate():
        validating.set()
        assert release_validation.wait(timeout=3)
        return None

    event_thread = Thread(target=lambda: manager.execute_event(
        UUID(int=10), "fp", prepare,
        transaction=tx, validate=validate,
    ))
    event_thread.start()
    assert preparing.wait(timeout=3)

    read_finished = Event()
    read_thread = Thread(target=lambda: (cell.value, read_finished.set()))
    read_thread.start()
    release_prepare.set()
    assert validating.wait(timeout=3)
    assert not read_finished.wait(timeout=0.05)
    release_validation.set()
    event_thread.join(timeout=3)
    read_thread.join(timeout=3)
    assert not event_thread.is_alive() and not read_thread.is_alive()
    assert read_finished.is_set()
    assert cell.value == 1


def test_concurrent_duplicate_delivery_posts_and_applies_once():
    ledger, tx, cash_id = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    item = prepared(cell, tx)
    barrier = Event()
    results = []
    errors = []

    def deliver():
        barrier.wait(timeout=3)
        try:
            results.append(manager.execute(item, validate=lambda: None))
        except Exception as error:
            errors.append(error)

    threads = [Thread(target=deliver) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.set()
    for thread in threads:
        thread.join(timeout=3)
    assert not errors
    assert len(results) == 2 and results[0] == results[1]
    assert cell.value == 1 and cell.version == 1
    assert ledger.balance_paise(cash_id) == 100
    assert len(ledger.posted_transactions) == 1


def test_later_event_failure_does_not_undo_earlier_commit():
    ledger, tx, cash_id = make_tx()
    cell = StateCell(0)
    manager = EconomicEventTransaction(ledger, cell)
    manager.execute(prepared(cell, tx, event_id=10), validate=lambda: None)
    failed = prepare_economic_event(
        UUID(int=11), "fp", cell, lambda old: old + 1, None,
    )
    with pytest.raises(ValueError):
        manager.execute(failed, validate=lambda: (_ for _ in ()).throw(ValueError("reject")))
    assert cell.value == 1 and ledger.balance_paise(cash_id) == 100
