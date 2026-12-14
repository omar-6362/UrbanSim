"""Installation and source-data diagnostics for the native desktop."""

from dataclasses import asdict, dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys
from tempfile import TemporaryFile

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout

from urbansim.project_data import check_distribution
from urbansim_app import __version__


@dataclass(frozen=True, slots=True)
class Check:
    name: str
    status: str
    detail: str


def environment_checks(root: Path, export_directory: Path) -> tuple[Check, ...]:
    checks = [Check("Python and application", "Passed",
                    f"Python {sys.version.split()[0]} · UrbanSim {__version__}\nExecutable: {sys.executable}\nData root: {root}")]
    for name in ("PySide6-Essentials", "PySide6-Addons", "PySide6-WebEngine", "geopandas", "pyogrio", "networkx"):
        try:
            checks.append(Check(name, "Passed", f"Installed metadata: {version(name)}"))
        except PackageNotFoundError:
            checks.append(Check(name, "Unavailable", "Package metadata missing in this interpreter or bundle."))
    if not (root / "data/distribution-v1.json").is_file():
        checks.append(Check("Distribution manifest", "Unavailable", "data/distribution-v1.json is missing."))
        checks.append(Check("M4 and archived M6 checksums", "Not checked", "A distribution manifest is required."))
    else:
        try:
            groups = check_distribution(root)
            if set(groups) != {"m4_git", "m4_git_reuse_terms_unresolved", "m6_git"}:
                raise ValueError("The manifest is missing expected M4 or M6 groups.")
            for group, (checked, expected, errors) in groups.items():
                label = "Archived M6" if group == "m6_git" else "M4 source files"
                if group == "m4_git_reuse_terms_unresolved":
                    label += " (reuse terms unresolved)"
                detail = f"{checked}/{expected} files read and hashed."
                if errors:
                    detail += "\n" + "\n".join(errors)
                checks.append(Check(label, "Failed" if errors else "Passed", detail))
        except (OSError, KeyError, ValueError, TypeError) as error:
            checks.append(Check("Distribution manifest", "Failed", str(error)))
    try:
        with TemporaryFile(dir=export_directory) as stream:
            stream.write(b"UrbanSim")
        checks.append(Check("Export directory", "Passed", f"Temporary write succeeded in {export_directory}."))
    except OSError as error:
        checks.append(Check("Export directory", "Failed", f"{export_directory}: {error}"))
    return tuple(checks)


class DiagnosticsDialog(QDialog):
    refresh_requested = Signal()
    export_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("UrbanSim diagnostics")
        self.resize(720, 560)
        self._checks = ()
        layout = QVBoxLayout(self)
        self.report_view = QPlainTextEdit()
        self.report_view.setReadOnly(True)
        layout.addWidget(self.report_view)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.refresh = QPushButton("Run checks")
        self.refresh.clicked.connect(self.refresh_requested)
        self.save = QPushButton("Export report")
        self.save.clicked.connect(self._export)
        self.save.setEnabled(False)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for item in (self.refresh, self.save, close):
            buttons.addWidget(item)

    def set_running(self):
        self.refresh.setEnabled(False)
        self.save.setEnabled(False)
        self.report_view.setPlainText("Not checked yet · reading the installation and source manifest…")

    def show_checks(self, checks):
        self._checks = tuple(checks)
        self.report_view.setPlainText("\n\n".join(
            f"{item.status} · {item.name}\n{item.detail}" for item in self._checks
        ))
        self.refresh.setEnabled(True)
        self.save.setEnabled(True)

    def _export(self):
        self.export_requested.emit(tuple(asdict(check) for check in self._checks))
