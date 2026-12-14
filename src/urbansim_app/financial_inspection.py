"""Read-only finance projections and explicitly gated desktop commands."""

from dataclasses import dataclass, fields
from datetime import datetime
from itertools import islice
from uuid import UUID, uuid5

from urbansim.economy.initialization import run_namespace
from urbansim.economy.model import FinancialPartyReference, FinancialPartyType
from urbansim.finance.ledger import TransactionStatus

PAGE_SIZE = 25
HISTORICAL_SECTIONS = frozenset({"Bank", "Deposits", "Loans", "Wage tax", "Government", "External trade"})


@dataclass(frozen=True, slots=True)
class FinanceLookup:
    run_id: str
    token: UUID
    section: str
    identifier: UUID | None
    offset: int
    month: datetime | None


def closed_finance_report(close, request: FinanceLookup, bank_position=None) -> str:
    """Read the financial records actually captured in a published close."""
    state = close.snapshot.state.get("m3_financial_records", {})
    key = str(request.identifier) if request.identifier else None
    offset = request.offset
    if not 0 <= offset <= 1_000_000:
        raise ValueError("Offset must be between 0 and 1,000,000.")
    rows = [f"Published month close: {close.month:%Y-%m}. All money amounts are integer INR paise."]
    if request.section == "Bank":
        if bank_position is None:
            rows.append("No configured bank position was published for this close.")
        else:
            rows.extend(f"{field.name.replace('_', ' ')}: {getattr(bank_position, field.name)}"
                        for field in fields(bank_position))
    elif request.section == "Deposits":
        rows.append("Retained account relationships. Individual deposit balances were not recorded for this close.")
        records = (item for item in state.get("deposits", ()) if key in (None, item[0], item[3]))
        for deposit, bank, party, owner, asset, liability, _ in islice(records, offset, offset + PAGE_SIZE):
            rows.append(f"{deposit} · {party} {owner} · bank {bank}\n  Asset {asset} · counterpart liability {liability}")
    elif request.section == "External trade":
        month = close.month.isoformat()
        records = (item for item in close.snapshot.state.get("external_trade_records", ())
                   if item[1] == month and key in (None, item[0]))
        for item in islice(records, offset, offset + PAGE_SIZE):
            event, _, direction, product, domestic_price, units, _, currency, minor_units, unit_price, value, numerator, denominator, source, at, converted, *_ = item
            rows.append(f"{direction} · {event} · {units} units · product {product}\n"
                        f"  {unit_price} minor units/unit · {value} minor units ({minor_units} per {currency})\n"
                        f"  FX {numerator}/{denominator} paise per {currency} · {source} · {at}\n"
                        f"  Converted {converted} paise · domestic price {domestic_price} paise/unit")
    elif request.section == "Wage tax":
        records = (item for item in state.get("government_tax_liabilities", ()) if key in (None, item[0]))
        rows.extend(f"{person} · cumulative assessed {assessed}, collected {collected}, outstanding {assessed - collected} paise"
                    for person, assessed, collected in islice(records, offset, offset + PAGE_SIZE))
    elif request.section == "Loans":
        records = (item for item in state.get("loans", ()) if key in (None, item[0]))
        for item in islice(records, offset, offset + PAGE_SIZE):
            loan, firm, original, outstanding, arrears, interest, interest_arrears, *_, status = item
            rows.append(f"{loan} · firm {firm} · {status}\n"
                        f"  Principal original {original}, outstanding {outstanding}, arrears {arrears} paise\n"
                        f"  Accrued interest {interest}, interest arrears {interest_arrears} paise")
    elif request.section == "Government":
        month = close.month.isoformat()
        actual = next((item for item in state.get("government_actuals", ()) if item[0] == month), None)
        if actual is not None:
            labels = ("Tax assessed", "Tax collected", "Purchases", "Transfers", "Borrowing", "Principal repaid",
                      "Interest paid", "Fiscal balance", "Opening debt", "Closing debt")
            rows.extend(f"{label}: {amount} paise" for label, amount in zip(labels, actual[1:], strict=True))
        holdings = (item for item in state.get("debt_holdings", ()) if key in (None, item[0]))
        for holding, _, party, owner, asset, liability, issued, repaid, _ in islice(holdings, offset, offset + PAGE_SIZE):
            rows.append(f"Holding {holding} · {party} {owner} · principal issued {issued}, repaid {repaid} paise\n"
                        f"  Holder asset account {asset} · government liability account {liability}")
    else:
        raise ValueError("This section is available only at the current worker boundary.")
    if len(rows) == 1:
        rows.append("No matching records were retained for this close.")
    return "\n".join(rows)


@dataclass(frozen=True, slots=True)
class FinanceCommand:
    token: UUID
    kind: str
    target: UUID
    paise: int
    interest_paise: int = 0
    repayment_weights: tuple[int, ...] = ()
    holder_type: FinancialPartyType = FinancialPartyType.FIRM


@dataclass(frozen=True, slots=True)
class OperationRecord:
    sequence: int
    month: str
    command: FinanceCommand
    status: str
    event_id: UUID | None = None
    journal_id: UUID | None = None
    reason: str | None = None


def apply_finance_command(sim, command: FinanceCommand, sequence: int, status: str):
    """Call only on the owning worker thread, between calls to run_month."""
    clock = sim.scheduler.clock.current_month
    if (status not in {"ready", "paused"} or sim._month_checkpoint is not None
            or sim.scheduler._stage_index != 0 or sim._active_month_context == clock
            or len(sim.metrics) >= sim.config.months or sim.retryable_event_ids):
        raise ValueError("Financial commands require an idle boundary before the next month starts.")
    if command.kind in {"debt", "procurement", "transfer"}:
        if (status != "ready" or clock != sim.config.start_month
                or sim._active_month != clock or sim._active_month_context is not None
                or sim._opening_cash or sim.metrics):
            raise ValueError("Fiscal commands are available only during initial setup, before month one.")
        config = sim.government_config
        if config is None:
            raise ValueError("Enable Government in Configuration.")
        if ((command.kind == "procurement" and config.monthly_procurement_paise)
                or (command.kind == "transfer" and config.monthly_transfer_per_household_paise)):
            raise ValueError("Use configured settlement or a manual setup payment. They share the same event identity.")
        if command.kind in {"procurement", "transfer"} and any(
            event.month == clock and event.event_type == f"government-{command.kind}"
            and command.target in event.entity_ids for event in sim.state.events
        ):
            raise ValueError("This recipient already has a setup payment of that type for month one.")
    operation_id = uuid5(run_namespace(sim.config.seed), f"desktop-operation:{sequence}:{command.kind}")
    if command.kind == "loan":
        return sim.originate_firm_loan(operation_id, command.target, command.paise, command.repayment_weights)
    if command.kind == "recovery":
        return sim.recover_defaulted_loan(command.target, operation_id, command.paise, command.interest_paise)
    if command.kind == "debt":
        if command.holder_type is FinancialPartyType.INDIVIDUAL:
            raise ValueError("Individual-funded setup debt is unavailable because it precedes individual opening cash capture.")
        return sim.issue_government_debt(operation_id, FinancialPartyReference(command.holder_type, command.target), command.paise)
    if command.kind == "procurement":
        return sim.procure_firm(command.target, command.paise)
    if command.kind == "transfer":
        return sim.transfer_to_household(command.target, command.paise)
    raise ValueError("Unknown financial operation.")


def finance_report(sim, section: str, identifier: UUID | None, offset: int) -> str:
    """Return one page of read-only finance data in integer paise."""
    if not 0 <= offset <= 1_000_000:
        raise ValueError("Offset must be between 0 and 1,000,000.")
    state, ledger = sim.state, sim.ledger
    rows = [f"Worker boundary balances and records. Scheduler month: {sim.scheduler.clock.current_month:%Y-%m}. "
            "Amounts ending in paise are INR minor units."]
    if section == "Bank":
        if sim.banking_config is None:
            return "Bank operations are disabled. The M3 foundation can still contain bank accounts."
        position = sim.bank_position
        rows.extend(f"{f.name}: {getattr(position, f.name)}" for f in fields(position))
        rows.append(f"Minimum reserve ratio: {sim.banking_config.minimum_reserve_ratio_basis_points} bp")
        rows.append("Reserves show available reserve assets. The reserve floor and assets-versus-deposits solvency checks are distinct model safeguards.")
        rows.append(f"Bank UUID: {state.bank.bank_id}")
    elif section == "Deposits":
        deposits = state.deposit_accounts
        exact = deposits.get(identifier)
        records = (exact,) if exact is not None else islice(
            (item for item in deposits.values() if identifier in (None, item.depositor.party_id)),
            offset, offset + PAGE_SIZE,
        )
        for deposit in records:
            if deposit is None:
                continue
            asset, liability = deposit.depositor_asset_account_id, deposit.bank_liability_account_id
            rows.append(f"{deposit.deposit_id} · {deposit.depositor.party_type.value} {deposit.depositor.party_id}\n"
                        f"  Depositor asset {asset}: {ledger.balance_paise(asset)} paise\n"
                        f"  Bank liability {liability}: {ledger.balance_paise(liability)} paise")
    elif section == "Loans":
        loans = state.loans
        records = (loans.get(identifier),) if identifier else islice(loans.values(), offset, offset + 25)
        for loan in records:
            if loan is None:
                continue
            rows.append(f"{loan.loan_id} · firm {loan.firm_id} · {loan.status.value}\n"
                        f"  Original principal {loan.original_principal_paise}, outstanding {loan.principal_outstanding_paise}, "
                        f"arrears {loan.principal_arrears_paise}, paid {loan.principal_paid_paise} paise\n"
                        f"  Accrued interest {loan.accrued_interest_paise}, interest arrears {loan.interest_arrears_paise}, "
                        f"interest paid {loan.interest_paid_paise} paise")
    elif section == "Loan schedules":
        if identifier is None:
            raise ValueError("Enter a loan UUID from the Loans section.")
        loan = state.loans.get(identifier)
        if loan is not None:
            rows.append(f"Loan {identifier} · firm {loan.firm_id} · {loan.status.value}\n"
                        f"Originated: {loan.originated_at.isoformat()} · last accrued: {loan.last_accrued_at.isoformat()}\n"
                        f"Annual interest: {loan.annual_interest_rate_basis_points} bp · day count: {loan.day_count_basis} · "
                        f"missed installments: {loan.missed_installments}\n"
                        f"Schedule cursor: {loan.next_installment_index}/{len(loan.installments)}. "
                        "See Loans for amounts actually paid and outstanding.")
            for number, item in enumerate(islice(loan.installments, offset, offset + PAGE_SIZE), offset + 1):
                rows.append(f"{number}. {item.due_at.isoformat()} · scheduled principal {item.principal_paise} paise")
    elif section == "Loan accruals":
        records = (item for item in reversed(state.interest_rounding_records) if identifier in (None, item.loan_id))
        for item in islice(records, offset, offset + PAGE_SIZE):
            rows.append(f"{item.record_id} · loan {item.loan_id} · {item.accrued_at.isoformat()}\n"
                        f"  {item.unrounded_numerator}/{item.unrounded_denominator} paise → {item.rounded_paise} paise "
                        f"({item.method}, difference numerator {item.rounding_difference_numerator})")
    elif section in {"Loan events", "Fiscal events"}:
        origination = None
        if section == "Loan events" and (loan := state.loans.get(identifier)) is not None:
            origination = sim.loan_origination_event_id(loan.loan_id, loan.originated_at)
        events = (item for item in reversed(state.events)
                  if identifier is None or identifier in item.entity_ids or item.event_id == origination)
        if section == "Loan events":
            events = (item for item in events if item.event_type in {
                "loan_origination", "interest_accrual", "loan_payment", "missed_payment",
                "loan_default", "interest_accrual_after_default", "loan_recovery",
            })
        else:
            events = (item for item in events if item.event_type.startswith(("government-", "wage-tax-")))
        for item in islice(events, offset, offset + PAGE_SIZE):
            rows.append(f"{item.month:%Y-%m} · {item.event_type} · {item.event_id} · {item.amount_paise} paise\n"
                        f"  Parties/records: {', '.join(map(str, item.entity_ids))} · journal {item.transaction_id or 'none'}")
    elif section == "Government":
        government = state.government
        config = sim.government_config
        if government is None or config is None:
            return "Government fiscal operations are disabled."
        year = sim._active_month.year if sim.metrics else sim.config.start_month.year
        spent = sum(e.amount_paise for e in state.events if e.month.year == year and e.event_type in (
            "government-procurement", "government-transfer", "government-interest-payment"))
        rows += [f"Government UUID: {government.government_id}",
                 f"Treasury cash {government.cash_account_id}: {ledger.balance_paise(government.cash_account_id)} paise",
                 f"Annual budget ({year}): {config.annual_budget_paise} paise, recorded spending: {spent} paise",
                 f"Unspent budget: {max(0, config.annual_budget_paise - spent)} paise",
                 f"Borrowing limit: {config.borrowing_limit_paise} paise",
                 f"Debt liability {government.debt_liability_account_id}: {ledger.balance_paise(government.debt_liability_account_id)} paise",
                 f"Outstanding wage tax: {sum(x.outstanding_paise for x in state.government_tax_liabilities.values())} paise"]
        if state.government_actuals:
            actual = next(reversed(state.government_actuals.values()))
            rows.append("Most recent fiscal close")
            rows.extend(f"{f.name}: {getattr(actual, f.name)}" for f in fields(actual))
        holdings = state.government_debt_holdings
        records = (holdings.get(identifier),) if identifier else islice(holdings.values(), offset, offset + 25)
        for item in records:
            if item is not None:
                rows.append(f"Holding {item.holding_id}: {item.holder.party_type.value} {item.holder.party_id}\n"
                            f"  Holder asset {item.holder_asset_account_id}: {ledger.balance_paise(item.holder_asset_account_id)} paise "
                            f"(account total); government liability {item.government_liability_account_id}\n"
                            f"  Principal issued {item.principal_issued_paise}, repaid {item.debt_repaid_paise} paise")
    elif section == "Accounts":
        records = (ledger.get_account(identifier),) if identifier else ledger.account_page(offset, 25)
        for account in records:
            if account is not None:
                rows.append(f"{account.account_id} · {account.name} · {account.category.value} · "
                            f"{ledger.balance_paise(account.account_id)} paise")
        if identifier:
            rows.extend(_owners(state, identifier))
    elif section == "Wage tax":
        rows.append("Cumulative liabilities at this worker boundary. See Fiscal events for dated assessments and collections.")
        records = (item for item in state.government_tax_liabilities.values() if identifier in (None, item.individual_id))
        for item in islice(records, offset, offset + PAGE_SIZE):
            person = state.individuals[item.individual_id]
            rows.append(f"{item.individual_id} · assessed {item.assessed_paise}, collected {item.collected_paise}, "
                        f"outstanding {item.outstanding_paise} paise · payable account {person.tax_payable_account_id}")
    elif section == "External trade":
        rows.append("Foreign settlement position records. Positive change is payable; negative change is receivable.")
        records = (item for item in reversed(state.external_trade_records) if identifier in (None, item.event_id))
        for item in islice(records, offset, offset + PAGE_SIZE):
            rows.append(f"{item.month:%Y-%m} · {item.direction.value} · {item.event_id} · product {item.product_id}\n"
                        f"  {item.quantity_units} units at {item.external_unit_price_foreign_minor} "
                        f"{item.foreign_currency_code} minor units/unit · value {item.foreign_value_minor} minor units "
                        f"({item.foreign_minor_units_per_unit} minor units per {item.foreign_currency_code})\n"
                        f"  FX {item.exchange_rate_paise_per_foreign_unit_numerator}/"
                        f"{item.exchange_rate_paise_per_foreign_unit_denominator} paise per {item.foreign_currency_code} "
                        f"· {item.exchange_rate_source} · {item.exchange_rate_at.isoformat()}\n"
                        f"  Converted {item.converted_value_paise} paise · domestic price {item.domestic_unit_price_paise} "
                        f"paise/unit · rounding {item.rounding_method}, difference "
                        f"{item.rounding_difference_numerator}/{item.conversion_denominator} paise · settlement change "
                        f"{item.settlement_position_change_foreign_minor} foreign minor units")
    elif section == "Trade allocations":
        if identifier is None:
            raise ValueError("Enter a trade event UUID from the External trade section.")
        trade = next((item for item in state.external_trade_records if item.event_id == identifier), None)
        if trade is not None:
            rows.append(f"{trade.month:%Y-%m} · {trade.direction.value} · event {trade.event_id} · {trade.quantity_units} total units")
            rows.extend(f"Firm {firm_id} · {quantity} units"
                        for firm_id, quantity in islice(trade.firm_quantities, offset, offset + PAGE_SIZE))
    elif section == "Opening balances":
        records = (item for item in state.opening_balances if identifier in (None, item.account_id))
        for item in islice(records, offset, offset + PAGE_SIZE):
            rows.append(f"Account {item.account_id} · expected opening amount {item.amount_paise} paise · journal {item.transaction_id}")
    elif section in {"Journals", "Account journals"}:
        if section == "Account journals":
            if identifier is None or ledger.get_account(identifier) is None:
                raise ValueError("Enter an existing account UUID from the Accounts section.")
            records = ledger.posted_page(offset, PAGE_SIZE, account_id=identifier)
        elif identifier is None:
            records = ledger.posted_page(offset, 25)
        else:
            records = (ledger.get_transaction(identifier),)
        for tx in records:
            if tx is None or tx.status is not TransactionStatus.POSTED:
                continue
            rows.append(f"{tx.transaction_id} · {tx.effective_at.isoformat()} · {tx.description} · "
                        f"debits {tx.debits_paise}, credits {tx.credits_paise} paise")
            if identifier and section == "Journals":
                if tx.reversal_of:
                    rows.append(f"Reversal of {tx.reversal_of}")
                rows.extend(f"Reversed by {item.transaction_id}" for item in ledger.posted_page(0, 25, reversal_of=identifier))
                for entry in islice(tx.entries, offset, offset + 25):
                    rows.append(f"  {entry.side.value} {entry.account_id}: {entry.amount_paise} paise")
                for event in islice((e for e in state.events if e.transaction_id == identifier), 25):
                    rows.append(f"Event {event.event_id} · {event.event_type} · {event.entity_ids}")
    elif section == "Adaptation":
        records = (x for x in reversed(state.behaviour_parameter_updates)
                   if identifier is None or x.individual_id == identifier)
        for item in islice(records, offset, offset + 25):
            rows.append(f"{item.update_month:%Y-%m} · {item.individual_id} · "
                        f"{item.parameter_name}: {item.previous_value} → {item.new_value} units · {item.reason}\n"
                        f"  Rule {item.rule_version} · bounds {item.minimum_value}–{item.maximum_value} · prior month "
                        f"{item.observation_month:%Y-%m} · desired / affordable / fulfilled "
                        f"{item.desired_units} / {item.affordable_units} / {item.fulfilled_units} units · price {item.price_paise} paise")
    else:
        collections = {"Individuals": state.individuals, "Households": state.households, "Firms": state.firms}
        rows.extend(str(key) for key in islice(collections[section], offset, offset + 25))
    if len(rows) == 1 or (len(rows) == 2 and section in {"Wage tax", "External trade"}):
        rows.append("No matching records on this page.")
    return "\n".join(rows)


def _owners(state, account_id: UUID):
    for label, collection in (("individual", state.individuals), ("household", state.households), ("firm", state.firms),
                              ("bank", {state.bank.bank_id: state.bank} if state.bank else {}),
                              ("government", {state.government.government_id: state.government} if state.government else {})):
        for entity_id, entity in collection.items():
            if any(f.name.endswith("_account_id") and getattr(entity, f.name) == account_id for f in fields(entity)):
                yield f"Owner reference: {label} {entity_id}"
    for deposit in state.deposit_accounts.values():
        if deposit.depositor_asset_account_id == account_id:
            yield f"Depositor asset owner: {deposit.depositor.party_type.value} {deposit.depositor.party_id}"
        if deposit.bank_liability_account_id == account_id:
            yield f"Bank liability owner: {deposit.bank_id}"
