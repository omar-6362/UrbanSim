"""Typed minimal-economy entities and configurable synthetic parameters.

All monetary values are integer paise. Physical product quantities are
integer units, kept separate from their rupee valuation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import UUID


CONFIG_VERSION = "minimal-economy-v1"
SOFTWARE_VERSION = "0.1.0"


@dataclass(frozen=True, slots=True)
class SyntheticProvenance:
    seed: int
    config_version: str = CONFIG_VERSION
    source: str = "synthetic"


@dataclass(frozen=True, slots=True)
class EconomyConfig:
    """Configurable M2 baselines, not empirical estimates for Bengaluru."""

    seed: int = 2026
    population: int = 100
    firm_count: int = 10
    positions_per_firm: int = 5
    household_size: int = 4
    months: int = 12
    start_month: datetime = datetime.fromisoformat("2026-01-01T00:00:00+00:00")
    initial_individual_cash_paise: int = 500_000
    initial_firm_cash_paise: int = 100_000_000
    monthly_household_contribution_paise: int = 0
    wage_offer_paise: int = 200_000
    hours_per_month: int = 160
    labour_hours_per_unit: int = 20
    production_capacity_per_firm: int = 40
    product_price_paise: int = 25_000
    minimum_wage_paise: int = 150_000
    maximum_wage_paise: int = 250_000
    skill_categories: tuple[str, ...] = ("general", "service", "technical")
    productivity_levels_permille: tuple[int, ...] = (900, 1_000, 1_100)
    skill_preference_weight: int = 100
    productivity_score_weight: int = 1
    preference_units_min: int = 1
    preference_units_max: int = 5

    def __post_init__(self) -> None:
        for name in (
            "population", "firm_count", "positions_per_firm", "household_size", "months",
            "initial_individual_cash_paise", "initial_firm_cash_paise",
            "monthly_household_contribution_paise",
            "wage_offer_paise", "hours_per_month", "labour_hours_per_unit",
            "production_capacity_per_firm", "product_price_paise",
            "minimum_wage_paise", "maximum_wage_paise", "preference_units_min",
            "preference_units_max",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
            if value < 0:
                raise ValueError(f"{name} cannot be negative")
        if (self.population < 1 or self.firm_count < 1 or self.positions_per_firm < 1
                or self.household_size < 1 or self.months < 1):
            raise ValueError("population, firms, positions, household size, and months must be positive")
        if self.hours_per_month == 0 or self.labour_hours_per_unit == 0:
            raise ValueError("working hours and labour recipe coefficient must be positive")
        if self.product_price_paise < 1 or self.wage_offer_paise < 1:
            raise ValueError("product price and wage offer must be positive")
        if self.initial_individual_cash_paise < 1 or self.initial_firm_cash_paise < 1:
            raise ValueError("opening cash must be positive and equity-funded")
        if self.minimum_wage_paise > self.maximum_wage_paise:
            raise ValueError("minimum wage cannot exceed maximum wage")
        for name in ("skill_preference_weight", "productivity_score_weight"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if (not self.productivity_levels_permille
                or any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
                       for value in self.productivity_levels_permille)):
            raise ValueError("productivity_levels_permille must contain positive integers")
        if not self.skill_categories or len(set(self.skill_categories)) != len(self.skill_categories):
            raise ValueError("skill_categories must be non-empty and unique")
        if any(not item.strip() for item in self.skill_categories):
            raise ValueError("skill categories cannot be empty")
        if self.preference_units_max < self.preference_units_min:
            raise ValueError("preference_units_max must be >= preference_units_min")
        if self.start_month.tzinfo is None or self.start_month.utcoffset() is None:
            raise ValueError("start_month must be timezone-aware")
        if self.start_month.day != 1 or any((self.start_month.hour, self.start_month.minute,
                                              self.start_month.second, self.start_month.microsecond)):
            raise ValueError("start_month must be the first instant of a month")


@dataclass(frozen=True, slots=True)
class Product:
    product_id: UUID
    name: str
    unit: str
    price_paise: int
    provenance: SyntheticProvenance


class EmploymentStatus(Enum):
    UNEMPLOYED = "unemployed"
    EMPLOYED = "employed"


@dataclass(frozen=True, slots=True)
class Individual:
    individual_id: UUID
    skill_category: str
    productivity_permille: int
    reservation_wage_paise: int
    hours_available_per_month: int
    preferred_units_per_month: int
    cash_account_id: UUID
    wage_income_account_id: UUID
    consumption_expense_account_id: UUID
    household_contribution_expense_account_id: UUID
    status: EmploymentStatus
    provenance: SyntheticProvenance


@dataclass(frozen=True, slots=True)
class Household:
    household_id: UUID
    cash_account_id: UUID
    contribution_income_account_id: UUID
    shared_expense_account_id: UUID
    provenance: SyntheticProvenance


@dataclass(frozen=True, slots=True)
class HouseholdMembership:
    membership_id: UUID
    household_id: UUID
    individual_id: UUID
    joined_at: datetime
    left_at: datetime | None = None
    provenance: SyntheticProvenance | None = None

    def active_at(self, when: datetime) -> bool:
        return self.joined_at <= when and (self.left_at is None or when < self.left_at)


@dataclass(frozen=True, slots=True)
class HouseholdContribution:
    household_id: UUID
    individual_id: UUID
    month: datetime
    amount_paise: int
    provenance: SyntheticProvenance | None = None


@dataclass(frozen=True, slots=True)
class MemberExpenseShare:
    individual_id: UUID
    share_basis_points: int

    def __post_init__(self) -> None:
        if not isinstance(self.individual_id, UUID):
            raise TypeError("individual_id must be a UUID")
        if isinstance(self.share_basis_points, bool) or not isinstance(self.share_basis_points, int):
            raise TypeError("share_basis_points must be an integer")
        if not 0 <= self.share_basis_points <= 10_000:
            raise ValueError("share_basis_points must be between 0 and 10000")


@dataclass(frozen=True, slots=True)
class ExpenseSharingArrangement:
    arrangement_id: UUID
    household_id: UUID
    category: str
    member_shares: tuple[MemberExpenseShare, ...]
    provenance: SyntheticProvenance | None = None

    def __post_init__(self) -> None:
        if not self.category.strip():
            raise ValueError("expense category cannot be empty")
        if not self.member_shares:
            raise ValueError("expense arrangement requires explicit member shares")
        if len({share.individual_id for share in self.member_shares}) != len(self.member_shares):
            raise ValueError("expense arrangement cannot repeat a member")
        if sum(share.share_basis_points for share in self.member_shares) != 10_000:
            raise ValueError("member expense shares must sum to 10000 basis points")


@dataclass(frozen=True, slots=True)
class Firm:
    firm_id: UUID
    product_id: UUID
    capacity_units_per_month: int
    labour_hours_per_unit: int
    wage_offer_paise: int
    cash_account_id: UUID
    opening_equity_account_id: UUID
    wage_expense_account_id: UUID
    sales_income_account_id: UUID
    preferred_skills: tuple[str, ...]
    ownership_shares_basis_points: tuple[tuple[UUID, int], ...]
    provenance: SyntheticProvenance


@dataclass(frozen=True, slots=True)
class Vacancy:
    vacancy_id: UUID
    firm_id: UUID
    required_skill: str
    wage_offer_paise: int
    hours_per_month: int
    is_open: bool = True
    provenance: SyntheticProvenance | None = None


@dataclass(frozen=True, slots=True)
class Employment:
    employment_id: UUID
    individual_id: UUID
    firm_id: UUID
    vacancy_id: UUID
    wage_paise_per_month: int
    hours_per_month: int
    started_at: datetime
    ended_at: datetime | None = None
    provenance: SyntheticProvenance | None = None


@dataclass(frozen=True, slots=True)
class DemandRecord:
    individual_id: UUID
    product_id: UUID
    month: datetime
    desired_units: int
    affordable_units: int
    fulfilled_units: int = 0
    provenance: SyntheticProvenance | None = None


@dataclass(frozen=True, slots=True)
class DomainEventRecord:
    event_id: UUID
    event_type: str
    month: datetime
    entity_ids: tuple[UUID, ...]
    quantity_units: int = 0
    amount_paise: int = 0
    transaction_id: UUID | None = None
    provenance: SyntheticProvenance | None = None


@dataclass(frozen=True, slots=True)
class LaborApplication:
    individual_id: UUID
    vacancy_id: UUID
    accepted_offer: bool
    skill_match: bool
    productivity_score: int


@dataclass(slots=True)
class EconomyState:
    """One mutable aggregate, isolated behind StateCell during event writes."""

    individuals: dict[UUID, Individual] = field(default_factory=dict)
    households: dict[UUID, Household] = field(default_factory=dict)
    memberships: dict[UUID, HouseholdMembership] = field(default_factory=dict)
    contributions: list[HouseholdContribution] = field(default_factory=list)
    expense_arrangements: dict[UUID, ExpenseSharingArrangement] = field(default_factory=dict)
    firms: dict[UUID, Firm] = field(default_factory=dict)
    products: dict[UUID, Product] = field(default_factory=dict)
    vacancies: dict[UUID, Vacancy] = field(default_factory=dict)
    employments: dict[UUID, Employment] = field(default_factory=dict)
    inventory_units: dict[tuple[UUID, UUID], int] = field(default_factory=dict)
    demand: dict[UUID, DemandRecord] = field(default_factory=dict)
    events: list[DomainEventRecord] = field(default_factory=list)

    def active_employments(self) -> tuple[Employment, ...]:
        return tuple(item for item in self.employments.values() if item.ended_at is None)

    def active_memberships(self, month: datetime) -> tuple[HouseholdMembership, ...]:
        return tuple(item for item in self.memberships.values() if item.active_at(month))
