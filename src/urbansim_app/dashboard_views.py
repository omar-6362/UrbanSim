"""Qt-native simulation configuration, history dashboards and M6 views."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import replace
from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from urbansim.economy.model import EconomyConfig, GovernmentConfig
from urbansim_app.data_paths import DATA_ROOT
from urbansim_app.exports import monthly_summary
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
    result.verticalHeader().setDefaultSectionSize(result.fontMetrics().height() + 10)
    result.horizontalHeader().setStretchLastSection(True)
    result.resizeColumnsToContents()
    return result


def _show_table_rows(table: QTableWidget, rows: int) -> None:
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


class ConfigurationPanel(QWidget):
    """Validated controls mapped only to fields supported by the engine."""

    initialize_requested = Signal(object, object)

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
        layout.addWidget(population_group)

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
        layout.addWidget(economic_group)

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
        layout.addWidget(government_group)

        self.configuration_summary = QLabel(self._summary(defaults, None))
        self.configuration_summary.setObjectName("ConfigurationSummary")
        self.configuration_summary.setWordWrap(True)
        layout.addWidget(self.configuration_summary)
        self.active_configuration = QLabel("No simulation is initialized.")
        self.active_configuration.setObjectName("ActiveConfiguration")
        self.active_configuration.setWordWrap(True)
        layout.addWidget(self.active_configuration)
        self.initialize_button = QPushButton("Initialize simulation")
        self.initialize_button.setObjectName("PrimaryButton")
        self.initialize_button.clicked.connect(self._initialize)
        layout.addWidget(self.initialize_button)
        layout.addStretch(1)

    @staticmethod
    def _integer(value: int, minimum: int, maximum: int) -> QSpinBox:
        widget = IntegerInput()
        widget.setRange(minimum, maximum)
        widget.setValue(value)
        widget.setGroupSeparatorShown(True)
        return widget

    @staticmethod
    def _money_input(paise: int) -> QDoubleSpinBox:
        widget = DecimalInput()
        widget.setRange(0.01, 100_000_000)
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
        )
        government = None
        if self.government_enabled.isChecked():
            rate_basis_points = int(Decimal(str(self.tax_rate.value())) * 100)
            government = GovernmentConfig(wage_tax_rate_basis_points=rate_basis_points)
        return config, government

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
        try:
            config, government = self.configuration()
        except (TypeError, ValueError) as error:
            self.configuration_summary.setText(f"Configuration error: {error}")
            return
        self.configuration_summary.setText(self._summary(config, government))
        self.initialize_requested.emit(config, government)

    def set_active_configuration(
        self,
        config: EconomyConfig,
        government: GovernmentConfig | None,
    ) -> None:
        self.active_configuration.setText(f"Active in-memory run — {self._summary(config, government)}")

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
    def __init__(self) -> None:
        super().__init__()
        self._layout = _scrollable_layout(self)
        self._layout.setSpacing(10)
        self.notice = QLabel("Preparing the local M4 infrastructure records…")
        self.notice.setWordWrap(True)
        self._layout.addWidget(self.notice)

    def show_error(self, message: str) -> None:
        self.notice.setText(f"M4 infrastructure unavailable. {message}")

    def show_coverage(self, coverage: tuple) -> None:
        counts, wards = coverage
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
        painter.setPen(QColor("#8FA4BD"))
        painter.drawText(rect.left(), rect.top() + 13, self.title)
        all_values = [value for _, values, _ in self.series for value in values if value is not None]
        if not self.x_labels or not all_values:
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.empty_text)
            return

        plot = rect.adjusted(46, 29, -12, -27)
        low = min(0.0, min(all_values))
        high = max(1.0, max(all_values))
        if high == low:
            high = low + 1.0
        padding = (high - low) * 0.08
        low -= padding
        high += padding
        grid_pen = QPen(QColor(88, 112, 143, 70), 1, Qt.PenStyle.DashLine)
        painter.setPen(grid_pen)
        for index in range(5):
            y = plot.top() + index * plot.height() / 4
            painter.drawLine(int(plot.left()), int(y), int(plot.right()), int(y))
            label = high - index * (high - low) / 4
            painter.setPen(QColor("#8FA4BD"))
            painter.drawText(int(rect.left()), int(y + 4), f"{label:,.0f}")
            painter.setPen(grid_pen)
        x_count = max(1, len(self.x_labels) - 1)
        for label_index in sorted({0, len(self.x_labels) // 2, len(self.x_labels) - 1}):
            x = plot.left() + label_index * plot.width() / x_count
            painter.setPen(QColor("#8FA4BD"))
            painter.drawText(int(x - 28), int(plot.bottom() + 18), self.x_labels[label_index])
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
            painter.setPen(color)
            painter.drawText(int(legend_x), int(rect.bottom()), label)


class EconomicDashboard(QWidget):
    """Historical view over immutable MonthlyMetrics projections."""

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
        self._rendered_snapshot = None
        self.tabs = QTabWidget()
        self.overview_table = _table(("Indicator", "Value", "Definition / unit"))
        self.people_table = _table(("Individual", "Employment status", "Income · INR flow", "Consumption · INR flow", "Net saving · INR flow", "Closing cash · INR stock"))
        self.household_table = _table(("Household", "Members", "Contributions · INR flow", "Shared expenses · INR flow", "Closing cash · INR stock"))
        self.firm_table = _table(("Firm", "Production · units", "Sales · units", "Inventory · units stock", "Revenue · INR flow", "Wages · INR flow", "Profit metric · INR"))
        self.market_table = _table(("Product", "Affordable demand · units", "Fulfilled · units", "Unmet · units", "Nominal price · INR/unit", "Real price · % of reference"))
        self.government_table = _table(("Indicator", "Value", "Definition / unit"))
        self.tabs.addTab(self.overview_table, "Overview and integrity")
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
        self.tabs.addTab(firms_page, "Firms")
        self.tabs.addTab(self.market_table, "Market")
        self.tabs.addTab(self.government_table, "Government and finance")
        layout.addWidget(self.tabs, 1)
        self._render_selected()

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
        self._history = list(history)
        selected = self.month_selector.currentIndex()
        self.month_selector.blockSignals(True)
        self.month_selector.clear()
        for index, snapshot in enumerate(self._history):
            self.month_selector.addItem(f"Month {index + 1} · {_date_label(snapshot.month)}", index)
        if self._history:
            self.month_selector.setCurrentIndex(len(self._history) - 1 if follow_latest else min(selected, len(self._history) - 1))
        self.month_selector.blockSignals(False)
        self._render_selected()

    def clear_history(self) -> None:
        self.set_history([])

    def _selected(self) -> MonthlySnapshot | None:
        index = self.month_selector.currentIndex()
        return self._history[index] if 0 <= index < len(self._history) else None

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
        if snapshot is None:
            self.people_summary.setText("Run a month to inspect individual and household records.")
            self.firm_summary.setText("Firm results appear after the first month closes.")
            for card in self.cards:
                card.value.setText("—")
                card.caption.setText("No simulation month loaded")
            self.overview_table.setRowCount(0)
            self.people_table.setRowCount(0)
            self.household_table.setRowCount(0)
            self.firm_table.setRowCount(0)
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
        status_by_person = dict(snapshot.individual_employment_status)
        _fill_table(self.people_table, [
            (str(row.individual_id)[:8], status_by_person.get(str(row.individual_id), "unavailable"),
             _money(row.income_paise), _money(row.consumption_paise), _money(row.net_saving_paise), _money(row.closing_cash_paise))
            for row in snapshot.individuals
        ])
        _fill_table(self.household_table, [
            (str(row.household_id)[:8], row.active_members, _money(row.contributions_paise), _money(row.shared_expenses_paise), _money(row.closing_cash_paise))
            for row in snapshot.households
        ])
        _fill_table(self.firm_table, [
            (str(row.firm_id)[:8], row.production_units, row.sales_units, row.closing_inventory_units,
             _money(row.revenue_paise), _money(row.wage_cost_paise), _money(row.profit_paise))
            for row in snapshot.firms
        ])
        _fill_table(self.market_table, [
            (str(row.product_id)[:8], row.aggregate_demand_units, row.fulfilled_units, row.unmet_demand_units,
             _money(row.nominal_price_paise), f"{row.real_price_basis_points / 100:.2f}%")
            for row in snapshot.markets
        ])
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
        _fill_table(self.government_table, government_rows)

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
        metric = self._TREND_LABELS[max(0, index)]
        self.chart.title = metric
        self.chart.empty_text = "Monthly history will appear after the first step"
        history = self._history
        if index == 10 and history and all(item.government_actual is None for item in history):
            self.chart.empty_text = "Wage tax is unavailable for this run"
            history = []
        self.chart.set_data(
            [_date_label(item.month) for item in history],
            [(metric, [self._trend_value(item, index) for item in history], "#00D9F5")],
        )


class ExperimentDashboard(QWidget):
    """Read-only view over the already generated M6 CSV and manifest files."""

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
            "Saved model scenarios only. These are not empirical Bengaluru estimates, "
            "welfare measurements or policy recommendations. Results load from disk; this view never reruns M6."
        )
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        layout.addWidget(note)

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
        self._load_saved_results()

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
            with (M6_OUTPUT / "m6_manifest.json").open(encoding="utf-8") as file:
                manifest = json.load(file)
            self._manifest = manifest
            for attribute, filename in (
                ("_monthly", "m6_monthly_paired_differences.csv"),
                ("_per_seed", "m6_per_seed_paired_differences.csv"),
                ("_summary", "m6_descriptive_summary.csv"),
            ):
                with (M6_OUTPUT / filename).open(encoding="utf-8-sig", newline="") as file:
                    setattr(self, attribute, list(csv.DictReader(file)))
            scenario_ids = {item.get("experiment_id", "") for item in manifest.get("experiments", [])}
            scenario_rows = []
            for scenario_id in sorted(scenario_ids):
                with (M6_OUTPUT / f"{scenario_id}_monthly.csv").open(encoding="utf-8-sig", newline="") as file:
                    scenario_rows.extend(csv.DictReader(file))
            self._scenario_monthly = scenario_rows
        except (OSError, ValueError, KeyError) as error:
            self.configuration_label.setText(f"Saved M6 results unavailable: {error}")
            self.integrity_label.setText("No experiment data loaded")
            return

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
