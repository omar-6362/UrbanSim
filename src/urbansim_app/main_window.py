"""Main window and the UrbanSim desktop layout shell."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QThread
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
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
    QStackedWidget,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from urbansim_app.dashboard_views import ConfigurationPanel, EconomicDashboard, ExperimentDashboard
from urbansim_app.exports import json_text, simulation_export, write_new_export
from urbansim_app.map_widget import MapWorkspace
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
        self.resize(1600, 960)
        self.setMinimumSize(1040, 680)
        self._theme: ThemeName = "dark"
        self._navigation_buttons: dict[str, QPushButton] = {}
        self._selected_feature: dict | None = None
        self._simulation_history: list[MonthlySnapshot] = []
        self._simulation_config = None
        self._government_config = None
        self._simulation_status = "uninitialized"

        self._build_sidebar_actions()
        self._build_menus()
        self._build_layout()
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
        self.export_experiment_action = file_menu.addAction("Export M6 comparison…", self._export_experiment)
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
        self.workspace_splitter.setSizes([270, 960, 310])

        self.timeline = self._build_timeline()
        self.content_splitter.addWidget(self.workspace_splitter)
        self.content_splitter.addWidget(self.timeline)
        self.content_splitter.setStretchFactor(0, 1)
        self.content_splitter.setStretchFactor(1, 0)
        self.content_splitter.setSizes([790, 150])
        self.setCentralWidget(self.content_splitter)

    def _build_left_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("Sidebar")
        panel.setMinimumWidth(220)
        panel.setMaximumWidth(390)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(9)

        heading = QHBoxLayout()
        title = QLabel("NAVIGATION")
        title.setObjectName("Kicker")
        collapse = QToolButton()
        collapse.setObjectName("CollapseButton")
        collapse.setDefaultAction(self.toggle_left_action)
        collapse.setText("‹")
        collapse.setToolTip("Collapse navigation sidebar")
        collapse.setAccessibleName("Collapse navigation sidebar")
        heading.addWidget(title)
        heading.addStretch(1)
        heading.addWidget(collapse)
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
            layout.addWidget(button)
            self._navigation_buttons[item] = button
        self._navigation_buttons["Overview"].setChecked(True)

        layout.addStretch(1)
        return panel

    def _build_workspace(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("Workspace")
        panel.setMinimumWidth(420)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(14)

        top_bar = QHBoxLayout()
        self.section_label = QLabel("OVERVIEW")
        self.section_label.setObjectName("Kicker")
        self.workspace_title = QLabel("Geographical workspace")
        self.workspace_title.setObjectName("PanelTitle")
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
        self.dashboard = EconomicDashboard()
        self.workspace_stack.addWidget(self.dashboard)
        self.experiment_dashboard = ExperimentDashboard()
        self.export_experiment_action.setEnabled(self.experiment_dashboard.comparison is not None)
        self.experiment_dashboard.comparison_changed.connect(self.export_experiment_action.setEnabled)
        self.workspace_stack.addWidget(self.experiment_dashboard)
        self.configuration_panel = ConfigurationPanel()
        self.configuration_panel.initialize_requested.connect(self._initialize_simulation)
        self.workspace_stack.addWidget(self.configuration_panel)
        layout.addWidget(self.workspace_stack, 1)
        return panel

    def _build_right_sidebar(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("Sidebar")
        panel.setMinimumWidth(240)
        panel.setMaximumWidth(420)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        title = QLabel("INSPECTOR")
        title.setObjectName("Kicker")
        heading.addWidget(title)
        heading.addStretch(1)
        collapse = QToolButton()
        collapse.setObjectName("CollapseButton")
        collapse.setDefaultAction(self.toggle_right_action)
        collapse.setText("›")
        collapse.setToolTip("Collapse inspector sidebar")
        collapse.setAccessibleName("Collapse inspector sidebar")
        heading.addWidget(collapse)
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
        card_layout.addWidget(self.inspector_title)
        self.inspector_message = QLabel(
            "Click a ward, road, land-use polygon or building footprint on the map to inspect its source attributes.\n\n"
            "The pilot geography remains available when no simulation is initialized."
        )
        self.inspector_message.setObjectName("MutedText")
        self.inspector_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.inspector_message.setWordWrap(True)
        card_layout.addWidget(self.inspector_message)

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
        panel.setMinimumHeight(132)
        panel.setMaximumHeight(184)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 10, 16, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel("SIMULATION TIMELINE")
        title.setObjectName("Kicker")
        self.month_label = QLabel("No simulation loaded")
        self.month_label.setObjectName("PanelTitle")
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.month_label)
        layout.addLayout(top)

        controls = QHBoxLayout()
        self.play_button = QPushButton("Play")
        self.pause_button = QPushButton("Pause")
        self.step_button = QPushButton("Step")
        self.reset_button = QPushButton("Reset")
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
        return panel

    def _build_simulation_worker(self) -> None:
        """Keep the engine and its monthly timer off the GUI thread."""
        self._simulation_thread = QThread(self)
        self._simulation_worker = SimulationWorker()
        self._simulation_worker.moveToThread(self._simulation_thread)
        self._simulation_thread.finished.connect(self._simulation_worker.deleteLater)
        self._simulation_worker.status_changed.connect(self._update_simulation_status)
        self._simulation_worker.initialized.connect(self._simulation_initialized)
        self._simulation_worker.month_completed.connect(self._month_completed)
        self._simulation_worker.completed.connect(self._simulation_completed)
        self._simulation_worker.failed.connect(self._simulation_failed)
        self._simulation_thread.start()

    def _initialize_simulation(self, config, government_config) -> None:
        if self._simulation_status == "running":
            return
        self.configuration_panel.initialize_button.setEnabled(False)
        self._simulation_worker.initialize_requested.emit(config, government_config)

    def _start_or_resume_simulation(self) -> None:
        self._simulation_worker.start_requested.emit()

    def _pause_simulation(self) -> None:
        self._simulation_worker.pause_requested.emit()

    def _step_simulation(self) -> None:
        self._simulation_worker.step_requested.emit()

    def _reset_simulation(self) -> None:
        if self._simulation_status == "running":
            return
        self._simulation_worker.reset_requested.emit()

    def _simulation_initialized(self, config, government_config) -> None:
        self._simulation_config = config
        self._government_config = government_config
        self._simulation_history.clear()
        self.dashboard.clear_history()
        self.export_history_action.setEnabled(False)
        self.export_month_action.setEnabled(False)
        self.progress.setRange(0, config.months)
        self.progress.setValue(0)
        self.month_label.setText(f"Month 0 of {config.months}")
        self.configuration_panel.set_active_configuration(config, government_config)
        self.configuration_panel.initialize_button.setEnabled(True)
        self.statusBar().showMessage("Simulation initialized with the selected seed and configuration", 5000)

    def _month_completed(self, snapshot: MonthlySnapshot, count: int, total: int) -> None:
        follow_latest = self.dashboard.month_selector.currentIndex() in (-1, len(self._simulation_history) - 1)
        self._simulation_history.append(snapshot)
        self.dashboard.set_history(self._simulation_history, follow_latest=follow_latest)
        self.export_history_action.setEnabled(True)
        self.export_month_action.setEnabled(True)
        self.progress.setRange(0, total)
        self.progress.setValue(count)
        self.month_label.setText(f"Month {count} of {total} · {snapshot.month.strftime('%b %Y')}")

    def _export_history(self) -> None:
        self._export_simulation(selected_month=False)

    def _export_month(self) -> None:
        self._export_simulation(selected_month=True)

    def _export_simulation(self, *, selected_month: bool) -> None:
        # The save dialog runs a nested event loop. Capture the run and selection
        # first so a month finishing during the dialog cannot change the export.
        history = tuple(self._simulation_history)
        config, government = self._simulation_config, self._government_config
        if not history or config is None:
            return
        index = self.dashboard.month_selector.currentIndex() if selected_month else None
        if selected_month and index < 0:
            return
        name = f"urbansim-month-{index + 1:02d}.json" if selected_month else "urbansim-history.csv"
        destination = self._export_destination(name, allow_csv=not selected_month)
        if destination is not None:
            contents = simulation_export(history, config, government, selected_index=index,
                                         csv_format=destination.suffix.lower() == ".csv")
            self._save_export(destination, contents)

    def _export_experiment(self) -> None:
        comparison = self.experiment_dashboard.comparison
        if comparison is None:
            return
        destination = self._export_destination("urbansim-m6-comparison.json")
        if destination is not None:
            self._save_export(destination, json_text(comparison))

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
        if path.suffix.lower() in {".csv", ".json"}:
            return path.with_suffix(extension)
        return path.with_name(path.name + extension)

    def _save_export(self, path: Path, contents: str) -> None:
        try:
            write_new_export(path, contents)
        except FileExistsError:
            QMessageBox.warning(self, "Export could not be saved", "The file already exists. Choose a new filename.")
        except OSError as error:
            QMessageBox.warning(self, "Export could not be saved", str(error))
        else:
            self.statusBar().showMessage(f"Export saved to {path}", 6000)

    def _update_simulation_status(self, state: str, count: int, total: int) -> None:
        self._simulation_status = state
        labels = {
            "uninitialized": "Not initialized",
            "initializing": "Initializing…",
            "ready": "Ready",
            "running": "Running",
            "paused": "Paused",
            "completed": "Completed",
            "failed": "Failed",
        }
        self.simulation_status.setText(labels.get(state, state.title()))
        if state == "uninitialized":
            self.month_label.setText("No simulation loaded")
        elif state == "initializing":
            self.month_label.setText(f"Preparing month 0 of {total}")
        elif state in {"ready", "paused", "completed", "failed"}:
            self.month_label.setText(f"Month {count} of {total}")
        self.play_button.setEnabled(state in {"ready", "paused"})
        self.play_button.setText("Resume" if state == "paused" else "Start")
        self.pause_button.setEnabled(state == "running")
        self.step_button.setEnabled(state in {"ready", "paused"})
        self.reset_button.setEnabled(state in {"ready", "paused", "completed", "failed"})
        self.configuration_panel.initialize_button.setEnabled(state != "running" and state != "initializing")
        self.progress.setEnabled(state not in {"uninitialized", "initializing"})

    def _simulation_completed(self) -> None:
        self.statusBar().showMessage("Simulation completed; monthly metrics are available for inspection", 6000)

    def _simulation_failed(self, message: str) -> None:
        self.simulation_status.setText("Failed")
        self.simulation_status.setToolTip(message)
        self.statusBar().showMessage(f"Simulation error: {message}", 10000)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API override.
        if hasattr(self, "_simulation_thread") and self._simulation_thread.isRunning():
            self._simulation_thread.quit()
            self._simulation_thread.wait()
        super().closeEvent(event)

    def _select_navigation(self, name: str) -> None:
        """Update context without replacing the persistent workspace widget."""
        self.section_label.setText(name.upper())
        page_mapping = {
            "Overview": (self.map_widget, "Geographical workspace"),
            "Economy": (self.dashboard, "Economy overview"),
            "Agents and households": (self.dashboard, "People and households"),
            "Businesses and institutions": (self.dashboard, "Firm performance"),
            "Infrastructure": (self.map_widget, "Geographical workspace"),
            "Experiments": (self.experiment_dashboard, "Saved M6 experiments"),
            "Configuration": (self.configuration_panel, "Simulation setup"),
        }
        page, title = page_mapping[name]
        self.workspace_stack.setCurrentWidget(page)
        self.workspace_title.setText(title)
        if page is self.map_widget:
            self.map_status.setText("OFFLINE MAP · M4 PILOT")
        elif page is self.experiment_dashboard:
            self.map_status.setText("SAVED M6 RESULTS")
        else:
            self.map_status.setText("SYNTHETIC SIMULATION")
        if name == "Agents and households":
            self.dashboard.tabs.setCurrentIndex(1)
        elif name == "Businesses and institutions":
            self.dashboard.tabs.setCurrentIndex(2)
        elif name == "Economy":
            self.dashboard.tabs.setCurrentIndex(0)
        if self._selected_feature is None:
            self.inspector_title.setText(f"{name} context")
            self.inspector_message.setText(
                "Select a feature in Overview or Infrastructure to inspect its source and attributes."
            )
        self.statusBar().showMessage(f"{name} selected | map state preserved", 3000)

    def _show_feature_details(self, details: dict) -> None:
        """Render only the validated, one-feature record returned by Python."""
        self._selected_feature = details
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

    def _clear_inspector_rows(self) -> None:
        while self.inspector_attributes_layout.count():
            item = self.inspector_attributes_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _set_left_sidebar_visible(self, visible: bool) -> None:
        self.left_sidebar.setVisible(visible)

    def _set_right_sidebar_visible(self, visible: bool) -> None:
        self.right_sidebar.setVisible(visible)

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
