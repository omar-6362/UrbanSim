"""Central color and widget styles for the desktop application."""

from __future__ import annotations

from typing import Literal

from PySide6.QtWidgets import QApplication


ThemeName = Literal["dark", "light"]

_PALETTES: dict[ThemeName, dict[str, str]] = {
    "dark": {
        "window": "#080B14",
        "panel": "#101827",
        "panel_raised": "#141F32",
        "line": "#26354C",
        "text": "#E6F1FF",
        "muted": "#8FA4BD",
        "accent": "#00E5FF",
        "accent_hover": "#59EEFF",
        "blue": "#287BFF",
        "magenta": "#FF36C7",
        "violet": "#9D5CFF",
        "teal": "#00E6B8",
        "amber": "#FFB020",
        "disabled": "#58687D",
    },
    "light": {
        "window": "#F2F6FC",
        "panel": "#FFFFFF",
        "panel_raised": "#E9F1FA",
        "line": "#CBD7E5",
        "text": "#172337",
        "muted": "#596B82",
        "accent": "#007B91",
        "accent_hover": "#006679",
        "blue": "#245FCC",
        "magenta": "#B52587",
        "violet": "#7041BD",
        "teal": "#007F68",
        "amber": "#946000",
        "disabled": "#8290A1",
    },
}


def stylesheet(theme: ThemeName) -> str:
    """Return the shared Qt stylesheet for one supported theme."""
    colors = _PALETTES[theme]
    return f"""
        QWidget {{
            color: {colors['text']};
            background-color: transparent;
            font-family: "Segoe UI";
            font-size: 10pt;
        }}
        QMainWindow, QSplitter#ContentSplitter, QSplitter#WorkspaceSplitter,
        QMenuBar, QStatusBar {{
            background-color: {colors['window']};
        }}
        QMenuBar {{
            padding: 5px 8px;
            border-bottom: 1px solid {colors['line']};
        }}
        QMenuBar::item {{ padding: 6px 10px; border-radius: 4px; }}
        QMenuBar::item:selected, QMenu::item:selected {{
            background-color: {colors['panel_raised']};
            color: {colors['accent']};
        }}
        QMenu {{
            background-color: {colors['panel']};
            border: 1px solid {colors['line']};
            padding: 5px;
        }}
        QMenu::item {{ padding: 7px 24px 7px 10px; border-radius: 4px; }}
        QFrame#Sidebar, QFrame#TimelinePanel {{
            background-color: {colors['panel']};
            border: 1px solid {colors['line']};
            border-radius: 8px;
        }}
        QFrame#Workspace {{
            background-color: {colors['window']};
            border: 1px solid {colors['line']};
            border-radius: 8px;
        }}
        QFrame#PlaceholderCard, QFrame#InspectorCard {{
            background-color: {colors['panel']};
            border: 1px solid {colors['line']};
            border-radius: 10px;
        }}
        QFrame#MetricCard {{ background-color: {colors['panel_raised']}; border: 1px solid {colors['line']}; border-radius: 8px; }}
        QLabel#MetricValue {{ color: {colors['accent']}; font-size: 17pt; font-weight: 700; }}
        QLabel#MetricCaption, QLabel#ConfigurationSummary, QLabel#ActiveConfiguration {{ color: {colors['muted']}; font-size: 9pt; }}
        QGroupBox {{ color: {colors['accent']}; border: 1px solid {colors['line']}; border-radius: 7px; margin-top: 10px; padding: 9px; font-weight: 600; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
        QTableView {{ background-color: {colors['panel']}; alternate-background-color: {colors['panel_raised']}; gridline-color: {colors['line']}; border: 1px solid {colors['line']}; border-radius: 5px; }}
        QTableView::item {{ padding: 2px 5px; }}
        QTableView::item:selected {{ background-color: {colors['line']}; color: {colors['text']}; }}
        QHeaderView::section {{ background-color: {colors['panel_raised']}; color: {colors['accent']}; border: 0; border-bottom: 1px solid {colors['line']}; padding: 6px; font-weight: 600; }}
        QTabWidget::pane {{ border: 1px solid {colors['line']}; border-radius: 6px; }}
        QTabBar::tab {{ background-color: {colors['panel_raised']}; border: 1px solid {colors['line']}; padding: 6px 10px; }}
        QTabBar::tab:selected {{ color: {colors['accent']}; border-bottom: 2px solid {colors['accent']}; }}
        QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QLineEdit, QPlainTextEdit {{ background-color: {colors['panel_raised']}; border: 1px solid {colors['line']}; border-radius: 5px; padding: 5px; }}
        QPlainTextEdit {{ padding: 7px; selection-background-color: {colors['line']}; selection-color: {colors['text']}; }}
        QCheckBox {{ spacing: 7px; }}
        QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QLineEdit:focus,
        QPlainTextEdit:focus, QPushButton:focus, QToolButton:focus {{
            border: 1px solid {colors['accent']};
        }}
        QScrollArea#InspectorScroll, QScrollArea#PanelScroll {{ background: transparent; border: 0; }}
        QFrame#InspectorAttributeRow {{ background: transparent; border-bottom: 1px solid {colors['line']}; }}
        QLabel#InspectorSection {{ color: {colors['accent']}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; margin-top: 9px; }}
        QLabel#InspectorAttributeKey {{ color: {colors['muted']}; font-size: 9pt; }}
        QLabel#InspectorAttributeValue, QLabel#InspectorDetail {{ color: {colors['text']}; font-size: 10pt; }}
        QPushButton#ClearSelectionButton {{ margin-top: 10px; color: {colors['accent']}; }}
        QWidget#MapWorkspace {{
            background-color: {colors['window']};
            border: 1px solid {colors['line']};
            border-radius: 8px;
        }}
        QLabel#MapLoading, QLabel#MapError {{
            background-color: {colors['window']};
            color: {colors['muted']};
            font-size: 10pt;
            letter-spacing: 1px;
            padding: 24px;
        }}
        QLabel#MapError {{ color: {colors['amber']}; }}
        QLabel#ApplicationTitle {{ font-size: 15pt; font-weight: 700; }}
        QLabel#PanelTitle {{ font-size: 11pt; font-weight: 700; }}
        QLabel#Kicker {{
            color: {colors['accent']};
            font-size: 8pt;
            font-weight: 700;
            letter-spacing: 1px;
        }}
        QLabel#MutedText {{ color: {colors['muted']}; }}
        QLabel#PlaceholderIcon {{
            color: {colors['accent']};
            font-size: 34pt;
            font-weight: 300;
        }}
        QLabel#StatusPill {{
            background-color: {colors['panel_raised']};
            color: {colors['teal']};
            border: 1px solid {colors['line']};
            border-radius: 9px;
            padding: 5px 10px;
            font-size: 8pt;
            font-weight: 700;
        }}
        QPushButton, QToolButton {{
            background-color: {colors['panel_raised']};
            border: 1px solid {colors['line']};
            border-radius: 6px;
            padding: 7px 10px;
        }}
        QPushButton:hover, QToolButton:hover {{
            border-color: {colors['accent']};
            color: {colors['accent']};
        }}
        QPushButton:checked {{
            background-color: {colors['panel_raised']};
            border-color: {colors['accent']};
            color: {colors['accent']};
        }}
        QPushButton:disabled, QToolButton:disabled {{
            color: {colors['disabled']};
            background-color: {colors['panel']};
            border-color: {colors['line']};
        }}
        QToolButton#SidebarArrow {{
            min-width: 26px;
            max-width: 26px;
            min-height: 26px;
            max-height: 26px;
            padding: 0;
            color: {colors['accent']};
        }}
        QPushButton#PrimaryButton {{
            background-color: {colors['blue']};
            border-color: {colors['blue']};
            color: #FFFFFF;
            font-weight: 700;
        }}
        QPushButton#PrimaryButton:disabled {{ background-color: {colors['panel']}; border-color: {colors['line']}; color: {colors['disabled']}; }}
        QProgressBar {{
            background-color: {colors['panel_raised']};
            border: 1px solid {colors['line']};
            border-radius: 4px;
            min-height: 9px;
            max-height: 9px;
            text-visible: false;
        }}
        QProgressBar::chunk {{
            background-color: {colors['accent']};
            border-radius: 3px;
        }}
        QSlider::groove:horizontal {{ background-color: {colors['line']}; height: 4px; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background-color: {colors['accent']}; width: 14px; margin: -5px 0; border-radius: 7px; }}
        QSlider::handle:horizontal:disabled {{ background-color: {colors['disabled']}; }}
        QSplitter::handle {{ background-color: {colors['line']}; }}
        QSplitter::handle:horizontal {{ width: 4px; }}
        QSplitter::handle:vertical {{ height: 4px; }}
        QToolTip {{
            background-color: {colors['panel_raised']};
            color: {colors['text']};
            border: 1px solid {colors['line']};
            padding: 5px;
        }}
    """


def apply_theme(application: QApplication, theme: ThemeName) -> None:
    """Apply a theme without replacing any widgets or their state."""
    application.setStyleSheet(stylesheet(theme))
