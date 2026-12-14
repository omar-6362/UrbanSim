"""Typed optional module settings for the desktop run request."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid5

from PySide6.QtWidgets import QCheckBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QPlainTextEdit

from urbansim.economy.banking import BankingConfig
from urbansim.economy.initialization import run_namespace
from urbansim.economy.model import EconomyConfig, ExternalTradeConfig, GovernmentConfig, ShockConfig, ShockKind
from urbansim.geography.population import AllocationConfig


@dataclass(frozen=True, slots=True)
class RunModules:
    banking: BankingConfig | None = None
    trade: ExternalTradeConfig | None = None
    shocks: tuple[ShockConfig, ...] = ()
    spatial: AllocationConfig | None = None

    def engine_arguments(self) -> dict:
        return {"banking_config": self.banking, "external_trade_config": self.trade, "shocks": self.shocks}


class ModuleFields(QGroupBox):
    """Small forms that edit synthetic assumptions in explicit engine units."""

    def __init__(self, title, definitions, *, optional=True):
        super().__init__(title)
        self.setCheckable(optional)
        if optional:
            self.setChecked(False)
        layout = QFormLayout(self)
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.controls = {}
        for key, label, initial in definitions:
            if isinstance(initial, bool):
                control = QCheckBox()
                control.setChecked(initial)
            else:
                control = QLineEdit(str(initial))
            self.controls[key] = (label, initial, control)
            caption = QLabel(label)
            caption.setWordWrap(True)
            layout.addRow(caption, control)

    def values(self) -> dict:
        values = {}
        for key, (label, initial, control) in self.controls.items():
            if isinstance(initial, bool):
                values[key] = control.isChecked()
            elif isinstance(initial, int):
                try:
                    values[key] = int(control.text())
                except ValueError:
                    raise ValueError(f"{label} requires an integer") from None
            else:
                values[key] = control.text().strip()
        return values

    def watch(self, slot) -> None:
        self.toggled.connect(slot)
        for _, initial, control in self.controls.values():
            (control.toggled if isinstance(initial, bool) else control.textChanged).connect(slot)


class ScenarioFields(QGroupBox):
    def __init__(self):
        super().__init__("Optional modules and scenarios")
        layout = QFormLayout(self)
        self.bank = ModuleFields("Representative bank (synthetic settings)", (
            ("firm_credit_limit_paise", "Firm credit limit (paise)", 100000),
            ("annual_interest_rate_basis_points", "Annual interest (bp)", 500),
            ("maturity_months", "Maturity (months)", 3),
            ("repayment_day_of_month", "Repayment day (1–28)", 15),
            ("day_count_basis", "Interest day basis (360 or 365)", 365),
            ("affordability_share_basis_points", "Affordability share (bp)", 5000),
            ("minimum_reserve_ratio_basis_points", "Reserve floor (bp)", 1000),
            ("default_after_missed_installments", "Missed payments before default", 2),
            ("accrue_interest_after_default", "Accrue interest after default", False),
            ("initial_reserves_paise", "Opening reserves from bank equity (paise)", 0),
        ))
        self.fiscal = ModuleFields("Fiscal settings (enable Government in Basic)", (
            ("annual_budget_paise", "Annual budget (paise)", 0),
            ("monthly_procurement_paise", "Monthly procurement total (paise)", 0),
            ("procurement_firm_ids", "Procurement firm UUIDs, comma separated", ""),
            ("monthly_transfer_per_household_paise", "Monthly transfer per household (paise)", 0),
            ("borrowing_limit_paise", "Outstanding debt limit (paise)", 0),
            ("annual_debt_interest_basis_points", "Annual debt interest (bp)", 0),
            ("monthly_principal_repayment_paise", "Monthly principal service (paise)", 0),
        ), optional=False)
        self.trade = ModuleFields("External trade (one currency)", (
            ("foreign_currency_code", "Currency code", "USD"),
            ("foreign_minor_units_per_unit", "Minor units per whole unit", 100),
            ("exchange_rate_paise_per_foreign_unit_numerator", "FX paise per whole unit, numerator", 8300),
            ("exchange_rate_paise_per_foreign_unit_denominator", "FX ratio denominator", 1),
            ("exchange_rate_source", "FX source", "Synthetic scenario assumption"),
            ("exchange_rate_at", "Effective timestamp (ISO 8601, optional)", ""),
            ("import_price_foreign_minor", "Import price (foreign minor/unit)", 0),
            ("export_price_foreign_minor", "Export price (foreign minor/unit)", 0),
            ("import_supply_units_per_month", "Import limit (units/month)", 0),
            ("export_demand_units_per_month", "Export limit (units/month)", 0),
        ))
        self.adaptation = QCheckBox("Enable bounded downward adaptation")
        self.spatial = ModuleFields("Synthetic ward allocation", (
            ("limit_labour", "Limit vacancies by ward-anchor distance", False),
            ("radius_m", "Labour radius (metres, straight-line)", 1000),
        ))
        self.shocks = QPlainTextEdit()
        self.shocks.setPlaceholderText("demand, 2026-04, 3, 2500\nsupply, 2026-04, 3, -5000")
        self.shocks.setMaximumHeight(95)
        for box in (self.bank, self.fiscal, self.trade, self.adaptation, self.spatial):
            layout.addRow(box)
        note = QLabel("Shocks use one line per event: demand, supply or financial; start YYYY-MM; duration in months; magnitude in bp; optional target UUIDs. Separate fields with commas. With no targets the shock applies to all eligible entities. Financial shocks change affordability without posting to cash accounts.")
        note.setWordWrap(True)
        layout.addRow(note)
        layout.addRow(self.shocks)
        note = QLabel("Adaptation reduces preferences within bounds after eligible prior demand outcomes. Shock and affordability guards can suppress updates.")
        note.setWordWrap(True)
        layout.addRow(note)

    def modules(self, config: EconomyConfig) -> RunModules:
        bank = None
        if self.bank.isChecked():
            settings = self.bank.values()
            bank = BankingConfig(**settings, reserve_opening_source="bank_equity" if settings["initial_reserves_paise"] else None)
        trade = None
        if self.trade.isChecked():
            settings = self.trade.values()
            raw_date = settings["exchange_rate_at"]
            settings["exchange_rate_at"] = datetime.fromisoformat(raw_date) if raw_date else config.start_month
            trade = ExternalTradeConfig(**settings)
            if (trade.exchange_rate_at.year, trade.exchange_rate_at.month) > (config.start_month.year, config.start_month.month):
                raise ValueError("FX effective date cannot be later than the simulation start month")
        shocks = []
        for line_number, line in enumerate(self.shocks.toPlainText().splitlines(), 1):
            if not line.strip():
                continue
            try:
                kind, month, duration, magnitude, *targets = [value.strip() for value in line.split(",")]
                date = datetime.fromisoformat(f"{month}-01T00:00:00+00:00")
                offset = 12 * (date.year - config.start_month.year) + date.month - config.start_month.month
                if offset < 0 or offset + int(duration) > config.months:
                    raise ValueError("shock must fit inside the configured horizon")
                shocks.append(ShockConfig(
                    uuid5(run_namespace(config.seed), f"desktop-shock:{line_number:06d}"),
                    ShockKind(kind), int(magnitude), date, int(duration), tuple(UUID(value) for value in targets),
                ))
            except ValueError as error:
                raise ValueError(f"Shock line {line_number}: {error}") from error
        spatial = None
        if self.spatial.isChecked():
            settings = self.spatial.values()
            spatial = AllocationConfig(config.seed, labour_radius_m=settings["radius_m"] if settings["limit_labour"] else None)
        return RunModules(bank, trade, tuple(shocks), spatial)

    def government(self, enabled: bool, rate: int) -> GovernmentConfig | None:
        if not enabled:
            return None
        settings = self.fiscal.values()
        raw_ids = settings["procurement_firm_ids"]
        settings["procurement_firm_ids"] = tuple(UUID(value.strip()) for value in raw_ids.split(",")) if raw_ids else ()
        return GovernmentConfig(**settings, wage_tax_rate_basis_points=rate)
