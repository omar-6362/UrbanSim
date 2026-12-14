"""Controls for a single native experiment job."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from urbansim.economy.experiments import M6_BASELINE_CONFIG, M6_EXPERIMENT_IDS
from urbansim_app.experiment_worker import ExperimentRequest, ExperimentWorker


class ExperimentControls(QWidget):
    published = Signal(object, object)
    began = Signal()

    def __init__(self):
        super().__init__()
        self.worker = None
        self.kind = "M6"
        self.config_provider = lambda: M6_BASELINE_CONFIG
        self.can_start = lambda: True
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addLayout(form)
        self.base = QComboBox()
        self.base.addItems(("Compact baseline", "Configuration draft"))
        self.individuals = QSpinBox()
        self.firms = QSpinBox()
        self.positions = QSpinBox()
        for widget, upper, value in (
            (self.individuals, 10000, M6_BASELINE_CONFIG.population),
            (self.firms, 1000, M6_BASELINE_CONFIG.firm_count),
            (self.positions, 100, M6_BASELINE_CONFIG.positions_per_firm),
        ):
            widget.setRange(1, upper)
            widget.setValue(value)
        self.scenario = QComboBox()
        self.scenario.addItem("All official scenarios", M6_EXPERIMENT_IDS)
        for scenario in M6_EXPERIMENT_IDS:
            self.scenario.addItem(scenario, (scenario,))
        self.scenario.addItem("Choose a subset")
        self.scenario_subset = QWidget()
        choices = QVBoxLayout(self.scenario_subset)
        choices.setContentsMargins(0, 0, 0, 0)
        self.scenario_choices = {scenario: QCheckBox(scenario) for scenario in M6_EXPERIMENT_IDS}
        for choice in self.scenario_choices.values():
            choices.addWidget(choice)
        self.scenario_subset.hide()
        self.scenario.currentIndexChanged.connect(self._update_scenario_subset)
        self.seeds = QLineEdit("2026")
        self.directory = QLineEdit()
        self.directory.setPlaceholderText("Dedicated experiment directory")
        self.choose = QPushButton("Browse directories")
        self.choose.clicked.connect(self._browse)
        self.resume = QCheckBox("Resume matching completed checkpoints")
        for name, widget in (
            ("Base settings", self.base), ("Individuals", self.individuals),
            ("Firms", self.firms), ("Positions per firm", self.positions),
            ("Scenario", self.scenario), ("", self.scenario_subset), ("Seed(s), comma separated", self.seeds),
            ("Output directory", self.directory),
        ):
            form.addRow(name, widget)
        form.addRow(self.choose)
        form.addRow(self.resume)
        self.buttons = (QPushButton("Run comparison"), QPushButton("Cancel experiment"))
        self.buttons[0].clicked.connect(self.start)
        self.buttons[1].clicked.connect(self.stop)
        self.buttons[1].setEnabled(False)
        for button in self.buttons:
            layout.addWidget(button)
        self.message = QLabel("Experiments use 12 months per arm. Scale controls override the base. "
                              "Optional banking, fiscal, trade and shock settings are not imported from the draft.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.last_pair_count = 0
        self.total_pairs = 0

    def _browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Select experiment directory")
        if folder:
            self.directory.setText(folder)

    def select_kind(self, kind):
        self.kind = kind
        for widget in (self.scenario, self.directory, self.choose, self.resume):
            widget.setEnabled(kind == "M6")
        self._update_scenario_subset()

    def _update_scenario_subset(self):
        self.scenario_subset.setVisible(self.kind == "M6" and self.scenario.currentData() is None)

    def is_running(self):
        return self.worker is not None and self.worker.isRunning()

    def start(self):
        if self.worker is not None:
            return
        if not self.can_start():
            self.message.setText("Pause at a closed month or finish the active simulation first.")
            return
        try:
            seeds = tuple(int(item.strip()) for item in self.seeds.text().split(","))
            config = self.config_provider() if self.base.currentIndex() == 1 else M6_BASELINE_CONFIG
            config = replace(config, seed=seeds[0], population=self.individuals.value(),
                             firm_count=self.firms.value(), positions_per_firm=self.positions.value())
            if self.kind == "M6" and not self.directory.text().strip():
                raise ValueError("Choose a dedicated output directory.")
            scenarios = ()
            if self.kind == "M6":
                scenarios = self.scenario.currentData()
                if scenarios is None:
                    scenarios = tuple(name for name, box in self.scenario_choices.items() if box.isChecked())
                    if not scenarios:
                        raise ValueError("Select at least one M6 scenario.")
            request = ExperimentRequest(
                self.kind, config, seeds, scenarios,
                Path(self.directory.text().strip()) if self.kind == "M6" else None,
                self.kind == "M6" and self.resume.isChecked(),
            )
        except (ValueError, TypeError) as error:
            self.message.setText(str(error))
            return
        self.last_pair_count = 0
        self.total_pairs = len(request.scenarios) * len(request.seeds)
        self.worker = ExperimentWorker(request, self)
        self.worker.progress.connect(self._progress)
        self.worker.result.connect(self._receive)
        self.worker.finished.connect(self._finished)
        self.buttons[0].setEnabled(False)
        self.buttons[1].setEnabled(True)
        self.began.emit()
        self.worker.start()

    def _progress(self, message):
        if "pair completed" in message or "checkpoint complete; skipped" in message:
            self.last_pair_count += 1
        prefix = f"{self.last_pair_count}/{self.total_pairs} completed pairs · " if self.total_pairs else ""
        self.message.setText(prefix + message)

    def _receive(self, report, files):
        completed = len(report["completed_pairs"])
        self.message.setText(f"{report['kind']}: {report['status']} · "
                             f"{completed}/{self.total_pairs} completed pairs. {report.get('reason', '')}"
                             if self.total_pairs else f"M5: {report['status']}. {report.get('reason', '')}")
        self.published.emit(report, files)

    def _finished(self):
        self.worker.deleteLater()
        self.worker = None
        self.buttons[0].setEnabled(True)
        self.buttons[1].setEnabled(False)

    def stop(self):
        if self.is_running():
            self.worker.cancel()
            self.buttons[1].setEnabled(False)
            self.message.setText("Cancelling at the next experiment checkpoint…")
