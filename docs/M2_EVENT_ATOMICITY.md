# M2 in-memory event transaction boundary

This module coordinates one physical-state candidate and, optionally, one
financial journal transaction for an economic event. Financial truth remains
owned exclusively by `Ledger`; this boundary does not duplicate Ledger
validation or balance logic.

## Supported lifecycle

1. `EconomicEventTransaction.execute_event(...)` serializes event identities
   with its manager lock, then acquires the cell lock before capturing state
   and version.
2. While retaining both locks, it copies state, runs the pure preparation
   callback, copies the candidate, creates a cell/version-bound
   `PreparedEconomicEvent`, and reserves the outcome slot.
3. It checks candidate ownership and version before validation or Ledger
   posting. Stale candidates fail before any financial posting.
4. Validation and Ledger staging/posting occur while retaining the cell lock.
   The Ledger remains responsible for all journal validation and atomic
   posting.
5. After a successful post, the code performs only a reference assignment to
   the prepared candidate, a version increment, and replacement of the
   already-reserved in-memory outcome entry. No callback, copy, domain
   validation, or further Ledger operation follows the post.

`execute_event` is the preferred public API and holds the `StateCell`'s
`threading.RLock` continuously from state/version capture through candidate
preparation, validation, posting, and replacement. `StateCell.prepare` plus
`EconomicEventTransaction.execute` remain available for callers that need to
prepare ahead of time: the prepared candidate is bound to its captured cell
version and stale candidates are rejected before posting, but the lock is
released between those calls. Thus the split API provides stale-write
prevention, while only `execute_event` provides one uninterrupted critical
section. Reads through
`StateCell.value` return defensive deep copies. The constructor copies its
initial value. Candidate preparation copies both input and output, and the
public `PreparedEconomicEvent.candidate_state` property also returns a
defensive copy. Supported state changes are therefore limited to
`EconomicEventTransaction.execute`; direct access to underscore-prefixed
internals is outside the public contract. State objects must support
`deepcopy` and must not perform external writes from copy hooks or preparation
callbacks.

## Concurrency and boundary

The supported boundary is a single `StateCell`, one `EconomicEventTransaction`
manager, one process, and thread-level concurrency. `execute_event` spans the
full state capture, preparation, validation, posting, and replacement
critical section. A
candidate prepared before another event commits is stale and rejected before
posting. The manager lock serializes idempotency checks for concurrent delivery
through that manager.

One event cannot coordinate multiple StateCells. There is no multi-lock
protocol, cross-manager event-id registry, cross-process lock, or durable
idempotency store. A caller must use one state aggregate per transaction
boundary. Preparation and validation callbacks are constrained domain code:
they must be deterministic/pure with respect to external systems and must not
post to the Ledger, write a database, or mutate other shared state. The API
isolates their state input but Python cannot prevent arbitrary I/O by a
callback.

## Failure and retry behavior

- A validation reason records `REJECTED`; same-identity/same-fingerprint
  retries return that rejection. A different fingerprint for the same event
  identity raises `EconomicEventError`.
- A pre-commit exception records `FAILED_BEFORE_COMMIT`. The same event and
  fingerprint may be retried. If Ledger staging succeeded but posting failed,
  the identical pending journal can be posted on retry; a conflicting journal
  with the same transaction ID is rejected.
- A stale candidate records failure and must be prepared again against the
  current cell version using a new event identity or after correcting the
  caller's event flow; the stale candidate cannot post.
- An already posted journal found without a corresponding committed outcome
  is not silently adopted as success. It is reported as an error/recovery
  condition, because another path may have posted it.
- If an unexpected in-process error occurs after Ledger posting, the event is
  recorded `RECOVERY_REQUIRED`; the posted journal is never represented as
  rolled back.
- Earlier committed events remain committed if a later event fails.

## Guarantee and limitations

Under the documented single-process/thread model and use of the public API,
the StateCell cannot change between candidate version check and final
replacement. Once `Ledger.post()` succeeds, there is no ordinary callback,
copy, validation, or stale-version check remaining that can fail before the
physical reference is replaced. All potentially fallible state calculations
and candidate copies occur before posting.

This is not crash atomicity or a durable transaction. Process termination
after Ledger posting and before the in-memory state assignment/outcome update
can leave the journal posted while runtime state is not committed. Outcome
records and idempotency are in-memory only. Recovery across process restart,
database transactions, transactional outboxes, and cross-domain atomicity are
not provided. Python-level catastrophic failures (process termination,
memory exhaustion, or asynchronous interruption) are outside the ordinary
application-level guarantee.
