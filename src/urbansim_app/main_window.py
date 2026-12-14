"""Main window and the UrbanSim desktop layout shell."""

from __future__ import annotations

from pathlib import Path
from datetime import UTC, datetime
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from time import monotonic

from PySide6.QtCore import Qt, QSignalBlocker, QStandardPaths, QThread, QTimer
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from urbansim_app.dashboard_views import ConfigurationPanel, EconomicDashboard, ExperimentDashboard, InfrastructurePanel
from urbansim_app.exports import json_text, save_export, simulation_export, ward_metrics
from urbansim_app.data_paths import DATA_ROOT
from urbansim_app.diagnostics import Check, DiagnosticsDialog, environment_checks
from urbansim_app.map_widget import MapWorkspace, WEBENGINE_IMPORT_ERROR
from urbansim_app.module_settings import RunModules
from urbansim_app.simulation_worker import MonthlySnapshot, SimulationWorker
from urbansim_app.theme import ThemeName, apply_theme


NAVIGATION_ITEMS = (
    "Overview",
    "Economy",
    "Agents and households",
    "Businesses and institutions",
    "Infrastructure",
    "Experiments",
    "Configuration",
)


class MainWindow(QMainWindow):
    """Resizable desktop shell with a map that works before simulation setup."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("UrbanSimMainWindow")
        self.setWindowTitle("UrbanSim")
        self.setMinimumSize(960, 600)
        self._theme: ThemeName = "dark"
        self._navigation_buttons: dict[str, QPushButton] = {}
        self._selected_feature: dict | None = None
        self._selected_ward_summary = None
        self._simulation_history: list[MonthlySnapshot] = []
        self._sale_failure_capture = None
        self._simulation_config = None
        self._government_config = None
        self._modules = RunModules()
        self._finance_records = {}
        self._export_pool = None
        self._pending_export = None
        self._diagnostic_future = None
        self._diagnostics_dialog = None
        self._export_directory = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
        self._simulation_status = "uninitialized"
        self._shutting_down = False

        self._build_sidebar_actions()
        self._build_menus()
        self._build_layout()
        available = self.screen().availableGeometry()
        self.resize(min(1440, available.width() - 32), min(860, available.height() - 48))
        self._build_simulation_worker()
        self._clear_feature_details()
        self.statusBar().showMessage("Offline Bengaluru South map · simulation not initialized")

    def _build_sidebar_actions(self) -> None:
        self.toggle_left_action = QAction("Show navigation sidebar", self)
        self.toggle_left_action.setCheckable(True)
        self.toggle_left_action.setChecked(True)
        self.toggle_left_action.toggled.connect(self._set_left_sidebar_visible)

        self.toggle_right_action = QAction("Show inspector sidebar", self)
        self.toggle_right_action.setCheckable(True)
        self.toggle_right_action.setChecked(True)
        self.toggle_right_action.toggled.connect(self._set_right_sidebar_visible)

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        self.export_history_action = file_menu.addAction("Export simulation history…", self._export_history)
        self.export_month_action = file_menu.addAction("Export selected month…", self._export_month)
        self.export_experiment_action = file_menu.addAction("Export experiment comparison…", self._export_experiment)
        file_menu.addAction("Export accepted configuration…", self._export_effective_configuration)
        file_menu.addAction("Export current inspection…", self._export_inspection)
        self.export_sale_failure_action = file_menu.addAction("Export sale failure…", self._export_sale_failure)
        self.export_sale_failure_action.setEnabled(False)
        for action in (self.export_history_action, self.export_month_action, self.export_experiment_action):
            action.setEnabled(False)
        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self.toggle_left_action)
        view_menu.addAction(self.toggle_right_action)

        appearance_menu = self.menuBar().addMenu("&Appearance")
        theme_group = QActionGroup(self)
        theme_group.setExclusive(True)
        self.dark_theme_action = QAction("Dark theme", self, checkable=True)
        self.light_theme_action = QAction("Light theme", self, checkable=True)
        self.dark_theme_action.setChecked(True)
        theme_group.addAction(self.dark_theme_action)
        theme_group.addAction(self.light_theme_action)
        appearance_menu.addActions((self.dark_theme_action, self.light_theme_action))
        self.dark_theme_action.triggered.connect(lambda: self.set_theme("dark"))
        self.light_theme_action.triggered.connect(lambda: self.set_theme("light"))

        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction("Diagnostics…", self._show_diagnostics)
        about_action = QAction("About UrbanSim", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_layout(self) -> None:
        self.content_splitter = QSplitter(Qt.Orientation.Vertical)
        self.content_splitter.setObjectName("ContentSplitter")
        self.content_splitter.setChildrenCollapsible(False)

        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.workspace_splitter.setObjectName("WorkspaceSplitter")
        self.workspace_splitter.setChildrenCollapsible(False)
        self.workspace_splitter.setHandleWidth(4)

        self.left_sidebar = self._build_left_sidebar()
        self.central_workspace = self._build_workspace()
        self.right_sidebar = self._build_right_sidebar()
        self.workspace_splitter.addWidget(self.left_sidebar)
        self.workspace_splitter.addWidget(self.central_workspace)
        self.workspace_splitter.addWidget(self.right_sidebar)
        self.workspace_splitter.setStretchFactor(0, 0)
        self.workspace_splitter.setStretchFactor(1, 1)
        self.workspace_splitter.setStretchFactor(2, 0)
        self.workspace_splitter.setSizes([240, 924, 268])

        self.timeline = self._build_timeline()
        self.content_splitter.addWidget(self.workspace_splitter)
        self.content_splitter.addWidget(self.timeline)
        self.content_splitter.setStretchFactor(0, 1)
        self.content_splitter.setStretchFactor(1, 0)
        self.content_splitter.setSizes([690, 166])
        self.setCentralWidget(self.content_splitter)

    def _sidebar_button(self, action: QAction, arrow: Qt.ArrowType, label: str) -> QToolButton:
        button = QToolButton()
        button.setObjectName("SidebarArrow")
        button.setArrowType(arrow)
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.clicked.connect(action.trigger)
        return button

    def _build_left_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("Sidebar")
        panel.setMinimumWidth(238)
        panel.setMaximumWidth(390)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(9)

        heading = QHBoxLayout()
        title = QLabel("NAVIGATION")
        title.setObjectName("Kicker")
        self.collapse_left_button = self._sidebar_button(
            self.toggle_left_action, Qt.ArrowType.LeftArrow, "Collapse navigation sidebar",
        )
        heading.addWidget(title)
        heading.addStretch(1)
        heading.addWidget(self.collapse_left_button)
        layout.addLayout(heading)

        brand = QLabel("UrbanSim")
        brand.setObjectName("ApplicationTitle")
        layout.addWidget(brand)
        subtitle = QLabel("URBAN ECONOMY · BENGALURU")
        subtitle.setObjectName("MutedText")
        subtitle.setStyleSheet("font-size: 8pt; letter-spacing: 1px;")
        layout.addWidget(subtitle)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setObjectName("SidebarRule")
        layout.addWidget(separator)

        scroll = QScrollArea()
        scroll.setObjectName("PanelScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        navigation = QWidget()
        navigation_layout = QVBoxLayout(navigation)
        navigation_layout.setContentsMargins(0, 0, 0, 0)
        navigation_layout.setSpacing(6)
        self.navigation_group = QButtonGroup(panel)
        self.navigation_group.setExclusive(True)
        for index, item in enumerate(NAVIGATION_ITEMS):
            button = QPushButton(item)
            button.setObjectName("NavigationButton")
            button.setCheckable(True)
            button.setMinimumHeight(39)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda checked=False, name=item: self._select_navigation(name))
            self.navigation_group.addButton(button, index)
            navigation_layout.addWidget(button)
            self._navigation_buttons[item] = button
        self._navigation_buttons["Overview"].setChecked(True)

        navigation_layout.addStretch(1)
        scroll.setWidget(navigation)
        layout.addWidget(scroll, 1)
        return panel

    def _build_workspace(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("Workspace")
        panel.setMinimumWidth(470)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        self.expand_left_button = self._sidebar_button(
            self.toggle_left_action, Qt.ArrowType.RightArrow, "Expand navigation sidebar",
        )
        self.expand_left_button.hide()
        top_bar.addWidget(self.expand_left_button)
        self.section_label = QLabel("OVERVIEW")
        self.section_label.setObjectName("Kicker")
        self.workspace_title = QLabel("Geographical workspace")
        self.workspace_title.setObjectName("PanelTitle")
        self.workspace_title.setWordWrap(True)
        title_stack = QVBoxLayout()
        title_stack.setSpacing(3)
        title_stack.addWidget(self.section_label)
        title_stack.addWidget(self.workspace_title)
        top_bar.addLayout(title_stack)
        top_bar.addStretch(1)

        self.theme_button = QPushButton("☼  Light theme")
        self.theme_button.setObjectName("ThemeButton")
        self.theme_button.setToolTip("Switch between dark and light themes")
        self.theme_button.clicked.connect(self._toggle_theme)
        top_bar.addWidget(self.theme_button)

        self.map_status = QLabel("OFFLINE MAP · M4 PILOT")
        self.map_status.setObjectName("StatusPill")
        top_bar.addWidget(self.map_status)
        self.expand_right_button = self._sidebar_button(
            self.toggle_right_action, Qt.ArrowType.LeftArrow, "Expand inspector sidebar",
        )
        self.expand_right_button.hide()
        top_bar.addWidget(self.expand_right_button)
        layout.addLayout(top_bar)

        self.map_widget = MapWorkspace(self)
        self.map_widget.feature_selected.connect(self._show_feature_details)
        self.map_widget.selection_cleared.connect(self._clear_feature_details)
        self.map_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding,
        )
        self.workspace_stack = QStackedWidget()
        self.workspace_stack.setObjectName("WorkspacePages")
        self.workspace_stack.addWidget(self.map_widget)
        self.infrastructure = InfrastructurePanel()
        self.map_widget.infrastructure_ready.connect(self.infrastructure.show_coverage)
        self.map_widget.infrastructure_failed.connect(self.infrastructure.show_error)
        self.infrastructure.spatial_requested.connect(self.map_widget.request_lookup)
        self.map_widget.lookup_ready.connect(self.infrastructure.show_spatial_result)
        if self.map_widget.web_view is None:
            self.infrastructure.show_error("Install the desktop map dependencies.")
        self.workspace_stack.addWidget(self.infrastructure)
        self.dashboard = EconomicDashboard()
        self.workspace_stack.addWidget(self.dashboard)
        self.experiment_dashboard = ExperimentDashboard()
        self.export_experiment_action.setEnabled(self.experiment_dashboard.comparison is not None)
        self.experiment_dashboard.comparison_changed.connect(self.export_experiment_action.setEnabled)
        self.workspace_stack.addWidget(self.experiment_dashboard)
        self.configuration_panel = ConfigurationPanel()
        self.configuration_panel.run_requested.connect(self._initialize_simulation)
        self.experiment_dashboard.controls.config_provider = lambda: self.configuration_panel.configuration()[0]
        self.experiment_dashboard.controls.can_start = lambda: self._simulation_status not in {
            "running", "pausing", "initializing", "cancelling"
        } and not self._simulation_worker.is_waiting_in_month()
        self.workspace_stack.addWidget(self.configuration_panel)
        layout.addWidget(self.workspace_stack, 1)
        return panel

    def _build_right_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("Sidebar")
        panel.setMinimumWidth(230)
        panel.setMaximumWidth(420)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        title = QLabel("INSPECTOR")
        title.setObjectName("Kicker")
        heading.addWidget(title)
        heading.addStretch(1)
        self.collapse_right_button = self._sidebar_button(
            self.toggle_right_action, Qt.ArrowType.RightArrow, "Collapse inspector sidebar",
        )
        heading.addWidget(self.collapse_right_button)
        layout.addLayout(heading)

        scroll = QScrollArea()
        scroll.setObjectName("InspectorScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        card = QFrame()
        card.setObjectName("InspectorCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(15, 16, 15, 16)
        card_layout.setSpacing(9)
        self.inspector_icon = QLabel("⌖")
        self.inspector_icon.setObjectName("PlaceholderIcon")
        self.inspector_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.inspector_icon)
        self.inspector_title = QLabel("Nothing selected")
        self.inspector_title.setObjectName("PanelTitle")
        self.inspector_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.inspector_title.setWordWrap(True)
        card_layout.addWidget(self.inspector_title)
        self.inspector_message = QLabel(
            "Click a ward, road, land-use polygon or building footprint on the map to inspect its source attributes.\n\n"
            "The pilot geography remains available when no simulation is initialized."
        )
        self.inspector_message.setObjectName("MutedText")
        self.inspector_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.inspector_message.setWordWrap(True)
        card_layout.addWidget(self.inspector_message)

        self.ward_inspection = QWidget()
        ward_layout = QVBoxLayout(self.ward_inspection)
        ward_layout.setContentsMargins(0, 0, 0, 0)
        self.ward_readout = QLabel()
        self.ward_readout.setWordWrap(True)
        self.ward_readout.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ward_layout.addWidget(self.ward_readout)
        self.ward_compare = QComboBox()
        self.ward_compare.setAccessibleName("Compare selected ward with another ward")
        self.ward_compare.currentIndexChanged.connect(self._refresh_ward_inspection)
        ward_layout.addWidget(self.ward_compare)
        self.ward_entity_buttons = []
        for label, page in (("View ward people and households", "Agents and households"),
                            ("View ward firms", "Businesses and institutions")):
            button = QPushButton(label)
            button.clicked.connect(partial(self._inspect_ward_entities, page))
            ward_layout.addWidget(button)
            self.ward_entity_buttons.append(button)
        self.ward_inspection.hide()
        card_layout.addWidget(self.ward_inspection)

        self.inspector_attributes = QWidget()
        self.inspector_attributes_layout = QVBoxLayout(self.inspector_attributes)
        self.inspector_attributes_layout.setContentsMargins(0, 5, 0, 2)
        self.inspector_attributes_layout.setSpacing(6)
        card_layout.addWidget(self.inspector_attributes)

        self.inspector_source_heading = QLabel("SOURCE")
        self.inspector_source_heading.setObjectName("InspectorSection")
        self.inspector_source_label = QLabel()
        self.inspector_source_label.setObjectName("InspectorDetail")
        self.inspector_source_label.setWordWrap(True)
        card_layout.addWidget(self.inspector_source_heading)
        card_layout.addWidget(self.inspector_source_label)

        self.inspector_limitations_heading = QLabel("LIMITATIONS")
        self.inspector_limitations_heading.setObjectName("InspectorSection")
        self.inspector_limitations_label = QLabel()
        self.inspector_limitations_label.setObjectName("InspectorDetail")
        self.inspector_limitations_label.setWordWrap(True)
        card_layout.addWidget(self.inspector_limitations_heading)
        card_layout.addWidget(self.inspector_limitations_label)

        self.inspector_clear_button = QPushButton("Clear selection")
        self.inspector_clear_button.setObjectName("ClearSelectionButton")
        self.inspector_clear_button.setEnabled(False)
        self.inspector_clear_button.clicked.connect(self.map_widget.clear_selection)
        card_layout.addWidget(self.inspector_clear_button)

        scroll.setWidget(card)
        layout.addWidget(scroll, 1)

        return panel

    def _build_timeline(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("TimelinePanel")
        panel.setMinimumHeight(150)
        panel.setMaximumHeight(220)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 10, 16, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel("SIMULATION TIMELINE")
        title.setObjectName("Kicker")
        self.month_label = QLabel("No simulation loaded")
        self.month_label.setObjectName("PanelTitle")
        self.month_label.setWordWrap(True)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.month_label)
        layout.addLayout(top)

        controls = QHBoxLayout()
        self.play_button = QPushButton("Play")
        self.pause_button = QPushButton("Pause")
        self.step_button = QPushButton("Step")
        self.reset_button = QPushButton("Reset")
        self.reset_button.setToolTip(
            "Cancel stops execution and keeps published months. Reset starts a fresh run with the accepted "
            "settings and clears the previous history."
        )
        self.play_button.setObjectName("PrimaryButton")
        self.play_button.setAccessibleName("Start or resume simulation")
        self.play_button.setEnabled(False)
        self.pause_button.setEnabled(False)
        self.step_button.setEnabled(False)
        self.reset_button.setEnabled(False)
        for button in (self.play_button, self.pause_button, self.step_button, self.reset_button):
            controls.addWidget(button)
        self.play_button.clicked.connect(self._start_or_resume_simulation)
        self.pause_button.clicked.connect(self._pause_simulation)
        self.step_button.clicked.connect(self._step_simulation)
        self.reset_button.clicked.connect(self._reset_simulation)

        self.progress = QProgressBar()
        self.progress.setObjectName("SimulationProgress")
        self.progress.setRange(0, 12)
        self.progress.setValue(0)
        self.progress.setFormat("")
        self.progress.setEnabled(False)
        controls.addWidget(self.progress, 1)

        self.simulation_status = QLabel("Not initialized")
        self.simulation_status.setObjectName("MutedText")
        controls.addWidget(self.simulation_status)
        layout.addLayout(controls)

        history = QHBoxLayout()
        self.history_label = QLabel()
        self.history_label.setWordWrap(True)
        self.history_label.setObjectName("MutedText")
        layout.addWidget(self.history_label)
        self.previous_month_button = QPushButton("Previous")
        self.next_month_button = QPushButton("Next")
        self.latest_month_button = QPushButton("Latest")
        self.history_slider = QSlider(Qt.Orientation.Horizontal)
        self.history_slider.setTracking(False)
        self.history_slider.setAccessibleName("Inspect published simulation month")
        self.history_slider.valueChanged.connect(self.dashboard.month_selector.setCurrentIndex)
        self.previous_month_button.clicked.connect(lambda: self._move_history(-1))
        self.next_month_button.clicked.connect(lambda: self._move_history(1))
        self.latest_month_button.clicked.connect(
            lambda: self.dashboard.month_selector.setCurrentIndex(len(self._simulation_history) - 1)
        )
        history.addWidget(self.previous_month_button)
        history.addWidget(self.history_slider, 1)
        history.addWidget(self.next_month_button)
        history.addWidget(self.latest_month_button)
        layout.addLayout(history)
        self.dashboard.month_selector.currentIndexChanged.connect(self._sync_history_timeline)
        self._sync_history_timeline()
        return panel

    def _move_history(self, step: int) -> None:
        index = self.dashboard.month_selector.currentIndex() + step
        if 0 <= index < len(self._simulation_history):
            self.dashboard.month_selector.setCurrentIndex(index)

    def _sync_history_timeline(self) -> None:
        index = self.dashboard.month_selector.currentIndex()
        count = len(self._simulation_history)
        selected = 0 <= index < count
        with QSignalBlocker(self.history_slider):
            self.history_slider.setRange(0, max(0, count - 1))
            self.history_slider.setValue(max(0, index))
        self.history_slider.setEnabled(count > 1)
        self.previous_month_button.setEnabled(selected and index > 0)
        can_advance = selected and index < count - 1
        self.next_month_button.setEnabled(can_advance)
        self.latest_month_button.setEnabled(can_advance)
        summary = self._simulation_history[index].ward_summary if selected else None
        if summary is not self._selected_ward_summary:
            self._selected_ward_summary = summary
            self.map_widget.set_ward_summary({
                "month": summary.month.strftime("%b %Y"),
                "wards": [ward_metrics(ward) for ward in summary.wards],
            } if summary is not None else None)
            self._update_ward_comparison()
        if not selected:
            self.history_label.setText("Published history appears after the first monthly close.")
            return
        month = self._simulation_history[index].month
        latest = self._simulation_history[-1].month
        label = "Historical" if can_advance else "Inspecting"
        self.history_slider.setAccessibleDescription(f"Month {index + 1} of {count}, {month:%B %Y}")
        self.history_label.setText(
            f"{label} month {index + 1} · {month:%b %Y}    |    Latest close {count} · {latest:%b %Y}"
        )

    def _build_simulation_worker(self) -> None:
        """Keep the engine and its monthly timer off the GUI thread."""
        self._simulation_thread = QThread(self)
        self._simulation_worker = SimulationWorker()
        self._simulation_worker.moveToThread(self._simulation_thread)
        self._simulation_thread.finished.connect(self._simulation_worker.deleteLater)
        self._simulation_worker.status_changed.connect(self._update_simulation_status)
        self._simulation_worker.initialization_phase.connect(self._set_initialization_phase)
        self._simulation_worker.execution_phase.connect(self._set_execution_phase)
        self._initialization_clock = QTimer(self, interval=250)
        self._initialization_clock.timeout.connect(self._refresh_initialization_label)
        self._execution_clock = QTimer(self, interval=250)
        self._execution_clock.timeout.connect(self._refresh_execution_label)
        self._shutdown_clock = QTimer(self, interval=50)
        self._shutdown_clock.timeout.connect(self._check_shutdown)
        self._export_clock = QTimer(self, interval=50)
        self._export_clock.timeout.connect(self._poll_export)
        self._diagnostic_clock = QTimer(self, interval=100)
        self._diagnostic_clock.timeout.connect(self._poll_diagnostics)
        self._simulation_worker.initialized.connect(self._simulation_initialized)
        self._simulation_worker.modules_accepted.connect(self._modules_accepted)
        self.dashboard.finance_panel.lookup.connect(self._request_finance)
        self.dashboard.finance_panel.submit.connect(self._submit_finance)
        self._simulation_worker.finance_ready.connect(self.dashboard.finance_panel.show_report)
        self._simulation_worker.command_finished.connect(self._finance_finished)
        self._simulation_worker.month_completed.connect(self._month_completed)
        self._simulation_worker.completed.connect(self._simulation_completed)
        self._simulation_worker.failed.connect(self._simulation_failed)
        self._simulation_worker.failure_details.connect(self.dashboard.set_failure_details)
        self._simulation_worker.sale_failure_captured.connect(self._retain_sale_failure)
        self._simulation_worker.detail_ready.connect(self.dashboard.show_entity_detail)
        self.dashboard.detail_requested.connect(self._request_entity_detail)
        self.dashboard.ward_requested.connect(self._locate_entity_ward)
        self._simulation_thread.start()

    def _initialize_simulation(self, config, government_config, modules=RunModules()) -> None:
        if self.experiment_dashboard.controls.is_running():
            self.statusBar().showMessage("Wait for the experiment to finish before initializing a simulation.", 5000)
            return
        if self._shutting_down or self._simulation_status in {"running", "initializing", "pausing", "paused", "cancelling"}:
            return
        self._simulation_worker.clear_initialization_cancel()
        self._update_simulation_status("initializing", 0, config.months)
        self._simulation_worker.initialize_modules_requested.emit(config, government_config, modules)

    def _modules_accepted(self, modules, run_id):
        self._modules = modules
        self._finance_records.clear()
        self.dashboard.finance_panel.set_run(run_id)

    def _request_finance(self, request):
        if self._simulation_worker.is_waiting_in_month():
            self.dashboard.finance_panel.show_report(request, "Resume or finish this step to inspect an idle boundary.")
        else:
            self._simulation_worker.finance_requested.emit(request)

    def _submit_finance(self, run_id, command):
        if self.experiment_dashboard.controls.is_running() or self._simulation_worker.is_waiting_in_month():
            self.dashboard.finance_panel.reject_pending("Confirm operations only at an idle month boundary.")
            return
        self._simulation_worker.command_requested.emit(run_id, command, len(self._simulation_history))

    def _finance_finished(self, run_id, record):
        if self.dashboard.finance_panel.run_id == run_id:
            self._finance_records.setdefault(record.command.token, record)
            self.dashboard.finance_panel.show_operation(run_id, record)

    def _start_or_resume_simulation(self) -> None:
        if self.experiment_dashboard.controls.is_running():
            self.statusBar().showMessage("Wait for the experiment to finish before advancing the simulation.", 5000)
            return
        if not self._shutting_down and self._simulation_status in {"ready", "paused"}:
            self.play_button.setEnabled(False)
            self.step_button.setEnabled(False)
            if not self._simulation_worker.continue_in_month():
                self._simulation_worker.start_requested.emit()

    def _pause_simulation(self) -> None:
        if not self._shutting_down and self._simulation_status == "running":
            self._update_simulation_status("pausing", self.progress.value(), self.progress.maximum())
            self._simulation_worker.pause_requested.emit()

    def _step_simulation(self) -> None:
        if self.experiment_dashboard.controls.is_running():
            self.statusBar().showMessage("Wait for the experiment to finish before stepping.", 5000)
            return
        if not self._shutting_down and self._simulation_status in {"ready", "paused"}:
            self.play_button.setEnabled(False)
            self.step_button.setEnabled(False)
            if not self._simulation_worker.continue_in_month(single_month=True):
                self._simulation_worker.step_requested.emit()

    def _reset_simulation(self) -> None:
        if self._shutting_down or self._simulation_status == "cancelling":
            return
        if self._simulation_status == "initializing":
            self._simulation_worker.request_initialization_cancel()
            self.reset_button.setEnabled(False)
            self._set_initialization_phase("Cancelling")
            return
        if self._simulation_status in {"running", "pausing", "paused"}:
            self._simulation_worker.request_run_cancel()
            self._update_simulation_status("cancelling", self.progress.value(), self.progress.maximum())
            self._simulation_worker.cancel_requested.emit()
            return
        if self.experiment_dashboard.controls.is_running():
            self.statusBar().showMessage("Wait for the experiment to finish before resetting the simulation.", 5000)
            return
        self._simulation_worker.clear_initialization_cancel()
        self._simulation_worker.reset_requested.emit()

    def _simulation_initialized(self, config, government_config) -> None:
        if self._shutting_down:
            return
        self._simulation_config = config
        self._government_config = government_config
        self._simulation_history.clear()
        self.dashboard.clear_history()
        self._sync_history_timeline()
        self.export_history_action.setEnabled(False)
        self.export_month_action.setEnabled(False)
        self.progress.setRange(0, config.months)
        self.progress.setValue(0)
        self.month_label.setText(f"Month 0 of {config.months}")
        self.configuration_panel.set_active_configuration(config, government_config, self._modules)
        self.configuration_panel.initialize_button.setEnabled(True)
        self.statusBar().showMessage("Simulation initialized with the selected seed and configuration", 5000)

    def _month_completed(self, snapshot: MonthlySnapshot, count: int, total: int) -> None:
        if self._shutting_down or self._simulation_status == "cancelling":
            return
        follow_latest = self.dashboard.month_selector.currentIndex() in (-1, len(self._simulation_history) - 1)
        self._simulation_history.append(snapshot)
        self.dashboard.set_history(self._simulation_history, follow_latest=follow_latest)
        self._sync_history_timeline()
        self.export_history_action.setEnabled(True)
        self.export_month_action.setEnabled(True)
        self.progress.setRange(0, total)
        self.progress.setValue(count)
        self.month_label.setText(f"Month {count} of {total} · {snapshot.month.strftime('%b %Y')}")

    def _request_entity_detail(self, request) -> None:
        if self._simulation_status in {"running", "pausing", "initializing", "cancelling"} or self._simulation_worker.is_waiting_in_month():
            self.dashboard.show_entity_detail(request, "Inspect relationships after a completed step or at a safe month boundary.")
        else:
            self._simulation_worker.detail_requested.emit(request)

    def _locate_entity_ward(self, ward_id: int) -> None:
        self._navigation_buttons["Overview"].click()
        self.map_widget.focus_ward(ward_id, self._ward_focus_finished)

    def _ward_focus_finished(self, selected: bool) -> None:
        if not selected and not self._shutting_down:
            self.statusBar().showMessage("The ward map is unavailable or still loading. Try again when it is ready.", 5000)

    def _export_history(self) -> None:
        self._export_simulation(selected_month=False)

    def _export_month(self) -> None:
        self._export_simulation(selected_month=True)

    def _export_simulation(self, *, selected_month: bool) -> None:
        # The save dialog runs a nested event loop. Capture the run and selection
        # first so a month finishing during the dialog cannot change the export.
        history = tuple(self._simulation_history)
        config, government = self._simulation_config, self._government_config
        status = self._simulation_status
        modules, operations = self._modules, tuple(self._finance_records.values())
        failure = self.dashboard.failure_readout.text() or None
        if not history or config is None:
            return
        index = self.dashboard.month_selector.currentIndex() if selected_month else None
        if selected_month and index < 0:
            return
        name = f"urbansim-month-{index + 1:02d}.json" if selected_month else "urbansim-history.csv"
        destination = self._export_destination(name, allow_csv=not selected_month)
        if destination is not None:
            serialize = partial(simulation_export, history, config, government, selected_index=index,
                                csv_format=destination.suffix.lower() == ".csv", run_status=status,
                                modules=modules, operations=operations, execution_failure=failure)
            self._save_export(destination, serialize)

    def _export_experiment(self) -> None:
        comparison = self.experiment_dashboard.comparison
        if comparison is None:
            return
        kind = "m5" if self.experiment_dashboard.source.currentIndex() == 2 else "m6"
        destination = self._export_destination(f"urbansim-{kind}-comparison.json")
        if destination is not None:
            payload = {**comparison, "scope": "experiment_comparison", "exported_at": datetime.now(UTC)}
            self._save_export(destination, partial(json_text, payload))

    def _export_destination(self, name: str, *, allow_csv: bool = False) -> Path | None:
        json_filter = "JSON (*.json)"
        csv_filter = "CSV (*.csv)"
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
        filename, selected_filter = QFileDialog.getSaveFileName(
            self, "Export UrbanSim results", str(folder / name),
            f"{csv_filter};;{json_filter}" if allow_csv else json_filter,
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not filename:
            return None
        extension = ".csv" if selected_filter == csv_filter else ".json"
        path = Path(filename)
        self._export_directory = path.parent
        if path.suffix.lower() in {".csv", ".json"}:
            return path.with_suffix(extension)
        return path.with_name(path.name + extension)

    def _save_export(self, path: Path, serialize) -> None:
        if self._shutting_down:
            return
        if self._pending_export is not None:
            self.statusBar().showMessage("Wait for the current export to finish.", 5000)
            return
        self._pending_export = (path, self._background_pool().submit(save_export, path, serialize))
        self._export_clock.start()
        self.statusBar().showMessage("Saving export…")

    def _background_pool(self):
        if self._export_pool is None:
            self._export_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="UrbanSim report files")
        return self._export_pool

    def _show_diagnostics(self):
        if self._diagnostics_dialog is None:
            self._diagnostics_dialog = DiagnosticsDialog(self)
            self._diagnostics_dialog.refresh_requested.connect(self._run_diagnostics)
            self._diagnostics_dialog.export_requested.connect(self._export_diagnostics)
        self._diagnostics_dialog.show()
        self._run_diagnostics()

    def _run_diagnostics(self):
        if self._diagnostic_future is not None or self._shutting_down:
            return
        self._diagnostics_dialog.set_running()
        self._diagnostic_future = self._background_pool().submit(environment_checks, DATA_ROOT, self._export_directory)
        self._diagnostic_clock.start()

    def _poll_diagnostics(self):
        future = self._diagnostic_future
        if future is None or not future.done():
            return
        self._diagnostic_future = None
        self._diagnostic_clock.stop()
        try:
            checks = future.result()
        except Exception as error:
            checks = (Check("Installation checks", "Failed", str(error)),)
        if self._shutting_down:
            return
        workspace = self.map_widget
        view = workspace.web_view
        checks += (
            Check("Qt map imports", "Passed" if view is not None else "Unavailable",
                  WEBENGINE_IMPORT_ERROR or ("Local WebEngine view created." if view else "No WebEngine view in this session.")),
            Check("Prepared GIS layers", workspace.data_status, workspace.map_error or "M4 source preparation."),
            Check("Bundled map page", workspace.page_status, workspace.map_error or "Local HTML page status."),
            Check("Archived M6 display", "Passed" if self.experiment_dashboard._archive else "Unavailable",
                  "Saved archive files loaded for the Experiments view." if self.experiment_dashboard._archive
                  else "Saved archive failed to load."),
            Check("Offline isolation", "Not checked", "Use the separate --verify-offline startup command for a native application smoke check. OS traffic isolation requires separate monitoring."),
        )
        if view is None or workspace.page_status != "Passed":
            self._diagnostics_dialog.show_checks(checks + (
                Check("Rendered map", "Not applicable" if view is None else "Not checked", "Local page is unavailable or still starting."),
            ))
            return

        def render_check(metrics):
            if self._shutting_down:
                return
            data = metrics.split("|") if isinstance(metrics, str) else []
            rendered = len(data) == 3 and data[0] == "true" and data[2] == "true"
            self._diagnostics_dialog.show_checks(checks + (
                Check("Rendered map", "Passed" if rendered else "Not checked",
                      f"MapLibre rendered the map with {data[1]} current sources. Building source visibility is demand loaded."
                      if rendered else "No rendered-map confirmation at the time sampled."),
            ))

        view.page().runJavaScript(
            "(() => { const m = window.UrbanSimMap?.metrics(); return m ? "
            "[m.loaded, m.sourceCount, m.bridgeReady].join('|') : ''; })()", render_check,
        )

    def _export_diagnostics(self, checks):
        self._export_record("urbansim-diagnostics.json", "installation_diagnostics", {"checks": checks})

    def _export_record(self, filename, scope, data):
        from urbansim_app import __version__

        payload = {"schema_version": 1, "scope": scope, "application_version": __version__,
                   "exported_at": datetime.now(UTC), **data}
        destination = self._export_destination(filename)
        if destination is not None:
            self._save_export(destination, partial(json_text, payload))

    def _export_effective_configuration(self):
        run_id = self.dashboard.finance_panel.run_id
        if self._simulation_config is None or not run_id or self._simulation_status in {"uninitialized", "initializing", "failed"}:
            self.statusBar().showMessage("Initialize a run to export its accepted settings.", 6000)
            return
        from dataclasses import asdict

        self._export_record("urbansim-accepted-configuration.json", "accepted_configuration", {
            "run_id": run_id,
            "run_status": self._simulation_status,
            "configuration": {
                "economy": asdict(self._simulation_config),
                "government": asdict(self._government_config) if self._government_config else None,
                **asdict(self._modules),
            },
        })

    def _export_inspection(self):
        data = self.dashboard.inspection_report()
        if data is None:
            self.statusBar().showMessage("Select an entity row or inspect a finance record first.", 6000)
            return
        self._export_record("urbansim-inspection.json", data["inspection_scope"], data)

    def _retain_sale_failure(self, capture) -> None:
        if not self._shutting_down:
            self._sale_failure_capture = capture
            self.export_sale_failure_action.setEnabled(True)

    def _export_sale_failure(self) -> None:
        from urbansim.economy.sale_replay import capture_json

        capture = self._sale_failure_capture
        if capture is not None:
            destination = self._export_destination("urbansim-sale-failure.json")
            if destination is not None:
                self._save_export(destination, partial(capture_json, capture))

    def _poll_export(self) -> None:
        if self._pending_export is None:
            return
        path, future = self._pending_export
        if not future.done():
            return
        self._pending_export = None
        self._export_clock.stop()
        try:
            future.result()
        except FileExistsError:
            self.statusBar().showMessage("The file already exists. Choose a new filename.", 10000)
        except (OSError, TypeError, ValueError) as error:
            self.statusBar().showMessage(f"Export could not be saved: {error}", 10000)
        else:
            self.statusBar().showMessage(f"Export saved to {path}", 6000)

    def _update_simulation_status(self, state: str, count: int, total: int) -> None:
        if self._shutting_down or (self._simulation_status == "cancelling" and state in {"running", "paused"}):
            return
        if self._simulation_status == "pausing" and state == "running":
            return
        self._simulation_status = state
        self.dashboard.set_run_status(state)
        self.dashboard.finance_panel.set_status(state)
        if state == "initializing":
            self.dashboard.finance_panel.set_run(None)
            self._sale_failure_capture = None
            self.export_sale_failure_action.setEnabled(False)
        labels = {
            "uninitialized": "Not initialized",
            "initializing": "Initializing…",
            "ready": "Ready",
            "running": "Running",
            "pausing": "Pausing",
            "paused": "Paused",
            "cancelling": "Cancelling",
            "completed": "Completed",
            "failed": "Failed",
            "cancelled": "Cancelled",
        }
        self.simulation_status.setText(labels.get(state, state.title()))
        if state != "initializing":
            self._initialization_clock.stop()
        if state not in {"running", "pausing", "cancelling"}:
            self._execution_clock.stop()
        if state == "cancelled":
            self.configuration_panel.clear_active_configuration()
            if not self._simulation_history:
                self.progress.setValue(0)
        if state == "cancelled" and self._simulation_history:
            self.month_label.setText("Execution stopped · published history retained")
        elif state in {"uninitialized", "cancelled"}:
            self.month_label.setText("No simulation loaded")
        elif state == "initializing":
            if not self._initialization_clock.isActive():
                self._initialization_started = monotonic()
                self._initialization_phase = "Preparing simulation"
                self._initialization_clock.start()
                self._simulation_history.clear()
                self.dashboard.clear_history()
                self._sync_history_timeline()
                self.configuration_panel.clear_active_configuration()
                self.export_history_action.setEnabled(False)
                self.export_month_action.setEnabled(False)
            self._refresh_initialization_label()
        elif state in {"ready", "paused", "completed", "failed"}:
            self.month_label.setText(f"Month {count} of {total}")
        self.play_button.setEnabled(state in {"ready", "paused"})
        self.play_button.setText("Resume" if state == "paused" else "Start")
        self.pause_button.setEnabled(state == "running")
        self.step_button.setEnabled(state in {"ready", "paused"})
        self.reset_button.setText("Cancel" if state in {"initializing", "running", "pausing", "paused"} else "Reset")
        self.reset_button.setEnabled(state in {"ready", "paused", "completed", "failed", "cancelled"}
                                     or state in {"running", "pausing"}
                                     or (state == "initializing" and self._initialization_phase != "Cancelling"))
        self.configuration_panel.initialize_button.setEnabled(
            state not in {"running", "initializing", "pausing", "paused", "cancelling"}
        )
        self.progress.setEnabled(state not in {"uninitialized", "initializing", "failed", "cancelled"})

    def _set_initialization_phase(self, phase: str) -> None:
        if self._simulation_status == "initializing" and self._initialization_phase != "Cancelling":
            self._initialization_phase = phase
            self._refresh_initialization_label()

    def _refresh_initialization_label(self) -> None:
        elapsed = monotonic() - self._initialization_started
        self.month_label.setText(f"{self._initialization_phase} · {elapsed:.1f} s")

    def _simulation_completed(self) -> None:
        if self._shutting_down:
            return
        self.statusBar().showMessage("Simulation completed; monthly metrics are available for inspection", 6000)

    def _simulation_failed(self, message: str) -> None:
        if self._shutting_down:
            return
        self.simulation_status.setText("Failed")
        self.simulation_status.setToolTip(message)
        self.statusBar().showMessage(f"Simulation error: {message}", 10000)

    def _set_execution_phase(self, phase: str) -> None:
        if self._shutting_down:
            return
        if phase == "Preparing month" or not self._execution_clock.isActive():
            self._execution_started = monotonic()
            self._execution_clock.start()
        self._execution_phase = phase
        self._refresh_execution_label()

    def _refresh_execution_label(self) -> None:
        count, total = self.progress.value(), self.progress.maximum()
        phase = self._execution_phase
        if self._simulation_status in {"pausing", "cancelling"}:
            phase = f"{self.simulation_status.text()} after checkpoint · {phase}"
        self.month_label.setText(f"Month {min(count + 1, total)} of {total} · {phase} · {monotonic() - self._execution_started:.1f} s")

    def _workers_running(self) -> bool:
        map_worker = self.map_widget._worker
        return (self._simulation_thread.isRunning() or (map_worker is not None and map_worker.isRunning())
                or self.map_widget.web_view is not None
                or self._diagnostic_future is not None
                or self._pending_export is not None or self.experiment_dashboard.controls.worker is not None)

    def _check_shutdown(self) -> None:
        if not self._workers_running():
            self._shutdown_clock.stop()
            self.close()
            return
        elapsed = monotonic() - self._shutdown_started
        self.month_label.setText(f"Waiting for background work to stop safely · {elapsed:.1f} s")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API override.
        if not self._workers_running():
            if self._export_pool is not None:
                self._export_pool.shutdown()
                self._export_pool = None
            super().closeEvent(event)
            return
        event.ignore()
        if self._shutting_down:
            return
        self._shutting_down = True
        self._shutdown_started = monotonic()
        self._initialization_clock.stop()
        self._execution_clock.stop()
        self.simulation_status.setText("Shutting down")
        for button in (self.play_button, self.pause_button, self.step_button, self.reset_button,
                       self.configuration_panel.initialize_button):
            button.setEnabled(False)
        self._simulation_worker.request_initialization_cancel()
        self._simulation_worker.request_run_cancel()
        self.experiment_dashboard.controls.stop()
        self.map_widget.begin_shutdown()
        self._simulation_thread.quit()
        self.month_label.setText("Waiting for background work to stop safely")
        self._shutdown_clock.start()

    def _select_navigation(self, name: str) -> None:
        """Update context without replacing the persistent workspace widget."""
        self.section_label.setText(name.upper())
        page_mapping = {
            "Overview": (self.map_widget, "Geographical workspace"),
            "Economy": (self.dashboard, "Economy overview"),
            "Agents and households": (self.dashboard, "People and households"),
            "Businesses and institutions": (self.dashboard, "Firm performance"),
            "Infrastructure": (self.infrastructure, "Mapped infrastructure and ward coverage"),
            "Experiments": (self.experiment_dashboard, "Saved M6 experiments"),
            "Configuration": (self.configuration_panel, "Simulation setup"),
        }
        page, title = page_mapping[name]
        self.workspace_stack.setCurrentWidget(page)
        self.workspace_title.setText(title)
        if page is self.map_widget:
            self.map_status.setText("OFFLINE MAP · M4 PILOT")
            self.map_status.setToolTip("Synthetic ward overlays follow the selected published close.")
        elif page is self.infrastructure:
            self.map_status.setText("M4 SOURCE COVERAGE")
            self.map_status.setToolTip("Source geography is independent of the selected simulation month.")
        elif page is self.experiment_dashboard:
            self.map_status.setText("SYNTHETIC EXPERIMENTS")
            self.map_status.setToolTip("Experiments have their own month and scenario selections.")
        else:
            self.map_status.setText("SYNTHETIC SIMULATION")
            self.map_status.setToolTip("")
        if name == "Agents and households":
            self.dashboard.tabs.setCurrentIndex(1)
        elif name == "Businesses and institutions":
            self.dashboard.tabs.setCurrentIndex(2)
        elif name == "Economy":
            self.dashboard.tabs.setCurrentIndex(0)
        if self._selected_feature is None:
            self.inspector_title.setText(f"{name} context")
            self.inspector_message.setText(
                "Select a feature on the Overview map to inspect its source and attributes."
            )
        self.statusBar().showMessage(f"{name} selected | map state preserved", 3000)

    def _show_feature_details(self, details: dict) -> None:
        """Render only the validated, one-feature record returned by Python."""
        self._selected_feature = details
        self._update_ward_comparison()
        self.infrastructure.set_feature_anchor(details)
        self.inspector_icon.hide()
        self.inspector_title.setText(str(details.get("label") or "Selected map feature"))
        self.inspector_message.hide()
        self._clear_inspector_rows()
        for attribute in details.get("attributes", ()):
            row = QFrame()
            row.setObjectName("InspectorAttributeRow")
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 5, 0, 5)
            row_layout.setSpacing(2)
            key = QLabel(str(attribute.get("label", "Attribute")))
            key.setObjectName("InspectorAttributeKey")
            value = QLabel(str(attribute.get("value", "")))
            value.setObjectName("InspectorAttributeValue")
            value.setWordWrap(True)
            row_layout.addWidget(key)
            row_layout.addWidget(value)
            self.inspector_attributes_layout.addWidget(row)
        self.inspector_source_label.setText(str(details.get("source") or "Source not recorded."))
        self.inspector_limitations_label.setText(str(details.get("limitations") or "No additional limitations recorded."))
        self.inspector_source_heading.show()
        self.inspector_source_label.show()
        self.inspector_limitations_heading.show()
        self.inspector_limitations_label.show()
        self.inspector_clear_button.setEnabled(True)
        self.statusBar().showMessage(f"Selected {details.get('layer', 'map')} feature {details.get('feature_id', '')}", 4000)

    def _clear_feature_details(self) -> None:
        self._selected_feature = None
        self._update_ward_comparison()
        self.inspector_icon.show()
        self.inspector_title.setText("Nothing selected")
        self.inspector_message.setText(
            "Click a ward, road, land-use polygon or building footprint on the map to inspect its source attributes.\n\n"
            "The pilot geography remains available when no simulation is initialized."
        )
        self.inspector_message.show()
        self._clear_inspector_rows()
        self.inspector_source_label.clear()
        self.inspector_limitations_label.clear()
        self.inspector_source_heading.hide()
        self.inspector_source_label.hide()
        self.inspector_limitations_heading.hide()
        self.inspector_limitations_label.hide()
        self.inspector_clear_button.setEnabled(False)

    def _update_ward_comparison(self) -> None:
        ward_id = (self._selected_feature or {}).get("ward_id")
        summary = self._selected_ward_summary
        previous = self.ward_compare.currentData()
        with QSignalBlocker(self.ward_compare):
            self.ward_compare.clear()
            self.ward_compare.addItem("Compare with another ward", None)
            if summary is not None and ward_id is not None:
                for ward in summary.wards:
                    if ward.ward_id != ward_id:
                        self.ward_compare.addItem(f"Ward {ward.ward_id}", ward.ward_id)
            self.ward_compare.setCurrentIndex(max(0, self.ward_compare.findData(previous)))
        self._refresh_ward_inspection()

    def _refresh_ward_inspection(self) -> None:
        ward_id = (self._selected_feature or {}).get("ward_id")
        self.ward_inspection.setVisible(ward_id is not None)
        summary = self._selected_ward_summary
        wards = {row.ward_id: row for row in summary.wards} if summary else {}
        selected = wards.get(ward_id)
        self.ward_compare.setVisible(selected is not None and self.ward_compare.count() > 1)
        for button in self.ward_entity_buttons:
            button.setVisible(selected is not None and summary.membership is not None)
        if selected is None:
            self.ward_readout.setText("No published synthetic ward results for this selection.")
            return
        other = wards.get(self.ward_compare.currentData())
        lines = [f"SYNTHETIC WARD RESULTS · {summary.month:%b %Y}"]
        if other is not None:
            lines.append(f"Ward {ward_id} / Ward {other.ward_id}")
        for label, field in (
            ("People", "individuals"), ("Households", "households"), ("Firms", "firms"),
            ("Employed residents", "employed_residents"), ("Workplace jobs", "workplace_jobs"),
            ("Open positions", "open_positions"), ("People/km²", "population_per_km2"),
            ("Firms/km²", "firms_per_km2"),
        ):
            values = [getattr(row, field) for row in (selected, other) if row is not None]
            formatted = [f"{value:,}" if isinstance(value, int) else
                         f"{value:,.1f}" if value is not None else "Unavailable" for value in values]
            lines.append(f"{label}  {' / '.join(formatted)}")
        lines.append("Ward membership only. Precise historical entity positions are unavailable.")
        self.ward_readout.setText("\n".join(lines))

    def _inspect_ward_entities(self, page: str) -> None:
        ward_id = (self._selected_feature or {}).get("ward_id")
        if ward_id is not None:
            self.dashboard.select_entity_ward(ward_id)
            self._navigation_buttons[page].click()

    def _clear_inspector_rows(self) -> None:
        while self.inspector_attributes_layout.count():
            item = self.inspector_attributes_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _set_left_sidebar_visible(self, visible: bool) -> None:
        self.left_sidebar.setVisible(visible)
        self.expand_left_button.setVisible(not visible)

    def _set_right_sidebar_visible(self, visible: bool) -> None:
        self.right_sidebar.setVisible(visible)
        self.expand_right_button.setVisible(not visible)

    def set_theme(self, theme: ThemeName) -> None:
        """Switch application styling without rebuilding the window."""
        if theme not in ("dark", "light"):
            raise ValueError(f"Unsupported theme: {theme}")
        self._theme = theme
        application = QApplication.instance()
        if application is not None:
            apply_theme(application, theme)
        self.map_widget.set_theme(theme)
        self.dark_theme_action.setChecked(theme == "dark")
        self.light_theme_action.setChecked(theme == "light")
        self.theme_button.setText("☼  Light theme" if theme == "dark" else "◐  Dark theme")
        self.statusBar().showMessage(f"{theme.title()} theme applied", 2500)

    def _toggle_theme(self) -> None:
        self.set_theme("light" if self._theme == "dark" else "dark")

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About UrbanSim",
            "UrbanSim\n\nA deterministic urban economy simulation with a\n"
            "geographical workspace under development.",
        )
