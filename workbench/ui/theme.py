from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

LIGHT = {
    "bg": "#f3f3f3", "layer": "#f9f9f9", "surface": "#ffffff", "surface2": "#f5f5f5", "hover": "#eaeaea", "selected": "#e6e6e6",
    "border": "#e5e5e5", "border_strong": "#d1d1d1", "control_bottom": "#8a8a8a",
    "text": "#1b1b1b", "muted": "#5c5c5c", "disabled": "#a0a0a0",
    "accent": "#005fb8", "accent_hover": "#196ebf", "on_accent": "#ffffff", "accent_soft": "#e1ecf7",
    "danger": "#c42b1c", "ok": "#0f7b0f", "warn": "#9d5d00",
}
DARK = {
    "bg": "#202020", "layer": "#272727", "surface": "#2d2d2d", "surface2": "#323232", "hover": "#2d2d2d", "selected": "#333333",
    "border": "#3a3a3a", "border_strong": "#454545", "control_bottom": "#8a8a8a",
    "text": "#ffffff", "muted": "#c5c5c5", "disabled": "#787878",
    "accent": "#60cdff", "accent_hover": "#5ab8e5", "on_accent": "#000000", "accent_soft": "#26394a",
    "danger": "#ff99a4", "ok": "#6ccb5f", "warn": "#fce100",
}

T = dict(LIGHT)

BODY = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "Helvetica Neue", "Arial"]
DISPLAY = '"Segoe UI Variable Display", "Segoe UI", "Inter", sans-serif'

QSS = """
* {{ font-size: 14px; }}
QMainWindow, QWidget#Root, QWidget#Sidebar {{ background: {bg}; color: {text}; }}
QWidget {{ color: {text}; }}
QWidget#Layer {{ background: {layer}; border-top: 1px solid {border}; border-left: 1px solid {border}; border-top-left-radius: 8px; }}
QStackedWidget#Pages, QWidget#Page, QScrollArea#PageScroll, QWidget#PageBody {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; padding: 4px 6px; }}

QLineEdit#Search {{ padding: 5px 32px 5px 10px; }}
QListWidget#Nav {{ background: transparent; border: none; outline: none; }}
QPushButton#NavFoot {{ text-align: left; padding: 8px 12px; margin: 0 4px; border-radius: 4px; }}
QPushButton#NavFoot:hover {{ background: {hover}; }}
QLabel#CoreInfo {{ color: {muted}; font-size: 12px; padding: 0 12px; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {surface}; border: 1px solid {border}; border-bottom: 1px solid {control_bottom}; border-radius: 4px; padding: 5px 10px;
    selection-background-color: {accent}; selection-color: {on_accent};
}}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ min-height: 20px; }}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {{ background: {surface2}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-bottom: 2px solid {accent}; background: {surface}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{ color: {disabled}; border-bottom-color: {border}; }}
QLineEdit[mono="true"], QPlainTextEdit[mono="true"] {{ font-family: "Cascadia Mono", "Consolas", "JetBrains Mono", monospace; }}
QLineEdit#BigOut {{ font-family: "Cascadia Mono", "Consolas", monospace; font-size: 18px; padding: 10px 12px; }}
QComboBox {{ padding-right: 30px; border-bottom: 1px solid {border}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
QAbstractSpinBox {{ padding-right: 22px; }}
QAbstractSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 20px; border: none; background: transparent; margin-top: 2px; }}
QAbstractSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 20px; border: none; background: transparent; margin-bottom: 2px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {hover}; border-radius: 3px; }}
QAbstractSpinBox::up-arrow {{ image: url({up}); width: 9px; height: 9px; }}
QAbstractSpinBox::down-arrow {{ image: url({down}); width: 9px; height: 9px; }}
QComboBox QAbstractItemView {{ background: {surface}; border: 1px solid {border}; selection-background-color: {hover}; selection-color: {text}; outline: none; padding: 4px; }}

QPushButton {{ background: {surface}; border: 1px solid {border}; border-bottom-color: {border_strong}; border-radius: 4px; padding: 5px 12px; min-height: 20px; }}
QPushButton:hover {{ background: {surface2}; }}
QPushButton:pressed {{ color: {muted}; }}
QPushButton:disabled {{ color: {disabled}; background: {surface}; border-color: {border}; }}
QPushButton[primary="true"] {{ background: {accent}; color: {on_accent}; border: 1px solid {accent}; padding: 5px 20px; min-width: 96px; }}
QPushButton[primary="true"]:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QPushButton[primary="true"]:disabled {{ background: {border_strong}; border-color: {border_strong}; color: {disabled}; }}
QPushButton[flat="true"] {{ background: transparent; border: none; color: {text}; padding: 5px 10px; }}
QPushButton[flat="true"]:hover {{ background: {hover}; }}
QPushButton[danger="true"] {{ color: {danger}; }}
QPushButton#Crumb {{ background: transparent; border: none; padding: 0; color: {muted}; font-family: {display}; font-size: 28px; font-weight: 600; min-height: 0; }}
QPushButton#Crumb:hover {{ color: {text}; }}
QPushButton#Expander {{ background: transparent; border: none; border-radius: 4px; padding: 0; text-align: left; }}
QPushButton#Expander:hover {{ background: {surface2}; }}
QToolButton#Pin {{ background: transparent; border: none; border-radius: 4px; padding: 0; }}
QToolButton#Pin:hover {{ background: {hover}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 4px; border: 1px solid {control_bottom}; background: {surface}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; image: url({check}); }}

QFrame#Card, QFrame#Panel {{ background: {surface}; border: 1px solid {border}; border-radius: 4px; }}
QFrame#DropZone {{ background: {surface}; border: 1px solid {border}; border-radius: 4px; }}
QFrame#DropZone[hot="true"] {{ border: 1px dashed {accent}; background: {accent_soft}; }}
QFrame#Card > QFrame#DropZone {{ border: none; background: transparent; }}
QFrame#Card > QFrame#DropZone[hot="true"] {{ border: 1px dashed {accent}; background: {accent_soft}; }}
QFrame#CardSep {{ background: {border}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#ToolRow {{ background: transparent; border: 1px solid transparent; border-radius: 4px; }}
QFrame#ToolRow:hover {{ background: {surface}; border-color: {border}; }}
QFrame#Card QLabel, QFrame#Panel QLabel, QFrame#DropZone QLabel, QFrame#ToolRow QLabel, QPushButton#Expander QLabel {{ background: transparent; }}

QLabel[role="title"] {{ font-family: {display}; font-size: 28px; font-weight: 600; }}
QLabel[role="subtitle"] {{ font-size: 20px; font-weight: 600; }}
QLabel[role="section"] {{ font-size: 14px; font-weight: 600; }}
QLabel[role="navhead"] {{ color: {muted}; font-size: 12px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {muted}; }}
QLabel[role="ok"] {{ color: {ok}; }}
QLabel[role="error"] {{ color: {danger}; }}
QLabel[role="help"] {{ color: {muted}; font-size: 12px; }}
QLabel[role="caption"] {{ color: {muted}; font-size: 12px; }}

QListWidget#Files, QTreeWidget, QTableWidget, QListWidget#Results {{ background: {surface}; border: 1px solid {border}; border-radius: 4px; outline: none; alternate-background-color: {surface2}; }}
QTableWidget::item {{ padding: 0 4px; }}
QListWidget#Files {{ border: none; border-top: 1px solid {border}; border-radius: 0; }}
QListWidget#Files::item, QListWidget#Results::item {{ padding: 6px 8px; border-bottom: 1px solid {border}; }}
QListWidget#Files::item:selected, QListWidget#Results::item:selected, QTableWidget::item:selected {{ background: {accent_soft}; color: {text}; }}
QListWidget#Thumbs {{ background: transparent; border: none; outline: none; }}
QListWidget#Thumbs::item {{ border: 2px solid transparent; border-radius: 4px; padding: 6px; color: {muted}; }}
QListWidget#Thumbs::item:selected {{ border-color: {accent}; background: {accent_soft}; color: {text}; }}
QHeaderView::section {{ background: {surface}; border: none; border-bottom: 1px solid {border}; padding: 6px 8px; font-weight: 600; color: {muted}; }}

QLabel#PreviewTile {{ border: 1px solid {border}; }}

QProgressBar {{ background: {border}; border: none; border-radius: 2px; height: 4px; max-height: 4px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 2px; }}
QSlider::groove:horizontal {{ height: 4px; background: {control_bottom}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::sub-page:horizontal:disabled {{ background: {disabled}; }}
QSlider::handle:horizontal {{ background: {accent}; border: 5px solid {surface}; width: 10px; height: 10px; margin: -8px 0; border-radius: 10px; }}
QSlider::handle:horizontal:disabled {{ background: {disabled}; }}
QTabBar::tab {{ background: transparent; border: none; padding: 8px 14px; color: {muted}; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {accent}; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ qproperty-drawBase: 0; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {border_strong}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {border_strong}; border-radius: 3px; min-width: 30px; }}
QSplitter::handle {{ background: {border}; }}
"""


def system_is_dark():
    hints = QGuiApplication.styleHints()
    try:
        return hints.colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:
        return False


def apply(app, dark=None):
    dark = system_is_dark() if dark is None else dark
    T.clear()
    T.update(DARK if dark else LIGHT)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in [(QPalette.Window, "bg"), (QPalette.Base, "surface"), (QPalette.AlternateBase, "surface2"), (QPalette.Text, "text"),
                      (QPalette.WindowText, "text"), (QPalette.Button, "surface"), (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                      (QPalette.HighlightedText, "on_accent"), (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"),
                      (QPalette.PlaceholderText, "muted")]:
        pal.setColor(role, QColor(T[key]))
    app.setPalette(pal)
    f = QFont()
    f.setFamilies(BODY)
    f.setPixelSize(14)
    app.setFont(f)
    assets = Path(__file__).parent / "assets"
    icons = {k: (assets / f"{k}.svg").as_posix() for k in ("check", "up", "down")}
    if dark:
        icons["check"] = (assets / "check-dark.svg").as_posix()
    app.setStyleSheet(QSS.format(**icons, **T, display=DISPLAY))
    return dark
