"""Typed minimal-economy entities and configurable synthetic parameters.

All monetary values are integer paise. Physical product quantities are
integer units, kept separate from their rupee valuation.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, fields
from datetime import datetime
from enum import Enum
from uuid import UUID


CONFIG_VERSION = "minimal-economy-v1"
SOFTWARE_VERSION = "0.1.0"


@dataclass(frozen=True, slots=True)
class DynamicPriceConfig:
    adjustment_basis_points: int
    supply_epsilon_units: int
    minimum_price_paise: int
    maximum_price_paise: int
    base_month: datetime
    rounding: str = "half_even"

    def __post_init__(self) -> None:
        for name in ("adjustment_basis_points", "supply_epsilon_units", "minimum_price_paise", "maximum_price_paise"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.supply_epsilon_units < 1 or self.minimum_price_paise < 1 or self.maximum_price_paise < self.minimum_price_paise:
            raise ValueError("epsilon and price bounds must be positive and ordered")
        if self.rounding not in {"half_even", "half_up"}:
            raise ValueError("rounding must be half_even or half_up")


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
    dynamic_price_config: DynamicPriceConfig | None = None
    minimum_wage_paise: int = 150_000
    maximum_wage_paise: int = 250_000
    skill_categories: tuple[str, ...] = ("general", "service", "technical")
    productivity_levels_permille: tuple[int, ...] = (900, 1_000, 1_100)
    skill_preference_weight: int = 100
    productivity_score_weight: int = 1
    preference_units_min: int = 1
    preference_units_max: int = 5
    adaptive_behavior_enabled: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.adaptive_behavior_enabled, bool):
            raise TypeError("adaptive_behavior_enabled must be a bool")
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
        if self.dynamic_price_config is not None:
            if not isinstance(self.dynamic_price_config, DynamicPriceConfig):
                raise TypeError("dynamic_price_config must be DynamicPriceConfig or None")
            pricing = self.dynamic_price_config
            if not pricing.minimum_price_paise <= self.product_price_paise <= pricing.maximum_price_paise:
                raise ValueError("initial price must lie within configured price bounds")
            if pricing.base_month != self.start_month:
                raise ValueError("base_month must equal start_month; initial price is the real-price reference")


@dataclass(frozen=True, slots=True)
class Product:
    product_id: UUID
    name: str
    unit: str
    price_paise: int
    provenance: SyntheticProvenance


@dataclass(frozen=True, slots=True)
class PriceObservation:
    month: datetime
    product_id: UUID
    nominal_price_paise: int
    demand_units: int
    supply_units: int
    real_price_basis_points: int

    def __post_init__(self) -> None:
        if not isinstance(self.month, datetime) or not isinstance(self.product_id, UUID):
            raise TypeError("price observation needs a month and product identifier")
        for name in ("nominal_price_paise", "demand_units", "supply_units", "real_price_basis_points"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


class EmploymentStatus(Enum):
    UNEMPLOYED = "unemployed"
    EMPLOYED = "employed"


class FinancialPartyType(Enum):
    """M3 parties that may own or owe a Ledger account."""

    INDIVIDUAL = "individual"
    HOUSEHOLD = "household"
    FIRM = "firm"
    BANK = "bank"
    GOVERNMENT = "government"
    EXTERNAL_SECTOR = "external_sector"


@dataclass(frozen=True, slots=True)
class FinancialPartyReference:
    """Stable reference to a financial party; never embeds a mutable entity."""

    party_type: FinancialPartyType
    party_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.party_type, FinancialPartyType):
            raise TypeError("party_type must be a FinancialPartyType")
        if not isinstance(self.party_id, UUID):
            raise TypeError("party_id must be a UUID")


@dataclass(frozen=True, slots=True)
class RepresentativeBank:
    """One M3 commercial bank and its balance-sheet account references."""

    bank_id: UUID
    reserve_asset_account_id: UUID
    loan_asset_account_id: UUID
    equity_account_id: UUID
    provenance: SyntheticProvenance | None = None
    interest_receivable_account_id: UUID | None = None
    interest_income_account_id: UUID | None = None
    government_debt_asset_account_id: UUID | None = None
    government_debt_interest_income_account_id: UUID | None = None

    def __post_init__(self) -> None:
        account_ids = (
            self.reserve_asset_account_id,
            self.loan_asset_account_id,
            self.equity_account_id,
        )
        if not isinstance(self.bank_id, UUID) or any(not isinstance(item, UUID) for item in account_ids):
            raise TypeError("bank and account identifiers must be UUIDs")
        if len(set(account_ids)) != len(account_ids):
            raise ValueError("bank balance-sheet accounts must be distinct")
        if (self.interest_receivable_account_id is None) != (self.interest_income_account_id is None):
            raise ValueError("bank interest accounts must be configured together")
        if self.interest_receivable_account_id is not None:
            if not isinstance(self.interest_receivable_account_id, UUID) or not isinstance(
                self.interest_income_account_id, UUID
            ):
                raise TypeError("bank interest account identifiers must be UUIDs")
            if self.interest_receivable_account_id in account_ids or self.interest_income_account_id in account_ids:
                raise ValueError("bank interest accounts must be distinct from balance-sheet accounts")
            if self.interest_receivable_account_id == self.interest_income_account_id:
                raise ValueError("bank interest receivable and income accounts must be distinct")


@dataclass(frozen=True, slots=True)
class DepositAccount:
    """Links a depositor asset account to its matching bank liability account.

    This is separate from M2 cash. It records a relationship, not a balance or
    an automatic conversion between cash and deposits. Any future conversion
    must be an explicit balanced Ledger transaction inside the event
    transaction boundary; the required bank-side counterpart must be defined
    by that increment rather than inferred from this relationship. Its asset
    and liability accounts are opposite records of one claim, not two separate
    additions to money totals.
    """

    deposit_id: UUID
    bank_id: UUID
    depositor: FinancialPartyReference
    depositor_asset_account_id: UUID
    bank_liability_account_id: UUID
    provenance: SyntheticProvenance | None = None

    def __post_init__(self) -> None:
        identifiers = (
            self.deposit_id, self.bank_id, self.depositor_asset_account_id,
            self.bank_liability_account_id,
        )
        if any(not isinstance(item, UUID) for item in identifiers):
            raise TypeError("deposit identifiers and account references must be UUIDs")
        if not isinstance(self.depositor, FinancialPartyReference):
            raise TypeError("depositor must be a FinancialPartyReference")
        if self.depositor.party_type not in {
            FinancialPartyType.INDIVIDUAL,
            FinancialPartyType.HOUSEHOLD,
            FinancialPartyType.FIRM,
            FinancialPartyType.GOVERNMENT,
        }:
            raise ValueError("M3 deposit holders must be domestic agents or government")
        if self.depositor_asset_account_id == self.bank_liability_account_id:
            raise ValueError("depositor asset and bank liability must be separate accounts")


@dataclass(frozen=True, slots=True)
class ConsolidatedGovernment:
    """Government account references; balances remain derived from the Ledger."""

    government_id: UUID
    treasury_deposit_id: UUID
    wage_tax_income_account_id: UUID
    purchases_expense_account_id: UUID
    transfers_expense_account_id: UUID
    debt_liability_account_id: UUID
    interest_expense_account_id: UUID
    provenance: SyntheticProvenance | None = None
    cash_account_id: UUID | None = None
    tax_receivable_account_id: UUID | None = None

    def __post_init__(self) -> None:
        identifiers = (
            self.government_id, self.treasury_deposit_id,
            self.wage_tax_income_account_id, self.purchases_expense_account_id,
            self.transfers_expense_account_id, self.debt_liability_account_id,
            self.interest_expense_account_id,
        )
        if any(not isinstance(item, UUID) for item in identifiers):
            raise TypeError("government and account identifiers must be UUIDs")
        if len(set(identifiers[2:])) != len(identifiers[2:]):
            raise ValueError("government income, expense, and debt accounts must be distinct")


@dataclass(frozen=True, slots=True)
class GovernmentDebtHolding:
    """Links a holder's debt asset to the government's matching liability.

    The amount is intentionally omitted: both sides are read from the Ledger.
    """

    holding_id: UUID
    government_id: UUID
    holder: FinancialPartyReference
    holder_asset_account_id: UUID
    government_liability_account_id: UUID
    provenance: SyntheticProvenance | None = None
    debt_repaid_paise: int = 0
    principal_issued_paise: int = 0

    def __post_init__(self) -> None:
        identifiers = (
            self.holding_id, self.government_id, self.holder_asset_account_id,
            self.government_liability_account_id,
        )
        if any(not isinstance(item, UUID) for item in identifiers):
            raise TypeError("debt holding identifiers and account references must be UUIDs")
        if not isinstance(self.holder, FinancialPartyReference):
            raise TypeError("holder must be a FinancialPartyReference")
        if self.holder.party_type not in {
            FinancialPartyType.INDIVIDUAL,
            FinancialPartyType.HOUSEHOLD,
            FinancialPartyType.FIRM,
            FinancialPartyType.BANK,
        }:
            raise ValueError("government debt holders must be domestic agents or the bank")
        if self.holder_asset_account_id == self.government_liability_account_id:
            raise ValueError("debt asset and government liability must be separate accounts")
        for name in ("debt_repaid_paise", "principal_issued_paise"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be integer paise")
            if value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.debt_repaid_paise > self.principal_issued_paise:
            raise ValueError("repaid principal cannot exceed issued principal")

    @property
    def principal_outstanding_paise(self) -> int:
        return self.principal_issued_paise - self.debt_repaid_paise


@dataclass(frozen=True, slots=True)
class GovernmentTaxLiability:
    individual_id: UUID
    assessed_paise: int
    collected_paise: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.individual_id, UUID):
            raise TypeError("individual_id must be a UUID")
        for name in ("assessed_paise", "collected_paise"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be integer paise")
            if value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.collected_paise > self.assessed_paise:
            raise ValueError("collected tax cannot exceed assessed tax")

    @property
    def outstanding_paise(self) -> int:
        return self.assessed_paise - self.collected_paise


@dataclass(frozen=True, slots=True)
class GovernmentMonthlyActual:
    month: datetime
    tax_assessed_paise: int = 0
    tax_collected_paise: int = 0
    purchases_paise: int = 0
    transfers_paise: int = 0
    borrowing_paise: int = 0
    principal_repaid_paise: int = 0
    interest_paid_paise: int = 0
    fiscal_balance_paise: int = 0
    opening_debt_paise: int = 0
    closing_debt_paise: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.month, datetime):
            raise TypeError("government actual month must be a datetime")
        for name in (
            "tax_assessed_paise", "tax_collected_paise", "purchases_paise",
            "transfers_paise", "borrowing_paise", "principal_repaid_paise",
            "interest_paid_paise", "opening_debt_paise", "closing_debt_paise",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be integer paise")
            if value < 0:
                raise ValueError(f"{name} cannot be negative")
        if isinstance(self.fiscal_balance_paise, bool) or not isinstance(self.fiscal_balance_paise, int):
            raise TypeError("fiscal_balance_paise must be integer paise")

    @property
    def tax_revenue_paise(self) -> int:
        """Tax revenue is recognized at wage assessment; collection settles receivables."""
        return self.tax_assessed_paise


@dataclass(frozen=True, slots=True)
class GovernmentConfig:
    wage_tax_rate_basis_points: int = 0
    annual_budget_paise: int = 0
    monthly_procurement_paise: int = 0
    procurement_firm_ids: tuple[UUID, ...] = ()
    monthly_transfer_per_household_paise: int = 0
    borrowing_limit_paise: int = 0
    annual_debt_interest_basis_points: int = 0
    monthly_principal_repayment_paise: int = 0

    def __post_init__(self) -> None:
        for name in ("wage_tax_rate_basis_points", "annual_budget_paise",
                     "monthly_procurement_paise", "monthly_transfer_per_household_paise",
                     "borrowing_limit_paise", "annual_debt_interest_basis_points",
                     "monthly_principal_repayment_paise"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.wage_tax_rate_basis_points > 10_000:
            raise ValueError("wage tax rate cannot exceed 10000 basis points")
        object.__setattr__(self, "procurement_firm_ids", tuple(self.procurement_firm_ids))
        if any(not isinstance(item, UUID) for item in self.procurement_firm_ids):
            raise TypeError("procurement firm IDs must be UUIDs")
        if len(set(self.procurement_firm_ids)) != len(self.procurement_firm_ids):
            raise ValueError("procurement firm IDs must be unique")
        if self.monthly_procurement_paise and not self.procurement_firm_ids:
            raise ValueError("monthly procurement requires at least one configured firm")


@dataclass(frozen=True, slots=True)
class ExternalSector:
    """The single aggregate external counterparty used by later trade records."""

    external_sector_id: UUID
    provenance: SyntheticProvenance | None = None
    account_ids: tuple[UUID, ...] = ()
    settlement_currency_code: str | None = None
    settlement_position_foreign_minor: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.external_sector_id, UUID):
            raise TypeError("external_sector_id must be a UUID")
        object.__setattr__(self, "account_ids", tuple(self.account_ids))
        if any(not isinstance(account_id, UUID) for account_id in self.account_ids):
            raise TypeError("external-sector account_ids must contain UUID values")
        if len(set(self.account_ids)) != len(self.account_ids):
            raise ValueError("external-sector account_ids must be unique")
        if self.settlement_currency_code is not None and (
            not isinstance(self.settlement_currency_code, str)
            or len(self.settlement_currency_code) != 3
            or not self.settlement_currency_code.isalpha()
            or self.settlement_currency_code.upper() != self.settlement_currency_code
        ):
            raise ValueError("settlement_currency_code must be None or an uppercase currency code")
        if (isinstance(self.settlement_position_foreign_minor, bool)
                or not isinstance(self.settlement_position_foreign_minor, int)):
            raise TypeError("settlement position must be integer foreign minor units")
        if self.settlement_position_foreign_minor and self.settlement_currency_code is None:
            raise ValueError("a non-zero settlement position requires a currency code")


@dataclass(frozen=True, slots=True)
class ExternalTradeConfig:
    """Configured one-currency trade terms; no foreign balance is initialized.

    The exchange rate is INR paise per one whole foreign currency unit. Trade
    prices are quoted in foreign minor units per physical product unit.
    Monthly supply and demand are quantity caps, not market-clearing targets.
    """

    foreign_currency_code: str
    foreign_minor_units_per_unit: int
    exchange_rate_paise_per_foreign_unit_numerator: int
    exchange_rate_paise_per_foreign_unit_denominator: int
    exchange_rate_source: str
    exchange_rate_at: datetime
    import_price_foreign_minor: int
    export_price_foreign_minor: int
    import_supply_units_per_month: int
    export_demand_units_per_month: int
    rounding_method: str = "half_even"

    def __post_init__(self) -> None:
        if (not isinstance(self.foreign_currency_code, str)
                or len(self.foreign_currency_code) != 3
                or not self.foreign_currency_code.isalpha()
                or self.foreign_currency_code.upper() != self.foreign_currency_code):
            raise ValueError("foreign_currency_code must be a three-letter uppercase code")
        if not isinstance(self.exchange_rate_source, str) or not self.exchange_rate_source.strip():
            raise ValueError("exchange_rate_source must be non-empty")
        if (not isinstance(self.exchange_rate_at, datetime) or self.exchange_rate_at.tzinfo is None
                or self.exchange_rate_at.utcoffset() is None):
            raise ValueError("exchange_rate_at must be timezone-aware")
        for name in (
            "foreign_minor_units_per_unit", "exchange_rate_paise_per_foreign_unit_numerator",
            "exchange_rate_paise_per_foreign_unit_denominator", "import_price_foreign_minor",
            "export_price_foreign_minor", "import_supply_units_per_month",
            "export_demand_units_per_month",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if (self.foreign_minor_units_per_unit < 1
                or self.exchange_rate_paise_per_foreign_unit_numerator < 1
                or self.exchange_rate_paise_per_foreign_unit_denominator < 1):
            raise ValueError("currency precision and exchange rate must be positive")
        if self.import_supply_units_per_month and self.import_price_foreign_minor < 1:
            raise ValueError("configured imports require a positive foreign unit price")
        if self.export_demand_units_per_month and self.export_price_foreign_minor < 1:
            raise ValueError("configured exports require a positive foreign unit price")
        if self.rounding_method != "half_even":
            raise ValueError("rounding_method must be 'half_even'")


class ExternalTradeDirection(Enum):
    IMPORT = "import"
    EXPORT = "export"


class ShockKind(Enum):
    DEMAND = "demand"
    SUPPLY = "supply"
    FINANCIAL = "financial"


@dataclass(frozen=True, slots=True)
class ShockConfig:
    shock_id: UUID
    kind: ShockKind
    magnitude_basis_points: int
    start_month: datetime
    duration_months: int
    target_ids: tuple[UUID, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.shock_id, UUID) or not isinstance(self.kind, ShockKind):
            raise TypeError("shock_id and kind are required")
        if (isinstance(self.magnitude_basis_points, bool)
                or not isinstance(self.magnitude_basis_points, int)
                or not -10_000 <= self.magnitude_basis_points <= 100_000):
            raise ValueError("shock magnitude must be between -10000 and 100000 basis points")
        if self.kind in (ShockKind.SUPPLY, ShockKind.FINANCIAL) and self.magnitude_basis_points > 0:
            raise ValueError("supply and financial shocks may only reduce availability")
        if (not isinstance(self.start_month, datetime) or self.start_month.tzinfo is None
                or self.start_month.utcoffset() is None or self.start_month.day != 1
                or any((self.start_month.hour, self.start_month.minute, self.start_month.second,
                        self.start_month.microsecond))):
            raise ValueError("start_month must be the timezone-aware first instant of a month")
        if isinstance(self.duration_months, bool) or not isinstance(self.duration_months, int) or self.duration_months < 1:
            raise ValueError("duration_months must be a positive integer")
        object.__setattr__(self, "target_ids", tuple(self.target_ids))
        if any(not isinstance(item, UUID) for item in self.target_ids):
            raise TypeError("shock targets must be UUID values")
        if len(set(self.target_ids)) != len(self.target_ids):
            raise ValueError("shock targets must be unique")


@dataclass(frozen=True, slots=True)
class ShockApplicationRecord:
    shock_id: UUID
    kind: ShockKind
    month: datetime
    magnitude_basis_points: int
    target_ids: tuple[UUID, ...]
    affected_entity_count: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_ids", tuple(self.target_ids))
        if (not isinstance(self.shock_id, UUID) or not isinstance(self.kind, ShockKind)
                or not isinstance(self.month, datetime)):
            raise TypeError("shock application identifiers and month are invalid")
        if self.affected_entity_count < 0:
            raise ValueError("affected_entity_count cannot be negative")


@dataclass(frozen=True, slots=True)
class ExternalTradeRecord:
    """Auditable foreign-side value and physical movement, outside the Ledger.

    Positive settlement change means a foreign-currency payable (an import);
    negative means a receivable (an export). It is a position record only and
    never creates a domestic cash movement.
    """

    event_id: UUID
    month: datetime
    direction: ExternalTradeDirection
    product_id: UUID
    domestic_unit_price_paise: int
    quantity_units: int
    firm_quantities: tuple[tuple[UUID, int], ...]
    foreign_currency_code: str
    foreign_minor_units_per_unit: int
    external_unit_price_foreign_minor: int
    foreign_value_minor: int
    exchange_rate_paise_per_foreign_unit_numerator: int
    exchange_rate_paise_per_foreign_unit_denominator: int
    exchange_rate_source: str
    exchange_rate_at: datetime
    converted_value_paise: int
    rounding_difference_numerator: int
    conversion_denominator: int
    rounding_method: str = "half_even"

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, UUID) or not isinstance(self.product_id, UUID):
            raise TypeError("trade event and product identifiers must be UUIDs")
        if not isinstance(self.month, datetime) or not isinstance(self.direction, ExternalTradeDirection):
            raise TypeError("trade month and direction are invalid")
        object.__setattr__(self, "firm_quantities", tuple(self.firm_quantities))
        if any(not isinstance(firm_id, UUID) or isinstance(quantity, bool)
               or not isinstance(quantity, int) or quantity <= 0
               for firm_id, quantity in self.firm_quantities):
            raise ValueError("firm trade allocations must contain UUIDs and positive quantities")
        if len({firm_id for firm_id, _ in self.firm_quantities}) != len(self.firm_quantities):
            raise ValueError("firm trade allocations must be unique")
        if sum(quantity for _, quantity in self.firm_quantities) != self.quantity_units:
            raise ValueError("firm allocations must equal trade quantity")
        if (isinstance(self.quantity_units, bool) or not isinstance(self.quantity_units, int)
                or self.quantity_units <= 0):
            raise ValueError("trade quantity must be positive integer units")
        if (isinstance(self.month, datetime) and (self.month.tzinfo is None or self.month.utcoffset() is None)):
            raise ValueError("trade month must be timezone-aware")
        if (not isinstance(self.exchange_rate_at, datetime) or self.exchange_rate_at.tzinfo is None
                or self.exchange_rate_at.utcoffset() is None):
            raise ValueError("exchange_rate_at must be timezone-aware")
        if (self.exchange_rate_at.year, self.exchange_rate_at.month) > (self.month.year, self.month.month):
            raise ValueError("exchange-rate timestamp cannot be later than the trade month")
        for name in ("domestic_unit_price_paise", "foreign_minor_units_per_unit",
                     "external_unit_price_foreign_minor",
                     "foreign_value_minor", "exchange_rate_paise_per_foreign_unit_numerator",
                     "exchange_rate_paise_per_foreign_unit_denominator", "converted_value_paise",
                     "conversion_denominator"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if (self.domestic_unit_price_paise < 1 or self.foreign_minor_units_per_unit < 1
                or self.exchange_rate_paise_per_foreign_unit_numerator < 1
                or self.exchange_rate_paise_per_foreign_unit_denominator < 1):
            raise ValueError("currency precision and exchange-rate denominator must be positive")
        if (not isinstance(self.foreign_currency_code, str)
                or len(self.foreign_currency_code) != 3
                or not self.foreign_currency_code.isalpha()
                or self.foreign_currency_code.upper() != self.foreign_currency_code):
            raise ValueError("foreign_currency_code must be a three-letter uppercase code")
        if not isinstance(self.exchange_rate_source, str) or not self.exchange_rate_source.strip():
            raise ValueError("exchange_rate_source must be non-empty")
        if (isinstance(self.rounding_difference_numerator, bool)
                or not isinstance(self.rounding_difference_numerator, int)):
            raise TypeError("rounding difference numerator must be an integer")
        if self.foreign_value_minor != self.quantity_units * self.external_unit_price_foreign_minor:
            raise ValueError("foreign trade value does not match quantity and unit price")
        expected_denominator = (self.foreign_minor_units_per_unit
                                * self.exchange_rate_paise_per_foreign_unit_denominator)
        exact_numerator = (self.foreign_value_minor
                           * self.exchange_rate_paise_per_foreign_unit_numerator)
        if self.conversion_denominator != expected_denominator:
            raise ValueError("conversion denominator does not match recorded currency precision and rate")
        if self.rounding_difference_numerator != (
            self.converted_value_paise * expected_denominator - exact_numerator
        ):
            raise ValueError("recorded FX rounding difference is inconsistent")
        if self.rounding_method != "half_even":
            raise ValueError("rounding_method must be 'half_even'")

    @property
    def settlement_position_change_foreign_minor(self) -> int:
        sign = 1 if self.direction is ExternalTradeDirection.IMPORT else -1
        return sign * self.foreign_value_minor


@dataclass(frozen=True, slots=True)
class OpeningBalanceRecord:
    """Expected normal-side opening balance linked to a posted journal.

    It is a reconciliation reference, not a second balance store. Signed values
    allow contra-normal opening balances; financial amounts are always paise.
    """

    transaction_id: UUID
    account_id: UUID
    amount_paise: int

    def __post_init__(self) -> None:
        if not isinstance(self.transaction_id, UUID) or not isinstance(self.account_id, UUID):
            raise TypeError("opening transaction and account identifiers must be UUIDs")
        if isinstance(self.amount_paise, bool) or not isinstance(self.amount_paise, int):
            raise TypeError("opening balance must be an integer number of paise")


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
    tax_payable_account_id: UUID | None = None
    tax_expense_account_id: UUID | None = None
    government_debt_asset_account_id: UUID | None = None
    government_debt_interest_income_account_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class Household:
    household_id: UUID
    cash_account_id: UUID
    contribution_income_account_id: UUID
    shared_expense_account_id: UUID
    provenance: SyntheticProvenance
    transfer_income_account_id: UUID | None = None
    government_debt_asset_account_id: UUID | None = None
    government_debt_interest_income_account_id: UUID | None = None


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
    loan_liability_account_id: UUID | None = None
    interest_payable_account_id: UUID | None = None
    interest_expense_account_id: UUID | None = None
    procurement_income_account_id: UUID | None = None
    government_debt_asset_account_id: UUID | None = None
    government_debt_interest_income_account_id: UUID | None = None

    def __post_init__(self) -> None:
        ids = (self.loan_liability_account_id, self.interest_payable_account_id,
               self.interest_expense_account_id)
        if any(item is None for item in ids) and any(item is not None for item in ids):
            raise ValueError("firm banking accounts must be configured together")
        if any(item is not None and not isinstance(item, UUID) for item in ids):
            raise TypeError("firm banking account identifiers must be UUIDs")


class LoanStatus(Enum):
    ACTIVE = "active"
    DEFAULTED = "defaulted"
    PAID = "paid"
    RECOVERED = "recovered"


@dataclass(frozen=True, slots=True)
class LoanInstallment:
    due_at: datetime
    principal_paise: int

    def __post_init__(self) -> None:
        if not isinstance(self.due_at, datetime) or self.due_at.tzinfo is None or self.due_at.utcoffset() is None:
            raise ValueError("installment due_at must be timezone-aware")
        if isinstance(self.principal_paise, bool) or not isinstance(self.principal_paise, int):
            raise TypeError("installment principal must be integer paise")
        if self.principal_paise < 0:
            raise ValueError("installment principal cannot be negative")


@dataclass(frozen=True, slots=True)
class LoanContract:
    """Firm loan terms and balances reconciled to aggregate Ledger accounts."""

    loan_id: UUID
    firm_id: UUID
    original_principal_paise: int
    principal_outstanding_paise: int
    principal_arrears_paise: int
    accrued_interest_paise: int
    interest_arrears_paise: int
    annual_interest_rate_basis_points: int
    day_count_basis: int
    installments: tuple[LoanInstallment, ...]
    next_installment_index: int
    originated_at: datetime
    last_accrued_at: datetime
    missed_installments: int = 0
    status: LoanStatus = LoanStatus.ACTIVE
    principal_paid_paise: int = 0
    interest_paid_paise: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.loan_id, UUID) or not isinstance(self.firm_id, UUID):
            raise TypeError("loan and firm identifiers must be UUIDs")
        for name in ("original_principal_paise", "principal_outstanding_paise",
                     "principal_arrears_paise", "accrued_interest_paise",
                     "interest_arrears_paise", "annual_interest_rate_basis_points",
                     "day_count_basis", "next_installment_index", "missed_installments",
                     "principal_paid_paise", "interest_paid_paise"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        if self.original_principal_paise <= 0:
            raise ValueError("loan principal must be positive")
        if any(getattr(self, name) < 0 for name in (
            "principal_outstanding_paise", "principal_arrears_paise",
            "accrued_interest_paise", "interest_arrears_paise",
            "annual_interest_rate_basis_points", "missed_installments",
            "principal_paid_paise", "interest_paid_paise",
        )):
            raise ValueError("loan balances, rate, and missed count cannot be negative")
        if self.principal_outstanding_paise > self.original_principal_paise:
            raise ValueError("outstanding principal cannot exceed original principal")
        if self.principal_outstanding_paise + self.principal_paid_paise != self.original_principal_paise:
            raise ValueError("outstanding plus paid principal must equal original principal")
        if self.principal_arrears_paise > self.principal_outstanding_paise:
            raise ValueError("principal arrears cannot exceed outstanding principal")
        if self.interest_arrears_paise > self.accrued_interest_paise:
            raise ValueError("interest arrears cannot exceed accrued interest")
        object.__setattr__(self, "installments", tuple(self.installments))
        if not self.installments or any(not isinstance(item, LoanInstallment) for item in self.installments):
            raise ValueError("loan requires a non-empty installment schedule")
        if sum(item.principal_paise for item in self.installments) != self.original_principal_paise:
            raise ValueError("scheduled principal must equal original principal")
        dates = tuple(item.due_at for item in self.installments)
        if any(right <= left for left, right in zip(dates, dates[1:])):
            raise ValueError("loan installments must have strictly increasing due dates")
        if not 0 <= self.next_installment_index <= len(self.installments):
            raise ValueError("next installment index is outside the schedule")
        for name in ("originated_at", "last_accrued_at"):
            value = getattr(self, name)
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{name} must be timezone-aware")
        if self.day_count_basis not in (360, 365):
            raise ValueError("day_count_basis must be 360 or 365")
        if not isinstance(self.status, LoanStatus):
            raise TypeError("status must be a LoanStatus")
        if dates[0] <= self.originated_at:
            raise ValueError("first installment must be after origination")
        if self.status is LoanStatus.PAID and (
            self.principal_outstanding_paise or self.accrued_interest_paise
        ):
            raise ValueError("paid loans cannot retain principal or accrued interest")
        if self.status is LoanStatus.RECOVERED and (
            self.principal_outstanding_paise or self.accrued_interest_paise
        ):
            raise ValueError("recovered loans cannot retain principal or accrued interest")


@dataclass(frozen=True, slots=True)
class InterestRoundingRecord:
    record_id: UUID
    loan_id: UUID
    accrued_at: datetime
    unrounded_numerator: int
    unrounded_denominator: int
    rounded_paise: int
    rounding_difference_numerator: int
    method: str = "half_even"

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, UUID) or not isinstance(self.loan_id, UUID):
            raise TypeError("interest rounding identifiers must be UUIDs")
        if (not isinstance(self.accrued_at, datetime) or self.accrued_at.tzinfo is None
                or self.accrued_at.utcoffset() is None):
            raise ValueError("accrued_at must be timezone-aware")
        if isinstance(self.unrounded_numerator, bool) or not isinstance(self.unrounded_numerator, int):
            raise TypeError("unrounded numerator must be an integer")
        if isinstance(self.unrounded_denominator, bool) or not isinstance(self.unrounded_denominator, int):
            raise TypeError("unrounded denominator must be an integer")
        if self.unrounded_denominator <= 0:
            raise ValueError("unrounded denominator must be positive")
        if isinstance(self.rounded_paise, bool) or not isinstance(self.rounded_paise, int):
            raise TypeError("rounded interest must be integer paise")
        if self.rounding_difference_numerator != (
            self.rounded_paise * self.unrounded_denominator - self.unrounded_numerator
        ):
            raise ValueError("rounding difference does not match the rounded amount")
        if self.method != "half_even":
            raise ValueError("interest rounding method must be half_even")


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
class BehaviourParameterUpdateRecord:
    individual_id: UUID
    parameter_name: str
    observation_month: datetime
    update_month: datetime
    previous_value: int
    new_value: int
    reason: str
    desired_units: int
    affordable_units: int
    fulfilled_units: int
    price_paise: int
    minimum_value: int
    maximum_value: int
    rule_version: str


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
    price_history: dict[datetime, dict[UUID, PriceObservation]] = field(default_factory=dict)
    behaviour_parameter_updates: list[BehaviourParameterUpdateRecord] = field(default_factory=list)
    events: list[DomainEventRecord] = field(default_factory=list)
    bank: RepresentativeBank | None = None
    deposit_accounts: dict[UUID, DepositAccount] = field(default_factory=dict)
    government: ConsolidatedGovernment | None = None
    government_debt_holdings: dict[UUID, GovernmentDebtHolding] = field(default_factory=dict)
    external_sector: ExternalSector | None = None
    external_trade_records: list[ExternalTradeRecord] = field(default_factory=list)
    shock_applications: list[ShockApplicationRecord] = field(default_factory=list)
    opening_balances: list[OpeningBalanceRecord] = field(default_factory=list)
    loans: dict[UUID, LoanContract] = field(default_factory=dict)
    interest_rounding_records: list[InterestRoundingRecord] = field(default_factory=list)
    government_tax_liabilities: dict[UUID, GovernmentTaxLiability] = field(default_factory=dict)
    government_actuals: dict[datetime, GovernmentMonthlyActual] = field(default_factory=dict)

    def __deepcopy__(self, memo: dict) -> EconomyState:
        # These hot collections contain only frozen records with immutable fields.
        # Their containers remain private to each candidate and snapshot.
        result = type(self).__new__(type(self))
        memo[id(self)] = result
        for descriptor in fields(self):
            name = descriptor.name
            value = getattr(self, name)
            if name in {
                "individuals", "households", "memberships", "firms", "products",
                "vacancies", "employments", "inventory_units", "demand", "events",
                "contributions", "behaviour_parameter_updates", "deposit_accounts",
                "government_tax_liabilities",
            }:
                copied = value.copy()
                memo[id(value)] = copied
            else:
                copied = deepcopy(value, memo)
            setattr(result, name, copied)
        return result

    def active_employments(self) -> tuple[Employment, ...]:
        return tuple(item for item in self.employments.values() if item.ended_at is None)

    def active_memberships(self, month: datetime) -> tuple[HouseholdMembership, ...]:
        return tuple(item for item in self.memberships.values() if item.active_at(month))
