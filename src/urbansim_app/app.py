"""Application startup for the UrbanSim desktop shell."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtWidgets import QApplication

from urbansim_app.main_window import MainWindow
from urbansim_app.theme import apply_theme


def main(arguments: Sequence[str] | None = None) -> int:
    """Create the Qt application and show the main window."""
    argv = list(sys.argv if arguments is None else arguments)
    verify = len(argv) == 3 and argv[1] == "--verify-offline"
    if verify:
        from urbansim_app.offline_check import disable_browser_host_resolution, verify_offline

        disable_browser_host_resolution()
        report_path = Path(argv.pop())
        argv.pop()
    application = QApplication(argv)
    application.setApplicationName("UrbanSim")
    application.setOrganizationName("UrbanSim")
    application.setStyle("Fusion")
    apply_theme(application, "dark")

    window = MainWindow()
    window.show()
    if verify:
        try:
            return verify_offline(window, report_path)
        finally:
            window.close()
            if window.isVisible():
                application.exec()
    return application.exec()
