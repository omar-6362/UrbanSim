"""Native read-only finance workspace and confirmed worker commands."""

from uuid import UUID, uuid4

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from urbansim.economy.model import FinancialPartyType
from urbansim_app.financial_inspection import FinanceCommand, FinanceLookup, HISTORICAL_SECTIONS


class FinancePanel(QWidget):
    lookup = Signal(object)
    submit = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.run_id = None
        self.selected_month = None
        self.historical_selection = False
        self.request = None
        self._answered_request = None
        self.pending = None
        self.status = "uninitialized"
        layout = QVBoxLayout(self)
        self.scope_note = QLabel()
        self.scope_note.setWordWrap(True)
        self.scope_note.setObjectName("MutedText")
        layout.addWidget(self.scope_note)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addLayout(form)
        self.section = QComboBox()
        self.section.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.section.setMinimumContentsLength(12)
        self.section.addItems(("Bank", "Deposits", "Loans", "Loan schedules", "Loan accruals", "Loan events",
                               "Government", "Wage tax", "Fiscal events", "External trade", "Trade allocations", "Accounts",
                               "Journals", "Account journals", "Opening balances", "Adaptation",
                               "Firms", "Households", "Individuals"))
        self.lookup_id = QLineEdit()
        self.lookup_id.setPlaceholderText("Optional full UUID")
        self.offset = QSpinBox()
        self.offset.setRange(0, 1_000_000)
        self.inspect_button = QPushButton("Inspect section")
        self.inspect_button.clicked.connect(self.inspect)
        self.use_published_month = QCheckBox("Published month")
        self.use_published_month.setToolTip("Use the month selected above for this lookup.")
        self.use_published_month.setEnabled(False)
        form.addRow("Section", self.section)
        form.addRow("Record UUID", self.lookup_id)
        form.addRow("Offset", self.offset)
        form.addRow(self.use_published_month)
        self.offset.setToolTip("Each page contains up to 25 records.")
        form.addRow(self.inspect_button)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setMinimumHeight(140)
        layout.addWidget(self.result)
        for signal in (self.section.currentIndexChanged, self.lookup_id.textChanged, self.offset.valueChanged,
                       self.use_published_month.toggled):
            signal.connect(self._selection_changed)

        operations = QGroupBox("Financial operations")
        operations.setCheckable(True)
        operations.setChecked(False)
        layout.addWidget(operations)
        fields = QFormLayout(operations)
        fields.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.kind = QComboBox()
        self.kind.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.kind.setMinimumContentsLength(12)
        for label, key in (("Firm loan", "loan"), ("Defaulted loan recovery", "recovery"),
                           ("Setup government debt", "debt"), ("Setup procurement", "procurement"),
                           ("Setup household transfer", "transfer")):
            self.kind.addItem(label, key)
        self.target = QLineEdit()
        self.holder = QComboBox()
        for kind in (FinancialPartyType.FIRM, FinancialPartyType.HOUSEHOLD, FinancialPartyType.BANK):
            self.holder.addItem(kind.value, kind)
        self.amount = QLineEdit()
        self.interest = QLineEdit("0")
        self.weights = QLineEdit()
        self.weights.setPlaceholderText("Comma-separated integer weights")
        self.command_button = QPushButton("Review action")
        self.command_button.clicked.connect(self.confirm)
        self.command_result = QPlainTextEdit()
        self.command_result.setReadOnly(True)
        self.command_result.setMaximumHeight(100)
        for label, control in (
            ("Operation", self.kind), ("Target UUID", self.target), ("Principal or payment (paise)", self.amount),
            ("Recovery interest (paise)", self.interest), ("Loan repayment weights", self.weights), ("Debt holder type", self.holder)
        ):
            caption = QLabel(label)
            caption.setWordWrap(True)
            fields.addRow(caption, control)
        fields.addRow(self.command_button)
        layout.addWidget(self.command_result)
        self.kind.currentIndexChanged.connect(self._update_operation_fields)
        self._update_operation_fields()

    def _update_operation_fields(self):
        kind = self.kind.currentData()
        self.holder.setEnabled(kind == "debt")
        self.interest.setEnabled(kind == "recovery")
        self.weights.setEnabled(kind == "loan")
        self.target.setPlaceholderText({
            "loan": "Firm UUID", "recovery": "Loan UUID", "debt": "Debt holder UUID",
            "procurement": "Firm UUID", "transfer": "Household UUID",
        }[kind])
        self.set_status(self.status)

    def _selection_changed(self):
        self.request = None
        self._answered_request = None
        self.result.clear()
        self._update_scope()
        self.lookup_id.setPlaceholderText({
            "Deposits": "Optional deposit or depositor UUID",
            "Loan schedules": "Loan UUID (required)", "Loan accruals": "Optional loan UUID",
            "Loan events": "Optional loan UUID", "Wage tax": "Optional person UUID",
            "Fiscal events": "Optional government or counterparty UUID", "External trade": "Optional trade event UUID",
            "Trade allocations": "Trade event UUID (required)",
            "Account journals": "Account UUID (required)", "Opening balances": "Optional account UUID",
        }.get(self.section.currentText(), "Optional full UUID"))

    def set_run(self, run_id):
        self.run_id = run_id
        self.pending = None
        self._selection_changed()
        self.command_result.clear()
        self.set_status(self.status)

    def set_month(self, month, *, historical=False):
        if month != self.selected_month or historical != self.historical_selection:
            self.selected_month = month
            self.historical_selection = historical
            self._selection_changed()

    def set_status(self, status):
        previous = self.status
        self.status = status
        if status != previous and status in {"running", "initializing", "cancelling", "cancelled", "failed"}:
            self._selection_changed()
        else:
            self._update_scope()

    def _update_scope(self):
        published_only = self.historical_selection or (self.selected_month is not None and self.status in {"cancelled", "failed"})
        available = self.selected_month is not None and self.section.currentText() in HISTORICAL_SECTIONS
        self.use_published_month.setEnabled(available and not published_only)
        if published_only:
            self.scope_note.setText(f"Published close · {self.selected_month:%b %Y}. Current balances and operations require the live view.")
        elif available and self.use_published_month.isChecked():
            self.scope_note.setText(f"Lookups use the published close for {self.selected_month:%b %Y}.")
        else:
            self.scope_note.setText("Lookups and operations use the current worker boundary. Use Published month to inspect retained figures.")
        fiscal = self.kind.currentData() in {"debt", "procurement", "transfer"}
        scoped = published_only or (available and self.use_published_month.isChecked())
        self.inspect_button.setEnabled(bool(self.run_id) and (
            self.status in {"ready", "paused", "completed"} or (scoped and self.status in {"cancelled", "failed"})
        ))
        self.command_button.setEnabled(bool(self.run_id) and self.pending is None and not scoped and
                                       self.status in ({"ready"} if fiscal else {"ready", "paused"}))

    def inspect(self):
        if not self.inspect_button.isEnabled():
            return
        try:
            identifier = UUID(self.lookup_id.text().strip()) if self.lookup_id.text().strip() else None
        except ValueError:
            self.result.setPlainText("Enter a valid full UUID.")
            return
        published_only = self.historical_selection or self.status in {"cancelled", "failed"}
        requested_published = self.use_published_month.isEnabled() and self.use_published_month.isChecked()
        month = self.selected_month if published_only or requested_published else None
        self.request = FinanceLookup(self.run_id, uuid4(), self.section.currentText(), identifier, self.offset.value(), month)
        self._answered_request = None
        self.result.setPlainText("Waiting for worker boundary…")
        self.lookup.emit(self.request)

    def show_report(self, request, text):
        if request == self.request:
            self.result.setPlainText(text)
            self._answered_request = request

    def inspection_report(self):
        if self._answered_request is None:
            return None
        request = self._answered_request
        report = {"inspection_scope": "finance_boundary_lookup", "run_id": request.run_id,
                  "section": request.section, "record_id": request.identifier, "offset": request.offset,
                  "money_unit": "integer INR paise", "report": self.result.toPlainText()}
        if request.month is not None:
            report.update(inspection_scope="published_finance_month", month=request.month)
        return report

    def confirm(self):
        run_id = self.run_id
        kind = self.kind.currentData()
        try:
            command = FinanceCommand(
                uuid4(), kind, UUID(self.target.text().strip()), int(self.amount.text()),
                int(self.interest.text()) if kind == "recovery" else 0,
                tuple(int(x.strip()) for x in self.weights.text().split(",")) if kind == "loan" else (),
                self.holder.currentData(),
            )
            if command.paise < 0 or command.interest_paise < 0 or (not command.paise and not command.interest_paise):
                raise ValueError("Enter positive amounts in integer paise.")
        except ValueError as error:
            self.command_result.setPlainText(str(error))
            return
        answer = QMessageBox.question(
            self, "Confirm operation",
            f"{self.kind.currentText()} for {command.target}\n"
            f"Principal or payment: {command.paise} paise\nInterest: {command.interest_paise} paise\n"
            f"Repayment weights: {command.repayment_weights or 'not used'}\n"
            f"Debt holder type: {command.holder_type.value if kind == 'debt' else 'not used'}\n"
            "Submit to the current run?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes and self.run_id == run_id and self.command_button.isEnabled():
            self.pending = command.token
            self.command_button.setEnabled(False)
            self.submit.emit(run_id, command)

    def show_operation(self, run_id, record):
        if run_id != self.run_id or record.command.token != self.pending:
            return
        self.pending = None
        self.command_result.setPlainText(
            f"Operation {record.sequence} · {record.status} · {record.month}\n"
            f"Event: {record.event_id or 'unavailable'}\nJournal: {record.journal_id or 'unavailable'}\n"
            f"{record.reason or ''}"
        )
        self.set_status(self.status)

    def reject_pending(self, reason):
        self.pending = None
        self.command_result.setPlainText(reason)
        self.set_status(self.status)
