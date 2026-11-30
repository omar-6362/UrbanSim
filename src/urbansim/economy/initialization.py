"""Deterministic synthetic population, firms, accounts, and opening journal."""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping
from dataclasses import dataclass
from uuid import NAMESPACE_URL, UUID, uuid5

from urbansim.finance import Account, AccountCategory, EntrySide, JournalEntry, JournalTransaction, Ledger
from urbansim.simulation.scheduler import SubsystemRngs
from urbansim.economy.model import (
    CONFIG_VERSION,
    EconomyConfig,
    EconomyState,
    EmploymentStatus,
    Firm,
    Household,
    HouseholdMembership,
    Individual,
    Product,
    SyntheticProvenance,
    Vacancy,
)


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


def initialize_economy(config: EconomyConfig) -> InitialEconomy:
    """Create a seeded economy and post all starting cash as balanced equity."""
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
        accounts.extend((cash, equity, income, consumption, contribution))
        opening_entries.extend((
            JournalEntry(cash.account_id, EntrySide.DEBIT, config.initial_individual_cash_paise),
            JournalEntry(equity.account_id, EntrySide.CREDIT, config.initial_individual_cash_paise),
        ))
        state.individuals[person_id] = Individual(
            person_id, skill, productivity, reservation, config.hours_per_month,
            preference, cash.account_id, income.account_id, consumption.account_id,
            contribution.account_id, EmploymentStatus.UNEMPLOYED, provenance,
        )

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
    return InitialEconomy(
        state, ledger, namespace, opening,
        MappingProxyType(dict(rngs.getstate())),
        MappingProxyType({account.account_id: provenance for account in accounts}),
        provenance,
    )
