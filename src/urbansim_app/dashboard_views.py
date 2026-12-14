"""Qt-native simulation configuration, history dashboards and M6 views."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from PySide6.QtCore import QAbstractTableModel, QDate, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from urbansim.economy.model import DynamicPriceConfig, EconomyConfig, GovernmentConfig
from urbansim_app.data_paths import DATA_ROOT
from urbansim_app.exports import json_text, monthly_summary
from urbansim_app.inspection import DetailRequest
from urbansim_app.finance_panel import FinancePanel
from urbansim_app.experiment_controls import ExperimentControls
from urbansim_app.experiment_worker import load_m6_results
from urbansim_app.module_settings import RunModules, ScenarioFields
from urbansim_app.spatial_lookup import SpatialRequest
from urbansim_app.simulation_worker import MonthlySnapshot


M6_OUTPUT = DATA_ROOT / "data" / "processed" / "m6" / "default_scale_five_seed"


def _money(paise: int | None) -> str:
    if paise is None:
        return "—"
    rupees = Decimal(paise) / Decimal(100)
    return f"₹{rupees:,.2f}"


def _date_label(month: datetime) -> str:
    return month.strftime("%b %Y")


class IntegerInput(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class DecimalInput(QDoubleSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


def nominal_output_paise(snapshot: MonthlySnapshot) -> int | None:
    """Value domestic production of the desktop model's single final good."""
    if len(snapshot.markets) != 1:
        return None
    return sum(firm.production_units for firm in snapshot.firms) * snapshot.markets[0].nominal_price_paise


def _scrollable_layout(panel: QWidget) -> QVBoxLayout:
    """Give the page a viewport while the rest of the window stays in place."""
    outer = QVBoxLayout(panel)
    outer.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea()
    scroll.setObjectName("PanelScroll")
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    content = QWidget()
    layout = QVBoxLayout(content)
    scroll.setWidget(content)
    outer.addWidget(scroll)
    return layout


def _form(group: QWidget | None = None) -> QFormLayout:
    form = QFormLayout(group)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def _form_row(form: QFormLayout, text: str, field: QWidget) -> None:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setBuddy(field)
    form.addRow(label, field)


def _fit_selector(selector: QComboBox) -> None:
    selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    selector.setMinimumContentsLength(10)
    selector.currentTextChanged.connect(selector.setToolTip)


def _table(headers: tuple[str, ...], parent: QWidget | None = None) -> QTableWidget:
    result = QTableWidget(parent)
    result.setColumnCount(len(headers))
    result.setHorizontalHeaderLabels(headers)
    result.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    result.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    result.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
    result.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
    result.setAlternatingRowColors(True)
    result.verticalHeader().setVisible(False)
    result.verticalHeader().setDefaultSectionSize(result.fontMetrics().height() + 13)
    result.horizontalHeader().setStretchLastSection(True)
    result.resizeColumnsToContents()
    return result


def _show_table_rows(table: QTableView, rows: int) -> None:
    table.setMinimumHeight(
        table.horizontalHeader().sizeHint().height()
        + rows * table.verticalHeader().defaultSectionSize()
        + table.horizontalScrollBar().sizeHint().height()
        + 2 * table.frameWidth()
    )


def _fill_table(table: QTableWidget, rows: list[tuple[object, ...]]) -> None:
    table.setUpdatesEnabled(False)
    try:
        table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                if column_index:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                table.setItem(row_index, column_index, item)
        table.resizeColumnsToContents()
    finally:
        table.setUpdatesEnabled(True)


class EntityRows(QAbstractTableModel):
    def __init__(self, headers: tuple[str, ...], fields: tuple[str, ...], parent: QWidget) -> None:
        super().__init__(parent)
        self.headers = headers
        self.fields = fields
        self.rows = ()
        self.status = {}
        self._filter = ""
        self._filtered = None
        self._ward_ids = None

    def rowCount(self, parent=None) -> int:
        if parent is not None and parent.isValid():
            return 0
        return len(self.rows if self._filtered is None else self._filtered)

    def columnCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = (self.rows if self._filtered is None else self._filtered)[index.row()]
        identifier = getattr(row, self.fields[0])
        if role == Qt.ItemDataRole.UserRole:
            return identifier
        if role == Qt.ItemDataRole.UserRole + 1:
            return row
        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == 0:
                return str(identifier)[:8]
            field = self.fields[index.column()]
            if field == "employment_status":
                return self.status.get(str(identifier), "unavailable")
            value = getattr(row, field)
            return _money(value) if field.endswith("_paise") else str(value)
        return None

    def _apply_filter(self) -> None:
        if not self._filter and self._ward_ids is None:
            self._filtered = None
            return
        uuid_field = self.fields[0]
        self._filtered = tuple(
            row for row in self.rows
            if (self._ward_ids is None or getattr(row, uuid_field) in self._ward_ids)
            and (self._filter in str(getattr(row, uuid_field))
                 or self._filter == self.status.get(str(getattr(row, uuid_field)), "").casefold())
        )

    def set_filter(self, query: str) -> None:
        query = query.strip().casefold()
        if query != self._filter:
            self.beginResetModel()
            self._filter = query
            self._apply_filter()
            self.endResetModel()

    def set_rows(self, rows, status=(), *, ward_ids=None) -> None:
        self.beginResetModel()
        self.rows = rows
        self.status = dict(status)
        self._ward_ids = ward_ids
        self._apply_filter()
        self.endResetModel()


class EntityTable(QTableView):
    def __init__(self, headers: tuple[str, ...], fields: tuple[str, ...]) -> None:
        super().__init__()
        self.setModel(EntityRows(headers, fields, self))
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        for column in range(len(headers)):
            self.setColumnWidth(column, max(100, self.fontMetrics().horizontalAdvance(headers[column]) + 24))

    def rowCount(self) -> int:
        return self.model().rowCount()


class ConfigurationPanel(QWidget):
    """Validated controls mapped only to fields supported by the engine."""

    initialize_requested = Signal(object, object)
    run_requested = Signal(object, object, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ConfigurationPanel")
        defaults = EconomyConfig()
        layout = _scrollable_layout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(14)

        heading = QLabel("Simulation configuration")
        heading.setObjectName("PanelTitle")
        layout.addWidget(heading)
        description = QLabel(
            "Type values or use the arrow keys. Changes apply when you select Initialize simulation. "
            "Opening cash is per entity, the wage offer is monthly, and the product price is per unit at setup. "
            "The seed controls reproducibility. Individuals have no map placement."
        )
        description.setObjectName("MutedText")
        description.setWordWrap(True)
        layout.addWidget(description)

        basic = self._section(layout, "Basic", expanded=True)
        population_group = QGroupBox("Scale and time")
        form = _form(population_group)
        self.population = self._integer(defaults.population, 1, 10_000)
        self.firm_count = self._integer(defaults.firm_count, 1, 1_000)
        self.positions = self._integer(defaults.positions_per_firm, 1, 100)
        self.months = self._integer(defaults.months, 1, 120)
        self.seed = self._integer(defaults.seed, 0, 2_147_483_647)
        _form_row(form, "Individuals", self.population)
        _form_row(form, "Firms", self.firm_count)
        _form_row(form, "Positions per firm", self.positions)
        _form_row(form, "Simulation duration (months)", self.months)
        _form_row(form, "Random seed", self.seed)
        basic.addWidget(population_group)

        economic_group = QGroupBox("Economic parameters")
        economic_form = _form(economic_group)
        self.wage_offer = self._money_input(defaults.wage_offer_paise)
        self.product_price = self._money_input(defaults.product_price_paise)
        self.individual_cash = self._money_input(defaults.initial_individual_cash_paise)
        self.firm_cash = self._money_input(defaults.initial_firm_cash_paise)
        _form_row(economic_form, "Monthly wage offer (INR)", self.wage_offer)
        _form_row(economic_form, "Product price (INR/unit)", self.product_price)
        _form_row(economic_form, "Opening cash per individual (INR)", self.individual_cash)
        _form_row(economic_form, "Opening cash per firm (INR)", self.firm_cash)
        basic.addWidget(economic_group)

        government_group = QGroupBox("Government accounts")
        government_form = _form(government_group)
        self.government_enabled = QCheckBox("Enable government accounts")
        self.tax_rate = DecimalInput()
        self.tax_rate.setRange(0, 100)
        self.tax_rate.setDecimals(2)
        self.tax_rate.setSuffix(" %")
        self.tax_rate.setValue(0)
        self.tax_rate.setEnabled(False)
        self.government_enabled.toggled.connect(self.tax_rate.setEnabled)
        government_form.addRow(self.government_enabled)
        _form_row(government_form, "Wage tax rate", self.tax_rate)
        basic.addWidget(government_group)

        advanced = self._section(layout, "Advanced", expanded=False)
        advanced_form = _form()
        advanced.addLayout(advanced_form)
        self.start_month = QDateEdit(QDate(defaults.start_month.year, defaults.start_month.month, 1))
        self.start_month.setDisplayFormat("yyyy-MM")
        _form_row(advanced_form, "Start month (UTC)", self.start_month)
        self.advanced_inputs = {}
        for name, label, minimum in (
            ("household_size", "Household size (people)", 1),
            ("hours_per_month", "Working hours per month", 1),
            ("labour_hours_per_unit", "Production recipe (hours/unit)", 1),
            ("production_capacity_per_firm", "Firm capacity (units/month)", 0),
            ("monthly_household_contribution_paise", "Household contribution (INR/month)", 0),
            ("minimum_wage_paise", "Minimum reservation wage (INR/month)", 0),
            ("maximum_wage_paise", "Maximum reservation wage (INR/month)", 0),
            ("skill_preference_weight", "Labour matching skill weight", 0),
            ("productivity_score_weight", "Labour matching productivity weight", 0),
            ("preference_units_min", "Minimum preferred demand (units/month)", 0),
            ("preference_units_max", "Maximum preferred demand (units/month)", 0),
        ):
            value = getattr(defaults, name)
            widget = self._money_input(value, minimum=0) if name.endswith("_paise") else self._integer(value, minimum, 1_000_000)
            self.advanced_inputs[name] = widget
            _form_row(advanced_form, label, widget)
        self.skill_categories = QLineEdit(", ".join(defaults.skill_categories))
        self.productivity_levels = QLineEdit(", ".join(map(str, defaults.productivity_levels_permille)))
        _form_row(advanced_form, "Synthetic skill categories (comma separated)", self.skill_categories)
        _form_row(advanced_form, "Synthetic productivity levels (per mille, comma separated)", self.productivity_levels)
        self.skill_categories.textChanged.connect(self._validate_draft)
        self.productivity_levels.textChanged.connect(self._validate_draft)
        self.dynamic_pricing = QCheckBox("Enable dynamic pricing")
        advanced_form.addRow(self.dynamic_pricing)
        self.price_adjustment = self._integer(0, 0, 1_000_000)
        self.price_epsilon = self._integer(1, 1, 1_000_000)
        self.price_floor = self._money_input(1)
        self.price_ceiling = self._money_input(defaults.product_price_paise)
        self.price_rounding = QComboBox()
        self.price_rounding.addItems(("half_even", "half_up"))
        for label, widget in (
            ("Price adjustment (basis points)", self.price_adjustment),
            ("Supply epsilon (units)", self.price_epsilon),
            ("Price floor (INR/unit)", self.price_floor),
            ("Price ceiling (INR/unit)", self.price_ceiling),
            ("Rounding to whole paise", self.price_rounding),
        ):
            _form_row(advanced_form, label, widget)
            widget.setEnabled(False)
            self.dynamic_pricing.toggled.connect(widget.setEnabled)

        self.scenarios = ScenarioFields()
        advanced.addWidget(self.scenarios)
        for form in (self.scenarios.bank, self.scenarios.trade, self.scenarios.fiscal, self.scenarios.spatial):
            form.watch(self._validate_draft)
        self.scenarios.adaptation.toggled.connect(self._validate_draft)
        self.scenarios.shocks.textChanged.connect(self._validate_draft)

        self.configuration_summary = QLabel(self._summary(defaults, None))
        self.configuration_summary.setObjectName("ConfigurationSummary")
        self.configuration_summary.setWordWrap(True)
        layout.addWidget(self.configuration_summary)
        self.active_configuration = QLabel("No simulation is initialized.")
        self.active_configuration.setObjectName("ActiveConfiguration")
        self.active_configuration.setWordWrap(True)
        layout.addWidget(self.active_configuration)
        settings = self._section(layout, "Effective settings", expanded=False)
        self.draft_values = QLabel()
        self.accepted_values = QLabel("No accepted configuration.")
        for title, label in (("Validated draft", self.draft_values), ("Last accepted run", self.accepted_values)):
            settings.addWidget(QLabel(title))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setWordWrap(True)
            settings.addWidget(label)
        self.initialize_button = QPushButton("Initialize simulation")
        self.initialize_button.setObjectName("PrimaryButton")
        self.initialize_button.clicked.connect(self._initialize)
        layout.addWidget(self.initialize_button)
        layout.addStretch(1)
        for widget in self.findChildren(QSpinBox) + self.findChildren(QDoubleSpinBox):
            widget.valueChanged.connect(self._validate_draft)
        self.government_enabled.toggled.connect(self._validate_draft)
        self.dynamic_pricing.toggled.connect(self._validate_draft)
        self.price_rounding.currentIndexChanged.connect(self._validate_draft)
        self.start_month.dateChanged.connect(self._validate_draft)
        self._validate_draft()

    @staticmethod
    def _section(layout: QVBoxLayout, title: str, *, expanded: bool) -> QVBoxLayout:
        toggle = QToolButton()
        toggle.setText(title)
        toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toggle.setCheckable(True)
        toggle.setChecked(expanded)
        panel = QWidget()
        section = QVBoxLayout(panel)
        layout.addWidget(toggle)
        layout.addWidget(panel)

        def set_expanded(opened: bool) -> None:
            toggle.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow)
            panel.setVisible(opened)

        toggle.toggled.connect(set_expanded)
        set_expanded(expanded)
        return section

    @staticmethod
    def _integer(value: int, minimum: int, maximum: int) -> QSpinBox:
        widget = IntegerInput()
        widget.setRange(minimum, maximum)
        widget.setValue(value)
        widget.setGroupSeparatorShown(True)
        return widget

    @staticmethod
    def _money_input(paise: int, *, minimum: float = 0.01) -> QDoubleSpinBox:
        widget = DecimalInput()
        widget.setRange(minimum, 100_000_000)
        widget.setDecimals(2)
        widget.setSingleStep(100)
        widget.setGroupSeparatorShown(True)
        widget.setValue(float(Decimal(paise) / Decimal(100)))
        return widget

    @staticmethod
    def _to_paise(widget: QDoubleSpinBox) -> int:
        return int(Decimal(str(widget.value())) * 100)

    def configuration(self) -> tuple[EconomyConfig, GovernmentConfig | None]:
        defaults = EconomyConfig()
        date = self.start_month.date()
        start_month = datetime(date.year(), date.month(), 1, tzinfo=UTC)
        advanced = {name: self._to_paise(widget) if name.endswith("_paise") else widget.value()
                    for name, widget in self.advanced_inputs.items()}
        try:
            productivity_levels = tuple(int(item) for item in self.productivity_levels.text().split(","))
        except ValueError as error:
            raise ValueError("Enter comma-separated positive integer productivity levels in per mille.") from error
        pricing = None
        if self.dynamic_pricing.isChecked():
            pricing = DynamicPriceConfig(
                self.price_adjustment.value(), self.price_epsilon.value(),
                self._to_paise(self.price_floor), self._to_paise(self.price_ceiling),
                start_month, self.price_rounding.currentText(),
            )
        config = replace(
            defaults,
            population=self.population.value(),
            firm_count=self.firm_count.value(),
            positions_per_firm=self.positions.value(),
            months=self.months.value(),
            seed=self.seed.value(),
            wage_offer_paise=self._to_paise(self.wage_offer),
            product_price_paise=self._to_paise(self.product_price),
            initial_individual_cash_paise=self._to_paise(self.individual_cash),
            initial_firm_cash_paise=self._to_paise(self.firm_cash),
            dynamic_price_config=pricing,
            start_month=start_month,
            skill_categories=tuple(item.strip() for item in self.skill_categories.text().split(",")),
            productivity_levels_permille=productivity_levels,
            adaptive_behavior_enabled=self.scenarios.adaptation.isChecked(),
            **advanced,
        )
        rate_basis_points = int(Decimal(str(self.tax_rate.value())) * 100)
        return config, self.scenarios.government(self.government_enabled.isChecked(), rate_basis_points)

    @staticmethod
    def _summary(config: EconomyConfig, government: GovernmentConfig | None) -> str:
        tax = "government accounts off"
        if government is not None:
            tax = f"wage tax {Decimal(government.wage_tax_rate_basis_points) / 100:.2f}%"
        return (
            f"Selected settings: {config.population:,} individuals · {config.firm_count:,} firms · "
            f"{config.positions_per_firm} positions/firm · {config.months} months · seed {config.seed} · {tax}."
        )

    def _initialize(self) -> None:
        configuration = self._validate_draft()
        if configuration is not None:
            self.initialize_requested.emit(*configuration[:2])
            self.run_requested.emit(*configuration)

    @staticmethod
    def _effective_text(config: EconomyConfig, government: GovernmentConfig | None, modules: RunModules) -> str:
        return json_text({"economy": asdict(config), "government": asdict(government) if government else None,
                          **asdict(modules)})

    def _validate_draft(self) -> tuple[EconomyConfig, GovernmentConfig | None, RunModules] | None:
        try:
            config, government = self.configuration()
            modules = self.scenarios.modules(config)
        except (TypeError, ValueError) as error:
            message = f"Configuration error: {error}"
            self.configuration_summary.setText(message)
            self.draft_values.setText(message)
            return None
        self.configuration_summary.setText(self._summary(config, government))
        self.draft_values.setText(self._effective_text(config, government, modules))
        return config, government, modules

    def set_active_configuration(
        self,
        config: EconomyConfig,
        government: GovernmentConfig | None,
        modules: RunModules = RunModules(),
    ) -> None:
        self.active_configuration.setText(f"Active in-memory run — {self._summary(config, government)}")
        self.accepted_values.setText(self._effective_text(config, government, modules))

    def clear_active_configuration(self) -> None:
        self.active_configuration.setText("No simulation is initialized.")


class MetricCard(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MetricCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 10, 13, 10)
        self.title = QLabel(title)
        self.title.setObjectName("MutedText")
        self.title.setWordWrap(True)
        self.value = QLabel("—")
        self.value.setObjectName("MetricValue")
        self.caption = QLabel("")
        self.caption.setObjectName("MetricCaption")
        self.caption.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.value)
        layout.addWidget(self.caption)


class InfrastructurePanel(QWidget):
    spatial_requested = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._layout = _scrollable_layout(self)
        self._layout.setSpacing(10)
        self.notice = QLabel("Preparing the local M4 infrastructure records…")
        self.notice.setWordWrap(True)
        self._layout.addWidget(self.notice)
        self._query = None
        self._query_serial = 0
        self.spatial_controls = QGroupBox("Study-area queries")
        form = _form(self.spatial_controls)
        self.ward_id = QComboBox()
        self.footprint_offset = QSpinBox()
        self.footprint_offset.setRange(0, 100_000)
        self.footprint_offset.setSingleStep(20)
        self.longitude = DecimalInput()
        self.latitude = DecimalInput()
        for widget, maximum in ((self.longitude, 180), (self.latitude, 90)):
            widget.setDecimals(7)
            widget.setRange(-maximum, maximum)
        self.radius = QSpinBox()
        self.radius.setRange(1, 1000)
        self.radius.setValue(250)
        for label, widget in (
            ("Pilot ward", self.ward_id), ("Footprint offset", self.footprint_offset),
            ("Longitude (WGS84 degrees)", self.longitude), ("Latitude (WGS84 degrees)", self.latitude),
            ("Search radius (metres)", self.radius),
        ):
            _form_row(form, label, widget)
        footprints = QPushButton("List assigned footprints")
        nodes = QPushButton("Find nearby road nodes")
        footprints.clicked.connect(lambda: self._request_spatial("footprints"))
        nodes.clicked.connect(lambda: self._request_spatial("nodes"))
        form.addRow(footprints)
        form.addRow(nodes)
        self.spatial_result = QLabel("Enter a WGS84 point, or select a mapped feature to use its display anchor.")
        self.spatial_result.setWordWrap(True)
        self.spatial_result.setTextFormat(Qt.TextFormat.PlainText)
        self.spatial_result.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow(self.spatial_result)
        self._layout.addWidget(self.spatial_controls)
        self.spatial_controls.setEnabled(False)

    def set_feature_anchor(self, feature: dict) -> None:
        if "longitude" in feature and "latitude" in feature:
            self.longitude.setValue(feature["longitude"])
            self.latitude.setValue(feature["latitude"])
        if feature.get("layer") == "wards":
            index = self.ward_id.findData(int(feature["feature_id"].split(":")[-1]))
            if index >= 0:
                self.ward_id.setCurrentIndex(index)
        self._query = None
        self.spatial_result.setText("Using the selected source feature's representative map point.")

    def _request_spatial(self, kind: str) -> None:
        self._query_serial += 1
        self._query = SpatialRequest(
            self._query_serial, kind, self.ward_id.currentData(),
            self.longitude.value(), self.latitude.value(), self.radius.value(), self.footprint_offset.value(),
        )
        self.spatial_result.setText("Querying prepared M4 records…")
        self.spatial_requested.emit(self._query)

    def show_spatial_result(self, request: SpatialRequest, report: str) -> None:
        if request == self._query:
            self.spatial_result.setText(report)

    def show_error(self, message: str) -> None:
        self.notice.setText(f"M4 infrastructure unavailable. {message}")

    def show_coverage(self, coverage: tuple) -> None:
        counts, wards = coverage
        for name, _ in wards:
            ward = int(name.split()[1])
            self.ward_id.addItem(name, ward)
        self.spatial_controls.setEnabled(bool(wards))
        self.notice.setText(
            "M4 boundaries are provisional. Population, occupancy and agent density are unavailable. "
            "Select a ward on the Overview map to inspect its source attributes."
        )
        cards = QGridLayout()
        for index, (layer, title, source) in enumerate((
            ("wards", "Provisional wards", "GBA/BBMP operational boundaries"),
            ("roads", "Mapped road features", "OpenStreetMap"),
            ("landuse", "Mapped land-use polygons", "OpenStreetMap"),
            ("buildings", "Mapped building footprints", "Google Open Buildings v3"),
        )):
            card = MetricCard(title)
            card.value.setText(f"{counts[layer]:,}")
            card.caption.setText(source)
            cards.addWidget(card, *divmod(index, 2))
        self._layout.addLayout(cards)
        heading = QLabel("WARD COVERAGE")
        heading.setObjectName("Kicker")
        self._layout.addWidget(heading)
        for name, indicators in wards:
            group = QGroupBox(name)
            form = _form(group)
            for item in indicators:
                value = QLabel(item["value"])
                value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                _form_row(form, item["label"], value)
            self._layout.addWidget(group)
        self._layout.addStretch(1)


class HistoryChart(QWidget):
    """Small dependency-free line chart for one or more monthly series."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        self.empty_text = "Monthly history will appear after the first step"
        self.x_labels: list[str] = []
        self.series: list[tuple[str, list[float | None], QColor]] = []
        self.setMinimumHeight(205)
        self.setObjectName("HistoryChart")

    def set_data(
        self,
        x_labels: list[str],
        series: list[tuple[str, list[float | None], str]],
    ) -> None:
        self.x_labels = x_labels
        self.series = [(label, values, QColor(color)) for label, values, color in series]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API override.
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(12, 9, -12, -9)
        text_color = self.palette().color(QPalette.ColorRole.WindowText)
        painter.setPen(text_color)
        painter.drawText(rect.left(), rect.top() + 13, self.title)
        all_values = [value for _, values, _ in self.series for value in values if value is not None]
        if not self.x_labels or not all_values:
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.empty_text)
            return

        low = min(0.0, min(all_values))
        high = max(1.0, max(all_values))
        if high == low:
            high = low + 1.0
        padding = (high - low) * 0.08
        low -= padding
        high += padding
        metrics = painter.fontMetrics()
        axis_width = max(metrics.horizontalAdvance(f"{value:,.0f}") for value in (low, high))
        date_width = max(metrics.horizontalAdvance(label) for label in self.x_labels)
        plot = rect.adjusted(max(axis_width + 10, date_width // 2), 31, -date_width // 2, -32)
        grid_pen = QPen(QColor(88, 112, 143, 70), 1, Qt.PenStyle.DashLine)
        painter.setPen(grid_pen)
        for index in range(5):
            y = plot.top() + index * plot.height() / 4
            painter.drawLine(int(plot.left()), int(y), int(plot.right()), int(y))
            label = high - index * (high - low) / 4
            painter.setPen(text_color)
            painter.drawText(int(rect.left()), int(y + 4), f"{label:,.0f}")
            painter.setPen(grid_pen)
        x_count = max(1, len(self.x_labels) - 1)
        for label_index in sorted({0, len(self.x_labels) // 2, len(self.x_labels) - 1}):
            x = plot.left() + label_index * plot.width() / x_count
            painter.setPen(text_color)
            label = self.x_labels[label_index]
            painter.drawText(int(x - metrics.horizontalAdvance(label) / 2), int(plot.bottom() + 18), label)
        for series_index, (label, values, color) in enumerate(self.series):
            if not values:
                continue
            pen = QPen(color, 2.2)
            painter.setPen(pen)
            previous = None
            for index, value in enumerate(values):
                if value is None:
                    previous = None
                    continue
                x = plot.left() + index * plot.width() / max(1, len(values) - 1)
                y = plot.bottom() - (value - low) * plot.height() / (high - low)
                point = (int(x), int(y))
                if previous is not None:
                    painter.drawLine(previous[0], previous[1], point[0], point[1])
                painter.drawEllipse(point[0] - 2, point[1] - 2, 4, 4)
                previous = point
            legend_x = plot.left() + series_index * 150
            painter.setPen(text_color)
            painter.drawText(int(legend_x), int(rect.bottom()), label)


class EconomicDashboard(QWidget):
    """Historical view over immutable MonthlyMetrics projections."""

    detail_requested = Signal(object)
    ward_requested = Signal(int)

    _TREND_LABELS = (
        "Production (units)",
        "Sales (units)",
        "Consumer spending (INR flow)",
        "Employment (people)",
        "Firm revenue (INR flow)",
        "Firm profit (INR metric)",
        "Affordable demand (units)",
        "Fulfilled demand (units)",
        "Unmet affordable demand (units)",
        "Nominal product price (INR/unit)",
        "Wage tax assessed (INR flow)",
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._history: list[MonthlySnapshot] = []
        layout = _scrollable_layout(self)
        layout.setContentsMargins(5, 4, 5, 4)
        layout.setSpacing(10)
        title = QLabel("Economic dashboard")
        title.setObjectName("PanelTitle")
        layout.addWidget(title)
        context = QLabel("Synthetic model results. Values refer to the selected month unless labelled cumulative.")
        context.setWordWrap(True)
        layout.addWidget(context)
        price_note = QLabel("Nominal price is INR per unit. The real-price index is relative to the initial model price (100%).")
        price_note.setWordWrap(True)
        price_note.setObjectName("MutedText")
        layout.addWidget(price_note)
        selectors = _form()
        self.month_selector = QComboBox()
        _fit_selector(self.month_selector)
        self.month_selector.currentIndexChanged.connect(self._update_month)
        _form_row(selectors, "Inspect month", self.month_selector)
        self.trend_selector = QComboBox()
        _fit_selector(self.trend_selector)
        self.trend_selector.addItems(self._TREND_LABELS)
        self.trend_selector.currentIndexChanged.connect(self._update_chart)
        _form_row(selectors, "Trend", self.trend_selector)
        layout.addLayout(selectors)

        self.cards = [MetricCard(name) for name in (
            "Production · monthly flow",
            "Sales · monthly flow",
            "Consumer spending · monthly flow",
            "Employed · monthly count",
        )]
        self._card_grid = QGridLayout()
        self._card_columns = 0
        layout.addLayout(self._card_grid)
        self._arrange_cards(2)
        self.chart = HistoryChart("Monthly results")
        layout.addWidget(self.chart)

        self.results_notice = QLabel("Initialize a simulation to begin collecting monthly results.")
        self.results_notice.setWordWrap(True)
        layout.addWidget(self.results_notice)
        self._run_status = "uninitialized"
        self._trend_cache: dict[int, list[float | None]] = {}
        self._rendered_snapshot = None
        self._detail_request = None
        self._selection_number = 0
        self.tabs = QTabWidget()
        self.overview_table = _table(("Indicator", "Value", "Definition / unit"))
        self.people_table = EntityTable(
            ("Individual", "Employment status", "Income · INR flow", "Consumption · INR flow", "Net saving · INR flow", "Closing cash · INR stock"),
            ("individual_id", "employment_status", "income_paise", "consumption_paise", "net_saving_paise", "closing_cash_paise"),
        )
        self.household_table = EntityTable(
            ("Household", "Members", "Contributions · INR flow", "Shared expenses · INR flow", "Closing cash · INR stock"),
            ("household_id", "active_members", "contributions_paise", "shared_expenses_paise", "closing_cash_paise"),
        )
        self.firm_table = EntityTable(
            ("Firm", "Production · units", "Sales · units", "Inventory · units stock", "Revenue · INR flow", "Wages · INR flow", "Profit metric · INR"),
            ("firm_id", "production_units", "sales_units", "closing_inventory_units", "revenue_paise", "wage_cost_paise", "profit_paise"),
        )
        self._entity_selection = None
        self.entity_filter = QLineEdit()
        self.entity_filter.setPlaceholderText("Filter UUID or employment status")
        self.entity_filter.setClearButtonEnabled(True)
        self.entity_filter.textChanged.connect(self._filter_entities)
        layout.addWidget(self.entity_filter)
        self.entity_ward = QComboBox()
        self.entity_ward.setAccessibleName("Filter entity tables by ward")
        self.entity_ward.addItem("All wards", None)
        self.entity_ward.currentIndexChanged.connect(self._filter_ward_entities)
        layout.addWidget(self.entity_ward)
        self.entity_ward_notice = self._readout()
        layout.addWidget(self.entity_ward_notice)
        self.locate_entity_ward = QPushButton("Show selected entity’s ward on map")
        self.locate_entity_ward.clicked.connect(self._locate_selected_ward)
        self.locate_entity_ward.hide()
        layout.addWidget(self.locate_entity_ward)
        self.entity_ward.hide()
        self.entity_ward_notice.hide()
        self.market_table = _table(("Product", "Affordable demand · units", "Fulfilled · units", "Unmet · units",
                                    "Nominal price · INR/unit", "Real price · % of reference", "Desired · units",
                                    "Supply observed for next price · units"))
        self.government_table = _table(("Indicator", "Value", "Definition / unit"))
        overview = QWidget()
        overview_layout = QVBoxLayout(overview)
        overview_layout.addWidget(self.overview_table)
        self.diagnostics = self._readout()
        self.failure_readout = self._readout()
        overview_layout.addWidget(self.diagnostics)
        overview_layout.addWidget(self.failure_readout)
        self.failure_readout.hide()
        self.tabs.addTab(overview, "Overview and integrity")
        people_page = QWidget()
        people_layout = QVBoxLayout(people_page)
        people_layout.setSpacing(10)
        self.people_summary = QLabel("Run a month to inspect individual and household records.")
        self.people_summary.setWordWrap(True)
        people_layout.addWidget(self.people_summary)
        _show_table_rows(self.people_table, 6)
        _show_table_rows(self.household_table, 6)
        people_layout.addWidget(QLabel("Individuals"))
        people_layout.addWidget(self.people_table)
        people_layout.addWidget(QLabel("Households"))
        people_layout.addWidget(self.household_table)
        self.tabs.addTab(people_page, "People and households")
        firms_page = QWidget()
        firms_layout = QVBoxLayout(firms_page)
        self.firm_summary = QLabel("Firm results appear after the first month closes.")
        self.firm_summary.setWordWrap(True)
        firms_layout.addWidget(self.firm_summary)
        firms_layout.addWidget(self.firm_table)
        self.person_detail = self._readout()
        self.household_detail = self._readout()
        self.firm_detail = self._readout()
        people_layout.insertWidget(people_layout.indexOf(self.people_table) + 1, self.person_detail)
        people_layout.addWidget(self.household_detail)
        firms_layout.addWidget(self.firm_detail)
        self._details = {
            "individual": self.person_detail, "household": self.household_detail,
            "firm": self.firm_detail,
        }
        for kind, table in (("individual", self.people_table), ("household", self.household_table),
                            ("firm", self.firm_table)):
            table.selectionModel().currentRowChanged.connect(
                lambda current, previous, kind=kind: self._inspect(kind, current)
            )
            table.activated.connect(lambda current, kind=kind: self._inspect(kind, current))
        self.tabs.addTab(firms_page, "Firms")
        self.tabs.addTab(self.market_table, "Market")
        finance_page = QWidget()
        finance_layout = QVBoxLayout(finance_page)
        finance_layout.addWidget(self.government_table)
        self.finance_panel = FinancePanel()
        finance_layout.addWidget(self.finance_panel)
        self.tabs.addTab(finance_page, "Government and finance")
        self.scenario_results = self._readout()
        layout.addWidget(self.scenario_results)
        self.ward_results = self._readout()
        self.ward_results.hide()
        layout.addWidget(self.ward_results)
        self.shock_detail = QWidget()
        shock_form = _form(self.shock_detail)
        self.shock_number = IntegerInput()
        self.shock_number.setMinimum(1)
        self.shock_offset = IntegerInput()
        self.shock_offset.setSingleStep(10)
        self.shock_targets = QPlainTextEdit()
        self.shock_targets.setReadOnly(True)
        self.shock_targets.setMaximumHeight(100)
        _form_row(shock_form, "Shock application (selected month)", self.shock_number)
        _form_row(shock_form, "Affected entity offset", self.shock_offset)
        shock_form.addRow(self.shock_targets)
        layout.addWidget(self.shock_detail)
        self.shock_detail.hide()
        self.shock_number.valueChanged.connect(self._select_shock)
        self.shock_offset.valueChanged.connect(self._show_shock)
        layout.addWidget(self.tabs, 1)
        self._render_selected()

    @staticmethod
    def _readout() -> QLabel:
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setWordWrap(True)
        return label

    def _inspect(self, kind, index) -> None:
        snapshot = self._selected()
        entity_id = index.data(Qt.ItemDataRole.UserRole)
        if snapshot is None or not isinstance(entity_id, UUID):
            return
        self._selection_number += 1
        self._entity_selection = (kind, snapshot, index.data(Qt.ItemDataRole.UserRole + 1))
        self.locate_entity_ward.setVisible(snapshot.ward_summary is not None
                                          and snapshot.ward_summary.membership is not None)
        if self._detail_request is not None and self._detail_request.kind != kind:
            previous = self._detail_request
            self._details[previous.kind].setText(f"Full UUID: {previous.entity_id}. Activate the row to inspect again.")
        if not snapshot.run_id:
            self._detail_request = None
            self._details[kind].setText(f"Full UUID: {entity_id}\nWorker detail is unavailable for this month. "
                                        "Use the table for monthly totals. Relationship and event detail is unavailable.")
            return
        request = DetailRequest(snapshot.run_id, snapshot.month, kind, entity_id, self._selection_number)
        self._detail_request = request
        self._details[kind].setText(f"Full UUID: {entity_id}\nWaiting for worker detail.")
        self.detail_requested.emit(request)

    def show_entity_detail(self, request: DetailRequest, text: str) -> None:
        if request == self._detail_request:
            self._details[request.kind].setText(f"Full UUID: {request.entity_id}\n{text}")

    def _filter_entities(self, query: str) -> None:
        self._entity_selection = None
        self.locate_entity_ward.hide()
        self._detail_request = None
        for label in self._details.values():
            label.setText("Select a matching row to inspect its identity and available detail.")
        for table in (self.people_table, self.household_table, self.firm_table):
            table.model().set_filter(query)

    def inspection_report(self):
        if self.tabs.currentIndex() == 4:
            return self.finance_panel.inspection_report()
        selection = self._entity_selection
        if selection is None or self.tabs.currentIndex() not in (1, 2):
            return None
        kind, snapshot, record = selection
        if (self.tabs.currentIndex() == 2) != (kind == "firm"):
            return None
        return {"inspection_scope": "published_entity_month", "run_id": snapshot.run_id,
                "configuration_fingerprint": snapshot.configuration_fingerprint,
                "month": snapshot.month, "entity_kind": kind, "metrics": asdict(record),
                "detail": self._details[kind].text(), "money_unit": "integer paise in metrics"}

    def set_failure_details(self, details: str) -> None:
        self.failure_readout.setText(details)
        self.failure_readout.setVisible(bool(details))

    def _arrange_cards(self, columns: int) -> None:
        if columns == self._card_columns:
            return
        self._card_columns = columns
        for index, card in enumerate(self.cards):
            self._card_grid.removeWidget(card)
            row, column = divmod(index, columns)
            self._card_grid.addWidget(card, row, column)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API override.
        super().resizeEvent(event)
        self._arrange_cards(4 if event.size().width() >= 720 else 2)

    def set_history(self, history: list[MonthlySnapshot], follow_latest: bool = True) -> None:
        append = len(history) == len(self._history) + 1 and (
            not self._history or self._history[-1] is history[-2]
        )
        selected = self.month_selector.currentIndex()
        self.month_selector.blockSignals(True)
        if append:
            index = len(self._history)
            self._history.append(history[-1])
            self.month_selector.addItem(f"Month {index + 1} · {_date_label(history[-1].month)}", index)
        else:
            self._history = list(history)
            self._trend_cache.clear()
            self.month_selector.clear()
            for index, snapshot in enumerate(self._history):
                self.month_selector.addItem(f"Month {index + 1} · {_date_label(snapshot.month)}", index)
        if self._history:
            self.month_selector.setCurrentIndex(len(self._history) - 1 if follow_latest else min(selected, len(self._history) - 1))
        self.month_selector.blockSignals(False)
        self._render_selected()

    def clear_history(self) -> None:
        self.set_failure_details("")
        self.set_history([])

    def _selected(self) -> MonthlySnapshot | None:
        index = self.month_selector.currentIndex()
        return self._history[index] if 0 <= index < len(self._history) else None

    def _locate_selected_ward(self) -> None:
        if self._entity_selection is None:
            return
        kind, snapshot, record = self._entity_selection
        if snapshot.ward_summary is None or snapshot.ward_summary.membership is None:
            return
        group = {"individual": "individuals", "household": "households", "firm": "firms"}[kind]
        entity_id = getattr(record, f"{kind}_id")
        for identifier, ward_id in getattr(snapshot.ward_summary.membership, group):
            if identifier == entity_id:
                self.ward_requested.emit(ward_id)
                return

    def select_entity_ward(self, ward_id: int) -> None:
        index = self.entity_ward.findData(ward_id)
        if index >= 0:
            self.entity_ward.setCurrentIndex(index)

    def _update_ward_filter(self, snapshot: MonthlySnapshot | None) -> None:
        summary = snapshot.ward_summary if snapshot is not None else None
        selected = self.entity_ward.currentData()
        with QSignalBlocker(self.entity_ward):
            self.entity_ward.clear()
            self.entity_ward.addItem("All wards", None)
            if summary is not None:
                for ward in summary.wards:
                    self.entity_ward.addItem(f"Ward {ward.ward_id}", ward.ward_id)
            self.entity_ward.setCurrentIndex(max(0, self.entity_ward.findData(selected)))
        self.entity_ward.setVisible(summary is not None)

    def _filter_ward_entities(self) -> None:
        snapshot = self._selected()
        selected = self.entity_ward.currentData()
        summary = snapshot.ward_summary if snapshot is not None else None
        membership = summary.membership if summary is not None else None
        notice = ""
        if selected is not None:
            notice = (f"Tables filtered to synthetic Ward {selected} at this close. Headline totals cover all wards."
                      if membership is not None else "Ward membership is unavailable for this published close.")
        self.entity_ward_notice.setText(notice)
        self.entity_ward_notice.setVisible(bool(notice))
        for table, kind, status in (
            (self.people_table, "individuals", snapshot.individual_employment_status if snapshot else ()),
            (self.household_table, "households", ()),
            (self.firm_table, "firms", ()),
        ):
            ids = None
            if selected is not None:
                lookup = getattr(membership, kind) if membership is not None else ()
                ids = {identifier for identifier, ward_id in lookup if ward_id == selected}
            rows = getattr(snapshot, kind) if snapshot is not None else ()
            table.model().set_rows(rows, status, ward_ids=ids)
        self._entity_selection = None
        self.locate_entity_ward.hide()
        self._detail_request = None
        for kind, label in self._details.items():
            label.setText(f"Select a {kind} row to inspect its full identity and available detail.")

    def _update_month(self, index: int) -> None:
        del index
        self._render_selected()

    def set_run_status(self, status: str) -> None:
        self._run_status = status
        self._update_results_notice()

    def _update_results_notice(self) -> None:
        if self._history:
            count = len(self._history)
            self.results_notice.setText(f"{self._run_status.capitalize()} · {count} completed month(s) available to inspect.")
            return
        messages = {
            "uninitialized": "Initialize a simulation to begin collecting monthly results.",
            "initializing": "Preparing the simulation. Monthly results appear after the first month closes.",
            "ready": "Ready. Start or step the simulation to collect the first monthly results.",
            "cancelled": "The run was cancelled before any monthly results were published.",
            "failed": "The run failed before any monthly results were published. See the simulation error.",
        }
        self.results_notice.setText(messages.get(
            self._run_status, "Waiting for the first month to close. The timeline shows the current stage."
        ))

    def _render_selected(self) -> None:
        snapshot = self._selected()
        self._update_results_notice()
        if snapshot is not None and snapshot is self._rendered_snapshot:
            self._update_chart()
            return
        self._rendered_snapshot = snapshot
        self._update_ward_filter(snapshot)
        self._filter_ward_entities()
        self._entity_selection = None
        self.finance_panel.set_month(snapshot.month if snapshot is not None else None,
                                     historical=snapshot is not None and snapshot is not self._history[-1])
        self.scenario_results.clear()
        summary = snapshot.ward_summary if snapshot is not None else None
        self.ward_results.setVisible(summary is not None)
        if summary is not None:
            radius = summary.config.labour_radius_m
            scope = "labour radius disabled" if radius is None else f"labour radius {radius:g} m"
            lines = [f"Synthetic wards · {summary.month:%b %Y} · seed {summary.config.seed} · {scope}",
                     "Ward · people / households / firms / employed residents / jobs / open positions"]
            lines.extend(f"{row.ward_id} · {row.individuals} / {row.households} / {row.firms} / "
                         f"{row.employed_residents} / {row.workplace_jobs} / {row.open_positions}"
                         for row in summary.wards)
            self.ward_results.setText("\n".join(lines))
        else:
            self.ward_results.clear()
        shocks = snapshot.shock_applications if snapshot is not None else ()
        self.shock_detail.setVisible(bool(shocks))
        if shocks:
            with QSignalBlocker(self.shock_number):
                self.shock_number.setMaximum(len(shocks))
                self.shock_number.setValue(1)
            self._select_shock()
        else:
            self.shock_targets.clear()
        if snapshot is None:
            self.people_summary.setText("Run a month to inspect individual and household records.")
            self.firm_summary.setText("Firm results appear after the first month closes.")
            for card in self.cards:
                card.value.setText("—")
                card.caption.setText("No simulation month loaded")
            self.overview_table.setRowCount(0)
            self.diagnostics.setText("Month-close diagnostics are unavailable until a month closes.")
            self.market_table.setRowCount(0)
            self.government_table.setRowCount(0)
            self._update_chart()
            return

        summary = monthly_summary(snapshot)
        production = summary["production_units"]
        sales = summary["sales_units"]
        consumption = summary["consumer_spending_paise"]
        self.firm_summary.setText(
            f"{len(snapshot.firms):,} firms · {production:,} units produced · {sales:,} units sold\n"
            f"Monthly nominal revenue: {_money(summary['firm_revenue_paise'])}"
        )
        income = sum(row.income_paise for row in snapshot.individuals)
        self.people_summary.setText(
            f"{snapshot.population:,} individuals · {len(snapshot.households):,} households · "
            f"{snapshot.employed:,} employed · {snapshot.unemployed:,} unemployed\n"
            f"Monthly individual income: {_money(income)} · Spending: {_money(consumption)}"
        )
        gdp = nominal_output_paise(snapshot)
        gdp_history = [nominal_output_paise(item) for item in self._history[:self.month_selector.currentIndex() + 1]]
        cumulative = sum(value for value in gdp_history if value is not None) if all(
            value is not None for value in gdp_history
        ) else None
        for card, value in zip(self.cards, (f"{production:,}", f"{sales:,}", _money(consumption), f"{snapshot.employed:,} / {snapshot.population:,}"), strict=True):
            card.value.setText(value)
            card.caption.setText(_date_label(snapshot.month))

        _fill_table(self.overview_table, [
            ("Model GDP estimate", "Unavailable" if gdp is None else _money(gdp),
             "Monthly nominal INR: domestic final-good production × model price"),
            ("Cumulative model GDP estimate", "Unavailable" if cumulative is None else _money(cumulative),
             "Sum of nominal monthly output through the selected month"),
            ("Production", f"{production:,}", "Domestic units produced this month"),
            ("Individual income", _money(income), "Monthly nominal INR flow"),
            ("Consumer spending", _money(consumption), "Monthly nominal INR flow"),
            ("Firm closing cash", _money(sum(row.closing_cash_paise for row in snapshot.firms)),
             "Month-end nominal INR stock"),
            ("Population", f"{snapshot.population:,}", "Individuals in this simulation"),
            ("Employment", f"{snapshot.employed:,} employed · {snapshot.unemployed:,} unemployed", "Monthly status count from engine"),
            ("Open vacancies", f"{snapshot.vacancies_open:,}", "Count after monthly execution"),
            ("Total firm revenue", _money(summary["firm_revenue_paise"]), "Monthly nominal INR flow"),
            ("Firm profit metric", _money(summary["firm_profit_paise"]), "Engine definition: revenue minus wage cost"),
            ("Ledger reconciliation", "PASS" if snapshot.ledger_reconciled else "FAIL", "Ledger invariant check for this month"),
            ("Inventory reconciliation", "PASS" if snapshot.inventory_reconciled else "FAIL", "Physical inventory check for this month"),
            ("Failed / rejected events", f"{snapshot.failed_events} / {snapshot.rejected_events}", "Monthly event outcomes"),
        ])
        diagnostics = snapshot.event_diagnostics
        if diagnostics is None:
            self.diagnostics.setText("Event details were not captured for this snapshot.")
        elif not diagnostics:
            self.diagnostics.setText(
                "No failed or rejected events." if not (snapshot.failed_events or snapshot.rejected_events)
                else "Event counts are available above. No detailed records were captured."
            )
        else:
            lines = ["Event details (up to 25 records). Individual event stages are unavailable in these records.",
                     "Engine retry eligibility describes the captured close. Reset is the desktop recovery path."]
            for item in diagnostics:
                lines.append(f"{item.event_type} {item.event_id}: {item.status}, {item.reason}. "
                             f"Journal: {item.transaction_id or 'unavailable'}. "
                             f"Engine retry eligible: {'yes' if item.retry_eligible else 'no'}.")
            self.diagnostics.setText("\n".join(lines))
        desired = dict(snapshot.desired_demand)
        supply = {item.product_id: item.supply_units for item in snapshot.price_observations}
        _fill_table(self.market_table, [
            (str(row.product_id)[:8], row.aggregate_demand_units, row.fulfilled_units, row.unmet_demand_units,
             _money(row.nominal_price_paise), f"{row.real_price_basis_points / 100:.2f}%",
             desired.get(row.product_id, "—"), supply.get(row.product_id, "—"))
            for row in snapshot.markets
        ])
        for index, market in enumerate(snapshot.markets):
            self.market_table.item(index, 0).setToolTip(str(market.product_id))
        actual = snapshot.government_actual
        if actual is None:
            government_rows = [("Government module", "Not enabled", "No government or tax configuration was applied")]
        else:
            government_rows = [
                ("Tax assessed", _money(actual.tax_assessed_paise), "Monthly nominal INR flow"),
                ("Tax collected", _money(actual.tax_collected_paise), "Monthly nominal INR flow"),
                ("Public purchases", _money(actual.purchases_paise), "Monthly nominal INR flow"),
                ("Transfers", _money(actual.transfers_paise), "Monthly nominal INR flow"),
                ("Borrowing", _money(actual.borrowing_paise), "Monthly nominal INR flow"),
                ("Principal repaid", _money(actual.principal_repaid_paise), "Monthly nominal INR flow"),
                ("Interest paid", _money(actual.interest_paid_paise), "Monthly nominal INR flow"),
                ("Opening / closing debt", f"{_money(actual.opening_debt_paise)} / {_money(actual.closing_debt_paise)}", "INR stocks"),
                ("Fiscal balance", _money(actual.fiscal_balance_paise), "Monthly nominal INR flow"),
            ]
        if snapshot.external_trade is not None:
            trade = snapshot.external_trade
            government_rows.extend([
                ("External imports / exports", f"{trade.imports_quantity_units:,} / {trade.exports_quantity_units:,}", "Physical units this month"),
                ("External settlement", f"{trade.foreign_currency_code} {trade.closing_settlement_position_foreign_minor:,}", "Closing external-sector position"),
            ])
        if snapshot.external_trade is not None:
            government_rows.extend([
                ("Import / export values", f"{trade.import_value_foreign_minor} / {trade.export_value_foreign_minor}",
                 f"{trade.foreign_currency_code} minor units"),
                ("Import / export converted values", f"{trade.import_converted_value_paise} / {trade.export_converted_value_paise}",
                 "INR paise"),
            ])
        _fill_table(self.government_table, government_rows)
        scenario_rows = []
        if snapshot.adaptation_enabled:
            scenario_rows.append(f"Committed adaptation changes: {snapshot.adaptation_update_count} (up to 25 shown)")
            scenario_rows.extend(f"{item.individual_id}: {item.previous_value} → {item.new_value} units, {item.reason}"
                                 for item in snapshot.adaptation_updates)
        else:
            scenario_rows.append("Adaptation disabled.")
        self.scenario_results.setText("\n".join(scenario_rows))
        self._update_chart()

    def _select_shock(self):
        shock = self._selected().shock_applications[self.shock_number.value() - 1]
        with QSignalBlocker(self.shock_offset):
            self.shock_offset.setMaximum(max(0, len(shock.target_ids) - 1))
            self.shock_offset.setValue(0)
        self._show_shock()

    def _show_shock(self):
        shock = self._selected().shock_applications[self.shock_number.value() - 1]
        offset = self.shock_offset.value()
        targets = "\n".join(map(str, shock.target_ids[offset:offset + 10]))
        self.shock_targets.setPlainText(
            f"{shock.month:%Y-%m} · {shock.kind.value} · {shock.shock_id} · {shock.magnitude_basis_points:+} bp\n"
            f"Affected: {shock.affected_entity_count}. Up to 10 UUIDs from offset {offset}.\n"
            + (targets or "No affected entity UUIDs recorded.")
        )

    def _trend_value(self, snapshot: MonthlySnapshot, index: int) -> float | None:
        if index == 0:
            return float(sum(row.production_units for row in snapshot.firms))
        if index == 1:
            return float(sum(row.sales_units for row in snapshot.firms))
        if index == 2:
            return sum(row.consumption_paise for row in snapshot.individuals) / 100
        if index == 3:
            return float(snapshot.employed)
        if index == 4:
            return sum(row.revenue_paise for row in snapshot.firms) / 100
        if index == 5:
            return sum(row.profit_paise for row in snapshot.firms) / 100
        if index == 6:
            return sum(row.aggregate_demand_units for row in snapshot.markets)
        if index == 7:
            return sum(row.fulfilled_units for row in snapshot.markets)
        if index == 8:
            return sum(row.unmet_demand_units for row in snapshot.markets)
        if index == 9:
            return (sum(row.nominal_price_paise for row in snapshot.markets) / max(1, len(snapshot.markets))) / 100
        actual = snapshot.government_actual
        return None if actual is None else actual.tax_assessed_paise / 100

    def _update_chart(self, index: int | None = None) -> None:
        index = self.trend_selector.currentIndex() if index is None else index
        index = max(0, index)
        metric = self._TREND_LABELS[index]
        self.chart.title = metric
        self.chart.empty_text = "Monthly history will appear after the first step"
        history = self._history[:self.month_selector.currentIndex() + 1]
        if index == 10 and history and all(item.government_actual is None for item in history):
            self.chart.empty_text = "Wage tax is unavailable for this run"
            history = []
        values = self._trend_cache.setdefault(index, [])
        values.extend(self._trend_value(item, index) for item in history[len(values):])
        self.chart.set_data(
            [_date_label(item.month) for item in history],
            [(metric, values[:len(history)], "#00D9F5")],
        )


class ExperimentDashboard(QWidget):
    """Archive and user experiment comparisons with a separate compute worker."""

    comparison_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._monthly: list[dict[str, str]] = []
        self._scenario_monthly: list[dict[str, str]] = []
        self._per_seed: list[dict[str, str]] = []
        self._summary: list[dict[str, str]] = []
        self._manifest: dict = {}
        self._comparison: dict | None = None
        layout = _scrollable_layout(self)
        layout.setContentsMargins(5, 4, 5, 4)
        layout.setSpacing(8)
        heading = QLabel("M6 synthetic experiment results")
        heading.setObjectName("PanelTitle")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        note = QLabel(
            "Synthetic model comparisons. The original M6 archive is the default. "
            "Select a user experiment source to run a new comparison."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)
        outer = layout
        self.source = QComboBox()
        self.source.addItems(("Original archived M6", "User M6 experiment", "M5 adaptation comparison"))
        outer.addWidget(self.source)
        self.controls = ExperimentControls()
        outer.addWidget(self.controls)
        self.controls.hide()
        self.controls.published.connect(self._job_result)
        self.controls.began.connect(self._job_started)
        self._archive = None
        self._user_results = None
        self._reports = {}
        self.saved_panel = QWidget()
        outer.addWidget(self.saved_panel)
        layout = QVBoxLayout(self.saved_panel)

        selectors = _form()
        self.experiment_selector = QComboBox()
        self.metric_selector = QComboBox()
        self.seed_selector = QComboBox()
        for label, selector in (
            ("Scenario", self.experiment_selector), ("Outcome", self.metric_selector), ("Seed", self.seed_selector),
        ):
            _fit_selector(selector)
            _form_row(selectors, label, selector)
        layout.addLayout(selectors)
        self.experiment_selector.currentIndexChanged.connect(self._scenario_changed)
        self.metric_selector.currentIndexChanged.connect(self._update_view)
        self.seed_selector.currentIndexChanged.connect(self._update_view)

        self.configuration_label = QLabel("Loading saved M6 manifest…")
        self.configuration_label.setObjectName("MutedText")
        self.configuration_label.setWordWrap(True)
        layout.addWidget(self.configuration_label)
        self.integrity_label = QLabel("")
        self.integrity_label.setObjectName("StatusPill")
        self.integrity_label.setWordWrap(True)
        layout.addWidget(self.integrity_label)

        self.summary_table = _table(("Outcome", "Seed count", "Mean difference", "Median", "Range"))
        self.seed_table = _table(("Seed", "Baseline", "Intervention", "Difference"))
        self.month_table = _table(("Month", "Baseline", "Intervention", "Difference"))
        _show_table_rows(self.summary_table, 6)
        _show_table_rows(self.seed_table, 5)
        _show_table_rows(self.month_table, 6)
        self.baseline_chart = HistoryChart("Monthly baseline and intervention")
        self.difference_chart = HistoryChart("Monthly paired difference · intervention minus baseline")
        self.baseline_chart.empty_text = self.difference_chart.empty_text = "No saved monthly observations for this selection"
        self.baseline_chart.setMinimumHeight(165)
        self.difference_chart.setMinimumHeight(150)

        results = QTabWidget()
        summary_page = QWidget()
        summary_layout = QVBoxLayout(summary_page)
        summary_layout.addWidget(self.summary_table)
        summary_layout.addWidget(self.seed_table)
        results.addTab(summary_page, "Descriptive and per-seed")
        monthly_page = QWidget()
        monthly_layout = QVBoxLayout(monthly_page)
        monthly_layout.addWidget(self.baseline_chart)
        monthly_layout.addWidget(self.difference_chart)
        monthly_layout.addWidget(self.month_table)
        results.addTab(monthly_page, "Monthly comparisons")
        layout.addWidget(results, 1)
        self.m5_panel = QWidget()
        m5_layout = QVBoxLayout(self.m5_panel)
        self.m5_summary = EconomicDashboard._readout()
        self.m5_month = QComboBox()
        self.m5_detail = EconomicDashboard._readout()
        for widget in (self.m5_summary, self.m5_month, self.m5_detail):
            m5_layout.addWidget(widget)
        outer.addWidget(self.m5_panel)
        self.m5_panel.hide()
        self.m5_month.currentIndexChanged.connect(self._m5_selection)
        self._load_saved_results()
        self.source.currentIndexChanged.connect(self._source_changed)

    def _scenario_changed(self, *_args) -> None:
        experiment_id = self.experiment_selector.currentData()
        metrics = sorted({row["metric"] for row in self._summary if row.get("experiment_id") == experiment_id})
        selected = self.metric_selector.currentData()
        self.metric_selector.blockSignals(True)
        self.metric_selector.clear()
        for metric in metrics:
            self.metric_selector.addItem(metric, metric)
        if selected in metrics:
            self.metric_selector.setCurrentIndex(metrics.index(selected))
        self.metric_selector.blockSignals(False)
        self.metric_selector.setToolTip(self.metric_selector.currentText())
        self._update_view()

    def _load_saved_results(self) -> None:
        try:
            self._archive = load_m6_results(M6_OUTPUT)
        except (OSError, ValueError, KeyError) as error:
            self.configuration_label.setText(f"Saved M6 results unavailable: {error}")
            self.integrity_label.setText("No experiment data loaded")
            return
        self._apply_results(self._archive)

    def _job_started(self):
        self._reports.pop(self.controls.kind, None)
        if self.controls.kind == "M6":
            self._user_results = None
        self._source_changed()

    def _job_result(self, report, files):
        self._reports[report["kind"]] = report
        if report["kind"] == "M6":
            self._user_results = files
        self._source_changed()

    def _source_changed(self):
        source = self.source.currentIndex()
        self.controls.setVisible(source != 0)
        self.controls.select_kind("M5" if source == 2 else "M6")
        data = self._archive if source == 0 else self._user_results if source == 1 else None
        self.saved_panel.setVisible(source == 0 or (source == 1 and data is not None))
        self.m5_panel.setVisible(source == 2)
        self._comparison = None
        if data is not None:
            self._apply_results(data)
        if source == 2:
            report = self._reports.get("M5", {})
            self.m5_summary.setText(
                f"M5 {report.get('status', 'ready')}. Seeds: {report.get('seeds', ())}. "
                f"Matched initialization: {report.get('initial_conditions_matched', 'unavailable')}. "
                "The within-model comparison describes one seed."
            )
            self.m5_month.clear()
            for record in report.get("months", []):
                self.m5_month.addItem(record["month"].strftime("%Y-%m"))
            self._m5_selection()
        self.comparison_changed.emit(self.comparison is not None)

    def _m5_selection(self):
        rows = self._reports.get("M5", {}).get("months", [])
        index = self.m5_month.currentIndex()
        if not 0 <= index < len(rows):
            self.m5_detail.clear()
            return
        row = rows[index]
        lines = [
            f"Control demand: {row['control']}", f"Adaptive demand: {row['adaptive']}",
            f"Fulfilled difference: {row['fulfilled_difference']} units",
            f"Committed updates: {len(row['updates'])} (up to 25 shown)",
        ]
        report = self._reports["M5"]
        for key, title in (("adaptation_triggered", "Adaptation triggered"),
                           ("parameter_trajectory_differs", "Parameter trajectory differs"),
                           ("economic_trajectory_differs", "Economic trajectory differs")):
            if key in report:
                lines.append(f"{title}: {'yes' if report[key] else 'no'} across the comparison.")
        lines.extend(f"{item['individual_id']}: {item['previous_value']} → {item['new_value']} units "
                     f"(bounds {item['minimum_value']}–{item['maximum_value']}, rule {item['rule_version']}). "
                     f"Evidence month {item['observation_month']:%Y-%m}, desired / affordable / fulfilled "
                     f"{item['desired_units']} / {item['affordable_units']} / {item['fulfilled_units']} units. {item['reason']}"
                     for item in row["updates"][:25])
        self.m5_detail.setText("\n".join(lines))

    def _apply_results(self, data) -> None:
        self._manifest, self._monthly, self._per_seed, self._summary, self._scenario_monthly = data
        experiments = self._manifest.get("experiments", [])
        self.experiment_selector.clear()
        added_experiments: set[str] = set()
        for experiment in experiments:
            experiment_id = experiment.get("experiment_id", "")
            if not experiment_id or experiment_id in added_experiments:
                continue
            added_experiments.add(experiment_id)
            self.experiment_selector.addItem(
                experiment_id,
                experiment_id,
            )
        self.metric_selector.clear()
        experiment_id = self.experiment_selector.currentData()
        metrics = sorted({row["metric"] for row in self._summary if row.get("experiment_id") == experiment_id})
        for metric in metrics:
            self.metric_selector.addItem(metric, metric)
        self.seed_selector.clear()
        self.seed_selector.addItem("All seeds · mean", None)
        for seed in self._manifest.get("seeds", []):
            self.seed_selector.addItem(str(seed), str(seed))
        config = self._manifest.get("base_economy_config", {})
        self.configuration_label.setText(
            f"Saved configuration: {config.get('population', '—')} individuals · "
            f"{config.get('firm_count', '—')} firms · {config.get('positions_per_firm', '—')} positions/firm · "
            f"{self._manifest.get('months', '—')} months · seeds {', '.join(map(str, self._manifest.get('seeds', [])))}. "
            "Amounts in the files use integer paise; displayed money values are converted to INR."
        )
        self.integrity_label.setText(self._integrity_summary())
        self._scenario_changed()

    def _integrity_summary(self) -> str:
        checks: dict[tuple[str, str], dict[str, bool]] = defaultdict(dict)
        months_by_arm: dict[tuple[str, str, str], set[str]] = defaultdict(set)
        required = {"ledger_reconciled", "inventory_reconciled", "failed_events", "rejected_events"}
        incomplete = "Integrity columns are not complete in the saved experiment files"
        for row in self._scenario_monthly:
            try:
                checks_for_row = {
                    "ledger_reconciled": row.get("ledger_reconciled", "").casefold() == "true",
                    "inventory_reconciled": row.get("inventory_reconciled", "").casefold() == "true",
                    "failed_events": int(row.get("failed_events", "-1")) == 0,
                    "rejected_events": int(row.get("rejected_events", "-1")) == 0,
                }
            except ValueError:
                checks_for_row = {metric: False for metric in required}
            key = (row.get("experiment_id", ""), row.get("seed", ""))
            arm = (*key, row.get("arm", ""))
            month = row.get("month", "")
            if not month or month in months_by_arm[arm]:
                return incomplete
            months_by_arm[arm].add(month)
            for metric, passed in checks_for_row.items():
                checks[key][metric] = checks[key].get(metric, True) and passed
        pairs = {(item.get("experiment_id"), str(seed)) for item in self._manifest.get("experiments", [])
                 for seed in self._manifest.get("seeds", [])}
        expected_arms = {(*pair, arm) for pair in pairs for arm in ("baseline", "intervention")}
        if not pairs or months_by_arm.keys() != expected_arms:
            return incomplete
        if any(len(months_by_arm[(*pair, "baseline")]) != self._manifest.get("months")
               or months_by_arm[(*pair, "baseline")] != months_by_arm[(*pair, "intervention")] for pair in pairs):
            return incomplete
        pair_count = len(pairs)
        reconcile_metrics = {"ledger_reconciled", "inventory_reconciled"}
        event_metrics = {"failed_events", "rejected_events"}
        valid_count = sum(all(checks[pair].get(metric, False) for metric in reconcile_metrics) for pair in checks)
        zero_event_count = sum(all(checks[pair].get(metric, False) for metric in event_metrics) for pair in checks)
        return (f"Saved monthly checks: {valid_count}/{pair_count} pairs reconcile; "
                f"{zero_event_count}/{pair_count} have zero failed/rejected events")

    @property
    def comparison(self) -> dict | None:
        """Export data for the current view, captured before a save dialog opens."""
        source = self.source.currentIndex()
        if source == 2:
            return self._reports.get("M5")
        if source == 1 and "M6" in self._reports:
            return {**(self._comparison or {}), "experiment_provenance": self._reports["M6"]}
        return self._comparison

    @staticmethod
    def _metric_unit(metric: str) -> tuple[str, str]:
        if metric.endswith("nominal_price_paise"):
            return "paise per unit", "INR per unit"
        if metric.endswith("_paise"):
            return "paise", "INR"
        if metric.endswith("_basis_points"):
            return "basis points", "basis points"
        if metric in {"employed", "unemployed"}:
            return "people", "people"
        return "physical units", "physical units"

    @staticmethod
    def _number(value: str) -> Decimal | None:
        try:
            parsed = Decimal(value)
            return parsed if parsed.is_finite() else None
        except (TypeError, ValueError, ArithmeticError):
            return None

    @staticmethod
    def _format(value: str | Decimal | None, metric: str) -> str:
        if value is None or value == "":
            return "—"
        try:
            number = Decimal(str(value))
        except (ValueError, ArithmeticError):
            return str(value)
        if metric.endswith("_paise"):
            if number == number.to_integral_value():
                return _money(int(number))
            return f"₹{number / Decimal(100):,.4f}"
        if number == number.to_integral_value():
            return f"{int(number):,}"
        return f"{number:,.2f}"

    def _update_view(self, *_args) -> None:
        experiment_id = self.experiment_selector.currentData()
        metric = self.metric_selector.currentData()
        if not experiment_id or not metric:
            self._comparison = None
            self.comparison_changed.emit(False)
            return
        scenario_runs = [item for item in self._manifest.get("experiments", [])
                         if item.get("experiment_id") == experiment_id]
        experiment_settings = scenario_runs[0] if scenario_runs else {}
        shock_descriptions = []
        for shock in experiment_settings.get("intervention_settings", {}).get("shocks", []):
            magnitude = Decimal(shock.get("magnitude_basis_points", 0)) / 100
            shock_descriptions.append(
                f"{shock.get('kind', 'shock')} {magnitude:+.2f}% from {shock.get('start_month', '—')} "
                f"for {shock.get('duration_months', '—')} months"
            )
        intervention_government = experiment_settings.get("intervention_settings", {}).get("government")
        if intervention_government:
            tax = Decimal(intervention_government.get("wage_tax_rate_basis_points", 0)) / 100
            shock_descriptions.append(f"wage tax rate {tax:.2f}%")
        intervention_text = "; ".join(shock_descriptions) or "No intervention override is recorded"
        config = self._manifest.get("base_economy_config", {})
        self.configuration_label.setText(
            f"Saved configuration: {config.get('population', '—')} individuals · "
            f"{config.get('firm_count', '—')} firms · {config.get('positions_per_firm', '—')} positions/firm · "
            f"{self._manifest.get('months', '—')} months · seeds {', '.join(map(str, self._manifest.get('seeds', [])))}. "
            f"Question: {experiment_settings.get('question', 'Not recorded')}. Treatment: {intervention_text}. "
            "Source CSV values are integer paise; displayed money values are converted to INR."
        )
        summary = [row for row in self._summary if row.get("experiment_id") == experiment_id]
        _fill_table(self.summary_table, [
            (row["metric"], row.get("seed_count", "—"), self._format(row.get("mean_difference"), row["metric"]),
             self._format(row.get("median_difference"), row["metric"]),
             f"{self._format(row.get('minimum_difference'), row['metric'])} to {self._format(row.get('maximum_difference'), row['metric'])}")
            for row in summary
        ])

        seed_rows = [row for row in self._per_seed if row.get("experiment_id") == experiment_id and row.get("metric") == metric]
        _fill_table(self.seed_table, [
            (row.get("seed", ""), self._format(row.get("baseline"), metric),
             self._format(row.get("intervention"), metric), self._format(row.get("difference"), metric))
            for row in seed_rows
        ])

        monthly_metric = metric.removeprefix("12m_").removeprefix("month12_")
        source_unit, chart_unit = self._metric_unit(monthly_metric)
        selected_seed = self.seed_selector.currentData()
        monthly = [row for row in self._monthly
                   if row.get("experiment_id") == experiment_id and row.get("metric") == monthly_metric
                   and (selected_seed is None or row.get("seed") == selected_seed)]
        grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in monthly:
            grouped[row.get("month", "")].append(row)
        months = sorted(grouped)
        baseline: list[float | None] = []
        intervention: list[float | None] = []
        differences: list[float | None] = []
        table_rows = []
        monthly_comparison = []
        scale = 100 if monthly_metric.endswith("_paise") else 1
        for month in months:
            rows = grouped[month]
            values = {}
            for field in ("baseline", "intervention", "difference"):
                parsed = [number for row in rows if (number := self._number(row.get(field, ""))) is not None]
                values[field] = sum(parsed, Decimal(0)) / len(parsed) if parsed else None
            for field, series in (("baseline", baseline), ("intervention", intervention), ("difference", differences)):
                value = values[field]
                series.append(float(value / scale) if value is not None else None)
            label = datetime.fromisoformat(month).strftime("%b %Y") if month else ""
            table_rows.append((label, *(self._format(value, monthly_metric) for value in values.values())))
            monthly_comparison.append({"month": month, "seed_count": len(rows), **values})
        self.baseline_chart.title = f"{monthly_metric.replace('_', ' ').capitalize()} ({chart_unit})"
        self.difference_chart.title = f"Intervention minus baseline ({chart_unit})"
        self.baseline_chart.set_data([
            datetime.fromisoformat(item).strftime("%b") if item else "" for item in months
        ], [
            ("Baseline", baseline, "#00D9F5"),
            ("Intervention", intervention, "#B858FF"),
        ])
        self.difference_chart.set_data([
            datetime.fromisoformat(item).strftime("%b") if item else "" for item in months
        ], [("Intervention − baseline", differences, "#00E6B8")])
        _fill_table(self.month_table, table_rows)
        self._comparison = {
            "schema_version": 1,
            "source": "UrbanSim M6 saved synthetic paired experiments",
            "source_files": ["m6_manifest.json", "m6_descriptive_summary.csv", "m6_per_seed_paired_differences.csv",
                             "m6_monthly_paired_differences.csv", f"{experiment_id}_monthly.csv"],
            "scenario": experiment_id,
            "question": experiment_settings.get("question"),
            "paired_run_configurations": scenario_runs,
            "base_economy_config": config,
            "manifest_format_version": self._manifest.get("format_version"),
            "software_versions": sorted({row["software_version"] for row in self._scenario_monthly
                                         if row.get("experiment_id") == experiment_id and row.get("software_version")}),
            "months": self._manifest.get("months"),
            "seeds": self._manifest.get("seeds", []),
            "selected_monthly_seed": int(selected_seed) if selected_seed is not None else None,
            "monthly_aggregation": "selected seed" if selected_seed is not None else "arithmetic mean across available seeds",
            "outcome": metric,
            "monthly_metric": monthly_metric,
            "unit": source_unit,
            "difference_definition": "intervention minus baseline",
            "integrity_summary": self.integrity_label.text(),
            "descriptive_summary": next((row for row in summary if row.get("metric") == metric), None),
            "per_seed": seed_rows,
            "monthly_comparison": monthly_comparison,
        }
        self.comparison_changed.emit(True)
