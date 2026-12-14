"""Capture and replay a single sale without constructing an economy."""

from __future__ import annotations

import argparse
import json
import traceback
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from uuid import UUID, uuid5

from urbansim.economy.market import SaleFirmReference, SalePlan, SalePreparationState, apply_sale, sale_cash_rejection
from urbansim.economy.model import CONFIG_VERSION, SOFTWARE_VERSION, DemandRecord, EconomyState, SyntheticProvenance
from urbansim.finance.ledger import Account, AccountCategory, EntrySide, JournalEntry, JournalTransaction, Ledger, TransactionStatus
from urbansim.simulation.event_transaction import EconomicEventTransaction, StateCell


@dataclass(frozen=True, slots=True)
class SaleAccount:
    account_id: UUID
    account: Account | None
    balance_paise: int | None


@dataclass(frozen=True, slots=True)
class SaleContext:
    event_id: UUID
    fingerprint: str
    month: datetime
    state_version: int
    seed: int
    configuration_fingerprint: str
    software_version: str
    configuration_version: str
    plan: SalePlan
    household_ids: tuple[UUID, ...]
    price_paise: int | None
    inventory_units: int | None
    demand: DemandRecord | None
    firm_provenance: SyntheticProvenance | None
    buyer_cash_account_id: UUID
    journal: JournalTransaction
    journal_before: JournalTransaction | None
    accounts: tuple[SaleAccount, ...]
    event_type: str = "sale"
    execution_stage: str = "settlement"


@dataclass(frozen=True, slots=True)
class SaleFailure:
    exception_type: str
    exception_module: str
    message: str
    traceback: str
    phase: str
    journal_status_after: str | None
    state_committed: bool
    no_posted_sale: bool


@dataclass(frozen=True, slots=True)
class SaleCapture:
    context: SaleContext
    failure: SaleFailure | None
    schema_version: int = 1


def sale_context(state: EconomyState, ledger: Ledger, *, plan: SalePlan, journal: JournalTransaction,
                 journal_before: JournalTransaction | None, event_id: UUID, fingerprint: str,
                 state_version: int, buyer_cash_account_id: UUID, seed: int,
                 configuration_fingerprint: str) -> SaleContext:
    """Project only the inputs read by preparation, cash validation and posting."""
    account_ids = dict.fromkeys(entry.account_id for entry in journal.entries)
    if journal_before is not None:
        account_ids.update(dict.fromkeys(entry.account_id for entry in journal_before.entries))
    account_ids[buyer_cash_account_id] = None
    accounts = []
    for account_id in account_ids:
        account = ledger.get_account(account_id)
        accounts.append(SaleAccount(account_id, account,
                                    ledger.balance_paise(account_id) if account is not None else None))
    firm = state.firms.get(plan.firm_id)
    product = state.products.get(plan.product_id)
    month = journal.effective_at
    return SaleContext(
        event_id, fingerprint, month, state_version, seed, configuration_fingerprint,
        SOFTWARE_VERSION, CONFIG_VERSION, plan,
        tuple(sorted(link.household_id for link in state.memberships.values()
                     if link.individual_id == plan.individual_id and link.active_at(month))),
        product.price_paise if product is not None else None,
        state.inventory_units.get((plan.firm_id, plan.product_id)), state.demand.get(plan.individual_id),
        firm.provenance if firm is not None else None, buyer_cash_account_id, journal, journal_before,
        tuple(accounts),
    )


def describe_failure(error: Exception, phase: str, journal: JournalTransaction | None) -> SaleFailure:
    return SaleFailure(type(error).__qualname__, type(error).__module__, str(error),
                       "".join(traceback.format_exception(error)),
                       phase, journal.status.value if journal else None, False,
                       journal is None or journal.status is not TransactionStatus.POSTED)


def _json_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"Unsupported sale capture field {type(value).__name__}")


def capture_json(capture: SaleCapture) -> str:
    return json.dumps(asdict(capture), default=_json_value, indent=2, allow_nan=False) + "\n"


def _journal(data):
    if data is None:
        return None
    return JournalTransaction(
        UUID(data["transaction_id"]), data["description"],
        tuple(JournalEntry(UUID(row["account_id"]), EntrySide(row["side"]), row["amount_paise"])
              for row in data["entries"]),
        datetime.fromisoformat(data["effective_at"]), TransactionStatus(data["status"]),
        UUID(data["reversal_of"]) if data["reversal_of"] is not None else None,
    )


def _account(data):
    if data is None:
        return None
    return Account(UUID(data["account_id"]), data["name"], AccountCategory(data["category"]),
                   data["currency"], data["overdraft_limit_paise"])


def _provenance(data):
    return SyntheticProvenance(data["seed"], data["config_version"], data["source"]) if data is not None else None


def _demand(data):
    if data is None:
        return None
    return DemandRecord(
        UUID(data["individual_id"]), UUID(data["product_id"]), datetime.fromisoformat(data["month"]),
        data["desired_units"], data["affordable_units"], data["fulfilled_units"],
        _provenance(data["provenance"]),
    )


def load_capture(text: str) -> SaleCapture:
    """Read the versioned artifact without constructing or running an economy."""
    try:
        data = json.loads(text)
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Unsupported sale capture schema version")
        c = data["context"]
        plan = c["plan"]
        journal = _journal(c["journal"])
        if journal is None:
            raise ValueError("Missing sale replay dependency: journal")
        context = SaleContext(
            UUID(c["event_id"]), c["fingerprint"], datetime.fromisoformat(c["month"]),
            c["state_version"], c["seed"], c["configuration_fingerprint"],
            c["software_version"], c["configuration_version"],
            SalePlan(UUID(plan["individual_id"]), UUID(plan["firm_id"]), UUID(plan["product_id"]),
                     plan["quantity_units"], plan["amount_paise"]),
            tuple(UUID(value) for value in c["household_ids"]), c["price_paise"], c["inventory_units"],
            _demand(c["demand"]), _provenance(c["firm_provenance"]), UUID(c["buyer_cash_account_id"]),
            journal, _journal(c["journal_before"]),
            tuple(SaleAccount(UUID(row["account_id"]), _account(row["account"]), row["balance_paise"])
                  for row in c["accounts"]),
            c["event_type"], c["execution_stage"],
        )
        failure = SaleFailure(**data["failure"]) if data["failure"] is not None else None
        return SaleCapture(context, failure)
    except KeyError as error:
        raise ValueError(f"Missing sale replay dependency: {error.args[0]}") from error
    except (TypeError, AttributeError) as error:
        raise ValueError(f"Invalid sale replay capture: {error}") from error


class SaleReplay:
    """Run the shared sale path against isolated physical and financial state."""

    def __init__(self, context: SaleContext) -> None:
        self.context = context
        self.failure: SaleFailure | None = None
        journal = context.journal
        if (context.software_version, context.configuration_version) != (SOFTWARE_VERSION, CONFIG_VERSION):
            raise ValueError("Sale replay requires the captured software and configuration versions")
        if context.event_type != "sale" or journal.reversal_of is not None:
            raise ValueError("Sale replay supports ordinary unreversed sale journals")
        if journal.status is not TransactionStatus.PENDING or journal.effective_at != context.month:
            raise ValueError("Sale replay requires a pending sale journal for the captured month")
        prior = context.journal_before
        if prior is not None and (prior.status is not TransactionStatus.PENDING or prior.reversal_of is not None
                                  or prior.transaction_id != journal.transaction_id):
            raise ValueError("Sale replay supports only the recorded sale's pending journal as prior history")
        required = {entry.account_id for entry in journal.entries} | {context.buyer_cash_account_id}
        if prior is not None:
            required.update(entry.account_id for entry in prior.entries)
        accounts = {row.account_id: row for row in context.accounts}
        if required - accounts.keys():
            missing = ", ".join(map(str, sorted(required - accounts.keys())))
            raise ValueError(f"Missing sale replay account dependency: {missing}")
        if len(accounts) != len(context.accounts):
            raise ValueError("Duplicate accounts in sale replay capture")
        self.ledger = Ledger(row.account for row in context.accounts if row.account is not None)
        self._restore_balances()
        if prior is not None:
            self.ledger.stage(prior)
        plan = context.plan
        self.state = StateCell(SalePreparationState(
            {(plan.firm_id, plan.product_id): context.inventory_units} if context.inventory_units is not None else {},
            {plan.individual_id: context.demand} if context.demand is not None else {},
            [],
            {plan.firm_id: SaleFirmReference(context.firm_provenance)} if context.firm_provenance is not None else {},
        ))
        self.transactions = EconomicEventTransaction(self.ledger, self.state)

    def _restore_balances(self) -> None:
        c = self.context
        entries = []
        offset_id = uuid5(c.event_id, "replay opening offset")
        if any(row.account_id == offset_id for row in c.accounts):
            raise ValueError("Replay opening offset collides with a captured account")
        for row in c.accounts:
            if row.account is None and row.balance_paise is None:
                continue  # The account was absent in the original ledger.
            if (row.account is None or row.account.account_id != row.account_id
                    or type(row.balance_paise) is not int):
                raise ValueError(f"Invalid sale replay account or balance: {row.account_id}")
            if row.balance_paise:
                normal = row.account.normal_side
                opposite = EntrySide.CREDIT if normal == EntrySide.DEBIT else EntrySide.DEBIT
                amount = abs(row.balance_paise)
                entries.extend((JournalEntry(row.account_id, normal if row.balance_paise > 0 else opposite, amount),
                                JournalEntry(offset_id, opposite if row.balance_paise > 0 else normal, amount)))
        if entries:
            self.ledger.add_account(Account(offset_id, "Replay opening offset", AccountCategory.EQUITY,
                                            overdraft_limit_paise=sum(row.amount_paise for row in entries)))
            opening_id = uuid5(c.event_id, "replay opening balances")
            if opening_id == c.journal.transaction_id:
                raise ValueError("Replay opening journal collides with the sale journal")
            opening = JournalTransaction(opening_id, "Replay opening balances", tuple(entries), c.month)
            self.ledger.stage(opening)
            self.ledger.post(opening_id)

    def execute(self):
        c = self.context
        self.failure = None

        def report_failure(_version, phase, error, _prior):
            self.failure = describe_failure(error, phase, self.ledger.get_transaction(c.journal.transaction_id))

        return self.transactions.execute_event(
            c.event_id, c.fingerprint, lambda old: apply_sale(old, c.plan, c.month, c.event_id, c.journal.transaction_id),
            transaction=c.journal, result={"event_type": c.event_type},
            validate=lambda: sale_cash_rejection(self.ledger.balance_paise(c.buyer_cash_account_id), c.plan.amount_paise),
            _on_failure=report_failure,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    try:
        capture = load_capture(args.capture.read_text(encoding="utf-8"))
        replay = SaleReplay(capture.context)
    except (ValueError, OSError) as error:
        parser.exit(2, f"Cannot replay sale: {error}\n")
    try:
        outcome = replay.execute()
    except Exception:
        if replay.failure is None:
            raise
        failure = replay.failure
        recorded = capture.failure
        match = recorded is not None and (
            failure.exception_module, failure.exception_type, failure.message, failure.phase
        ) == (
            recorded.exception_module, recorded.exception_type, recorded.message, recorded.phase
        )
        print(json.dumps({"scope": "isolated_sale", "matched_recorded_failure": match,
                          "failure": asdict(failure)}, indent=2))
        return 0 if match else 1
    print(json.dumps({"scope": "isolated_sale", "outcome": outcome.status.value, "reason": outcome.reason,
                      "matched_recorded_failure": False}, indent=2))
    return 0 if capture.failure is None and outcome.status.value == "committed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
