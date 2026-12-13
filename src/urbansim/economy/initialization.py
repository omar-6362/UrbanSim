"""Deterministic synthetic population, firms, accounts, and opening journal."""

from __future__ import annotations

from types import MappingProxyType
from typing import Callable, Mapping
from dataclasses import dataclass, replace
from uuid import NAMESPACE_URL, UUID, uuid5

from urbansim.finance import Account, AccountCategory, EntrySide, JournalEntry, JournalTransaction, Ledger
from urbansim.simulation.scheduler import SubsystemRngs
from urbansim.economy.model import (
    CONFIG_VERSION,
    ConsolidatedGovernment,
    DepositAccount,
    EconomyConfig,
    EconomyState,
    EmploymentStatus,
    ExternalSector,
    FinancialPartyReference,
    FinancialPartyType,
    Firm,
    Household,
    HouseholdMembership,
    Individual,
    OpeningBalanceRecord,
    RepresentativeBank,
    Product,
    SyntheticProvenance,
    Vacancy,
)
from urbansim.economy.accounting_contracts import validate_m3_financial_contracts
from urbansim.economy.banking import BankingConfig


@dataclass(frozen=True, slots=True)
class InitialEconomy:
    state: EconomyState
    ledger: Ledger
    run_namespace: UUID
    opening_transaction: JournalTransaction
    rng_states: Mapping[str, object]
    account_provenance: Mapping[UUID, SyntheticProvenance]
    parameter_provenance: SyntheticProvenance


def run_namespace(seed: int) -> UUID:
    return uuid5(NAMESPACE_URL, f"urbansim:minimal-economy:{seed}")


def stable_id(namespace: UUID, key: str) -> UUID:
    return uuid5(namespace, key)


def _account(namespace: UUID, owner_key: str, kind: str, name: str, category: AccountCategory) -> Account:
    return Account(stable_id(namespace, f"account:{owner_key}:{kind}"), name, category)


def initialize_economy(
    config: EconomyConfig,
    *,
    include_m3_foundation: bool = False,
    banking_config: BankingConfig | None = None,
    wage_tax_enabled: bool = False,
    report_phase: Callable[[str], None] | None = None,
) -> InitialEconomy:
    """Create the M2 economy, optionally with zero-balance M3 account structure.

    The optional foundation creates no opening money: its Ledger accounts have
    zero balances until later M3 increments supply configured, balanced
    opening journals. The default path preserves M2 initialization.
    """
    if not isinstance(include_m3_foundation, bool):
        raise TypeError("include_m3_foundation must be a bool")
    if not isinstance(wage_tax_enabled, bool):
        raise TypeError("wage_tax_enabled must be a bool")
    include_m3_foundation = include_m3_foundation or wage_tax_enabled
    if banking_config is not None and not isinstance(banking_config, BankingConfig):
        raise TypeError("banking_config must be a BankingConfig or None")
    include_m3_foundation = include_m3_foundation or banking_config is not None
    namespace = run_namespace(config.seed)
    provenance = SyntheticProvenance(config.seed, CONFIG_VERSION)
    rngs = SubsystemRngs(config.seed)
    rng = rngs.get("initial_population")
    state = EconomyState()
    accounts: list[Account] = []
    opening_entries: list[JournalEntry] = []

    product_id = stable_id(namespace, "product:staple")
    state.products[product_id] = Product(
        product_id, "Staple goods", "unit", config.product_price_paise, provenance
    )

    if report_phase:
        report_phase("Creating individuals")
    for index in range(config.population):
        person_id = stable_id(namespace, f"individual:{index:06d}")
        skill = config.skill_categories[index % len(config.skill_categories)]
        productivity = rng.choice(config.productivity_levels_permille)
        reservation = rng.randint(config.minimum_wage_paise, config.maximum_wage_paise)
        preference = rng.randint(config.preference_units_min, config.preference_units_max)
        owner = f"individual:{person_id}"
        cash = _account(namespace, owner, "cash", f"Individual {index} cash", AccountCategory.ASSET)
        equity = _account(namespace, owner, "opening-equity", f"Individual {index} opening equity", AccountCategory.EQUITY)
        income = _account(namespace, owner, "wage-income", f"Individual {index} wage income", AccountCategory.INCOME)
        consumption = _account(namespace, owner, "consumption", f"Individual {index} consumption", AccountCategory.EXPENSE)
        contribution = _account(namespace, owner, "household-contribution", f"Individual {index} household contributions", AccountCategory.EXPENSE)
        tax_payable = tax_expense = None
        if wage_tax_enabled:
            tax_payable = _account(namespace, owner, "tax-payable", f"Individual {index} wage tax payable", AccountCategory.LIABILITY)
            tax_expense = _account(namespace, owner, "tax-expense", f"Individual {index} wage tax expense", AccountCategory.EXPENSE)
        accounts.extend((cash, equity, income, consumption, contribution))
        if tax_payable is not None:
            accounts.extend((tax_payable, tax_expense))
        opening_entries.extend((
            JournalEntry(cash.account_id, EntrySide.DEBIT, config.initial_individual_cash_paise),
            JournalEntry(equity.account_id, EntrySide.CREDIT, config.initial_individual_cash_paise),
        ))
        state.individuals[person_id] = Individual(
            person_id, skill, productivity, reservation, config.hours_per_month,
            preference, cash.account_id, income.account_id, consumption.account_id,
            contribution.account_id, EmploymentStatus.UNEMPLOYED, provenance,
            tax_payable.account_id if tax_payable else None,
            tax_expense.account_id if tax_expense else None,
        )

    if report_phase:
        report_phase("Creating households and memberships")
    household_count = (config.population + config.household_size - 1) // config.household_size
    for household_index in range(household_count):
        household_id = stable_id(namespace, f"household:{household_index:06d}")
        owner = f"household:{household_id}"
        cash = _account(namespace, owner, "cash", f"Household {household_index} contributed cash", AccountCategory.ASSET)
        contributions = _account(namespace, owner, "contributions", f"Household {household_index} member contributions", AccountCategory.INCOME)
        shared_expenses = _account(namespace, owner, "shared-expenses", f"Household {household_index} shared expenses", AccountCategory.EXPENSE)
        accounts.extend((cash, contributions, shared_expenses))
        state.households[household_id] = Household(
            household_id, cash.account_id, contributions.account_id,
            shared_expenses.account_id, provenance,
        )
        first = household_index * config.household_size
        last = min(first + config.household_size, config.population)
        for person_index in range(first, last):
            person_id = stable_id(namespace, f"individual:{person_index:06d}")
            membership_id = stable_id(namespace, f"membership:{household_id}:{person_id}:initial")
            state.memberships[membership_id] = HouseholdMembership(
                membership_id, household_id, person_id, config.start_month,
                provenance=provenance,
            )

    if report_phase:
        report_phase("Creating firms and vacancies")
    for index in range(config.firm_count):
        firm_id = stable_id(namespace, f"firm:{index:06d}")
        owner = f"firm:{firm_id}"
        cash = _account(namespace, owner, "cash", f"Firm {index} cash", AccountCategory.ASSET)
        equity = _account(namespace, owner, "opening-equity", f"Firm {index} opening equity", AccountCategory.EQUITY)
        wages = _account(namespace, owner, "wages", f"Firm {index} wages expense", AccountCategory.EXPENSE)
        revenue = _account(namespace, owner, "sales", f"Firm {index} sales income", AccountCategory.INCOME)
        accounts.extend((cash, equity, wages, revenue))
        opening_entries.extend((
            JournalEntry(cash.account_id, EntrySide.DEBIT, config.initial_firm_cash_paise),
            JournalEntry(equity.account_id, EntrySide.CREDIT, config.initial_firm_cash_paise),
        ))
        preferred = (config.skill_categories[index % len(config.skill_categories)],)
        state.firms[firm_id] = Firm(
            firm_id, product_id, config.production_capacity_per_firm,
            config.labour_hours_per_unit, config.wage_offer_paise,
            cash.account_id, equity.account_id, wages.account_id, revenue.account_id,
            preferred, (), provenance,
        )
        for position in range(config.positions_per_firm):
            skill = config.skill_categories[position % len(config.skill_categories)]
            vacancy_id = stable_id(namespace, f"vacancy:{firm_id}:{position:04d}")
            state.vacancies[vacancy_id] = Vacancy(
                vacancy_id, firm_id, skill, config.wage_offer_paise,
                config.hours_per_month, provenance=provenance,
            )
        state.inventory_units[(firm_id, product_id)] = 0

    if include_m3_foundation:
        if report_phase:
            report_phase("Creating institutional accounts")
        for person_id, person in tuple(state.individuals.items()):
            debt_asset = _account(namespace, f"individual:{person_id}", "government-debt",
                                  f"Individual {person_id} government debt", AccountCategory.ASSET)
            interest_income = _account(namespace, f"individual:{person_id}", "government-debt-interest",
                                       f"Individual {person_id} government debt interest", AccountCategory.INCOME)
            accounts.extend((debt_asset, interest_income))
            state.individuals[person_id] = replace(person, government_debt_asset_account_id=debt_asset.account_id,
                                                   government_debt_interest_income_account_id=interest_income.account_id)
        for household_id, household in tuple(state.households.items()):
            transfer_income = _account(namespace, f"household:{household_id}", "government-transfers",
                                       f"Household {household_id} government transfer income",
                                       AccountCategory.INCOME)
            accounts.append(transfer_income)
            state.households[household_id] = replace(
                household, transfer_income_account_id=transfer_income.account_id,
                government_debt_asset_account_id=_account(namespace, f"household:{household_id}", "government-debt", f"Household {household_id} government debt", AccountCategory.ASSET).account_id,
                government_debt_interest_income_account_id=_account(namespace, f"household:{household_id}", "government-debt-interest", f"Household {household_id} government debt interest", AccountCategory.INCOME).account_id,
            )
            accounts.extend((Account(state.households[household_id].government_debt_asset_account_id,
                                     f"Household {household_id} government debt", AccountCategory.ASSET),
                             Account(state.households[household_id].government_debt_interest_income_account_id,
                                     f"Household {household_id} government debt interest", AccountCategory.INCOME)))
        for firm_id, firm in tuple(state.firms.items()):
            procurement_income = _account(namespace, f"firm:{firm_id}", "government-procurement",
                                          f"Firm {firm_id} government procurement income",
                                          AccountCategory.INCOME)
            accounts.append(procurement_income)
            state.firms[firm_id] = replace(
                firm, procurement_income_account_id=procurement_income.account_id,
                government_debt_asset_account_id=_account(namespace, f"firm:{firm_id}", "government-debt", f"Firm {firm_id} government debt", AccountCategory.ASSET).account_id,
                government_debt_interest_income_account_id=_account(namespace, f"firm:{firm_id}", "government-debt-interest", f"Firm {firm_id} government debt interest", AccountCategory.INCOME).account_id,
            )
            accounts.extend((Account(state.firms[firm_id].government_debt_asset_account_id,
                                     f"Firm {firm_id} government debt", AccountCategory.ASSET),
                             Account(state.firms[firm_id].government_debt_interest_income_account_id,
                                     f"Firm {firm_id} government debt interest", AccountCategory.INCOME)))
        bank_id = stable_id(namespace, "m3:representative-bank")
        bank_reserves = _account(namespace, "m3:bank", "reserves", "Bank reserves", AccountCategory.ASSET)
        bank_loans = _account(namespace, "m3:bank", "loans", "Bank loans", AccountCategory.ASSET)
        bank_equity = _account(namespace, "m3:bank", "equity", "Bank equity", AccountCategory.EQUITY)
        bank_accounts = [bank_reserves, bank_loans, bank_equity]
        bank_interest_receivable = bank_interest_income = None
        if banking_config is not None:
            bank_interest_receivable = _account(
                namespace, "m3:bank", "interest-receivable", "Bank interest receivable",
                AccountCategory.ASSET,
            )
            bank_interest_income = _account(
                namespace, "m3:bank", "interest-income", "Bank interest income",
                AccountCategory.INCOME,
            )
            bank_accounts.extend((bank_interest_receivable, bank_interest_income))
        accounts.extend(bank_accounts)
        bank_debt_asset = _account(namespace, "m3:bank", "government-debt", "Bank government debt", AccountCategory.ASSET)
        bank_debt_interest = _account(namespace, "m3:bank", "government-debt-interest", "Bank government debt interest", AccountCategory.INCOME)
        accounts.extend((bank_debt_asset, bank_debt_interest))
        state.bank = RepresentativeBank(
            bank_id, bank_reserves.account_id, bank_loans.account_id,
            bank_equity.account_id, provenance,
            bank_interest_receivable.account_id if bank_interest_receivable else None,
            bank_interest_income.account_id if bank_interest_income else None,
            bank_debt_asset.account_id, bank_debt_interest.account_id,
        )

        if banking_config is not None:
            for firm_id, firm in tuple(state.firms.items()):
                owner = f"m3:firm:{firm_id}:banking"
                loan_liability = _account(namespace, owner, "loan-liability",
                                          f"Firm {firm_id} bank loan liability",
                                          AccountCategory.LIABILITY)
                interest_payable = _account(namespace, owner, "interest-payable",
                                             f"Firm {firm_id} interest payable",
                                             AccountCategory.LIABILITY)
                interest_expense = _account(namespace, owner, "interest-expense",
                                            f"Firm {firm_id} interest expense",
                                            AccountCategory.EXPENSE)
                accounts.extend((loan_liability, interest_payable, interest_expense))
                state.firms[firm_id] = replace(
                    firm,
                    loan_liability_account_id=loan_liability.account_id,
                    interest_payable_account_id=interest_payable.account_id,
                    interest_expense_account_id=interest_expense.account_id,
                )

        def add_deposit(holder_type: FinancialPartyType, holder_id: UUID, key: str) -> UUID:
            deposit_id = stable_id(namespace, f"m3:deposit:{key}")
            asset = _account(namespace, f"m3:deposit:{key}", "asset", f"{key} bank deposit",
                             AccountCategory.ASSET)
            liability = _account(namespace, f"m3:deposit:{key}", "liability",
                                 f"Bank deposit liability for {key}", AccountCategory.LIABILITY)
            accounts.extend((asset, liability))
            state.deposit_accounts[deposit_id] = DepositAccount(
                deposit_id, bank_id,
                FinancialPartyReference(holder_type, holder_id),
                asset.account_id, liability.account_id, provenance,
            )
            return deposit_id

        for individual in state.individuals.values():
            add_deposit(FinancialPartyType.INDIVIDUAL, individual.individual_id,
                        f"individual:{individual.individual_id}")
        for household in state.households.values():
            add_deposit(FinancialPartyType.HOUSEHOLD, household.household_id,
                        f"household:{household.household_id}")
        for firm in state.firms.values():
            add_deposit(FinancialPartyType.FIRM, firm.firm_id, f"firm:{firm.firm_id}")

        government_id = stable_id(namespace, "m3:consolidated-government")
        treasury_deposit_id = add_deposit(
            FinancialPartyType.GOVERNMENT, government_id, f"government:{government_id}"
        )
        government_owner = f"m3:government:{government_id}"
        tax_income = _account(namespace, government_owner, "wage-tax", "Government wage-tax income",
                              AccountCategory.INCOME)
        purchases = _account(namespace, government_owner, "purchases", "Government purchases",
                             AccountCategory.EXPENSE)
        transfers = _account(namespace, government_owner, "transfers", "Government transfers",
                             AccountCategory.EXPENSE)
        debt = _account(namespace, government_owner, "debt", "Government debt", AccountCategory.LIABILITY)
        interest = _account(namespace, government_owner, "interest", "Government interest expense",
                            AccountCategory.EXPENSE)
        gov_cash = _account(namespace, government_owner, "cash", "Government operational cash",
                            AccountCategory.ASSET)
        tax_receivable = _account(namespace, government_owner, "tax-receivable",
                                  "Government wage-tax receivable", AccountCategory.ASSET)
        accounts.extend((tax_income, purchases, transfers, debt, interest, gov_cash, tax_receivable))
        state.government = ConsolidatedGovernment(
            government_id, treasury_deposit_id, tax_income.account_id,
            purchases.account_id, transfers.account_id, debt.account_id,
            interest.account_id, provenance, gov_cash.account_id, tax_receivable.account_id,
        )
        state.external_sector = ExternalSector(
            stable_id(namespace, "m3:aggregate-external-sector"), provenance
        )

    if report_phase:
        report_phase("Posting and validating opening balances")
    ledger = Ledger(accounts)
    opening = JournalTransaction(
        stable_id(namespace, "opening-transaction"),
        "Synthetic opening cash funded by entity opening equity",
        tuple(opening_entries),
        config.start_month,
    )
    ledger.stage(opening)
    ledger.post(opening.transaction_id)
    ledger.assert_invariants()
    if banking_config is not None and banking_config.initial_reserves_paise:
        if banking_config.reserve_opening_source != "bank_equity":
            raise ValueError("reserve opening counterpart must be explicitly configured as bank_equity")
        assert state.bank is not None
        reserve_opening = JournalTransaction(
            stable_id(namespace, "m3:bank-reserve-opening"),
            "Configured bank reserves funded by bank equity",
            (
                JournalEntry(state.bank.reserve_asset_account_id, EntrySide.DEBIT,
                             banking_config.initial_reserves_paise),
                JournalEntry(state.bank.equity_account_id, EntrySide.CREDIT,
                             banking_config.initial_reserves_paise),
            ),
            config.start_month,
        )
        ledger.stage(reserve_opening)
        ledger.post(reserve_opening.transaction_id)
        state.opening_balances.extend((
            OpeningBalanceRecord(reserve_opening.transaction_id,
                                 state.bank.reserve_asset_account_id,
                                 banking_config.initial_reserves_paise),
            OpeningBalanceRecord(reserve_opening.transaction_id,
                                 state.bank.equity_account_id,
                                 banking_config.initial_reserves_paise),
        ))
    if include_m3_foundation:
        if report_phase:
            report_phase("Validating institutional accounts")
        validate_m3_financial_contracts(state, ledger)
    return InitialEconomy(
        state, ledger, namespace, opening,
        MappingProxyType(dict(rngs.getstate())),
        MappingProxyType({account.account_id: provenance for account in accounts}),
        provenance,
    )
