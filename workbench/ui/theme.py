from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

LIGHT = {
    "bg": "#f6f6f7", "surface": "#ffffff", "surface2": "#f1f1f3", "border": "#e3e3e6", "border_strong": "#cfcfd4",
    "text": "#1b1b1f", "muted": "#6b6b74", "accent": "#2f6fed", "accent_hover": "#2559cc", "accent_soft": "#e8effe",
    "danger": "#d93036", "ok": "#1f8a4c", "warn": "#b45309",
}
DARK = {
    "bg": "#121214", "surface": "#1b1b1e", "surface2": "#232327", "border": "#2c2c31", "border_strong": "#3a3a40",
    "text": "#ececef", "muted": "#9d9da6", "accent": "#5b8cff", "accent_hover": "#7aa2ff", "accent_soft": "#1e2a44",
    "danger": "#ff6b6b", "ok": "#4cc38a", "warn": "#f59e0b",
}

T = dict(LIGHT)

QSS = """
* {{ font-size: 13px; }}
QMainWindow, QWidget#Root, QStackedWidget#Pages, QWidget#Page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {bg}; color: {text}; }}
QWidget {{ color: {text}; }}
QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; padding: 4px 6px; }}

QWidget#Sidebar {{ background: {surface}; border-right: 1px solid {border}; }}
QLabel#Brand {{ font-size: 15px; font-weight: 600; padding: 2px 4px; }}
QLabel#BrandSub {{ color: {muted}; font-size: 11px; padding: 0 4px; }}
QListWidget#Nav {{ background: transparent; border: none; outline: none; }}
QListWidget#Nav::item {{ padding: 7px 10px; border-radius: 6px; margin: 1px 0; color: {text}; }}
QListWidget#Nav::item:hover {{ background: {surface2}; }}
QListWidget#Nav::item:selected {{ background: {accent_soft}; color: {accent}; font-weight: 600; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: {surface}; border: 1px solid {border_strong}; border-radius: 7px; padding: 6px 8px;
    selection-background-color: {accent}; selection-color: white;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {accent}; }}
QLineEdit#Search {{ padding: 8px 12px; border-radius: 9px; font-size: 14px; }}
QLineEdit[mono="true"], QPlainTextEdit[mono="true"] {{ font-family: "Cascadia Mono", "Consolas", "JetBrains Mono", monospace; }}
QLineEdit#BigOut {{ font-family: "Cascadia Mono", "Consolas", monospace; font-size: 18px; padding: 10px 12px; }}
QComboBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
QAbstractSpinBox {{ padding-right: 22px; }}
QAbstractSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 20px; border: none; background: transparent; margin-top: 2px; }}
QAbstractSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 20px; border: none; background: transparent; margin-bottom: 2px; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {surface2}; border-radius: 4px; }}
QAbstractSpinBox::up-arrow {{ image: url({up}); width: 9px; height: 9px; }}
QAbstractSpinBox::down-arrow {{ image: url({down}); width: 9px; height: 9px; }}
QComboBox QAbstractItemView {{ background: {surface}; border: 1px solid {border}; selection-background-color: {accent_soft}; selection-color: {text}; outline: none; }}

QPushButton {{ background: {surface}; border: 1px solid {border_strong}; border-radius: 7px; padding: 6px 14px; }}
QPushButton:hover {{ background: {surface2}; }}
QPushButton:disabled {{ color: {muted}; background: {surface2}; border-color: {border}; }}
QPushButton[primary="true"] {{ background: {accent}; color: white; border: 1px solid {accent}; font-weight: 600; padding: 8px 20px; }}
QPushButton[primary="true"]:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QPushButton[primary="true"]:disabled {{ background: {border_strong}; border-color: {border_strong}; color: {surface}; }}
QPushButton[flat="true"] {{ background: transparent; border: none; color: {muted}; padding: 4px 8px; }}
QPushButton[flat="true"]:hover {{ color: {text}; background: {surface2}; }}
QPushButton[danger="true"] {{ color: {danger}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {border_strong}; background: {surface}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; image: url({check}); }}

QFrame#Card {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#Card:hover {{ border-color: {accent}; }}
QLabel#CardTitle {{ font-weight: 600; font-size: 13.5px; background: transparent; }}
QLabel#CardBlurb {{ color: {muted}; font-size: 12px; background: transparent; }}
QFrame#Panel {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#DropZone {{ background: {surface}; border: 2px dashed {border_strong}; border-radius: 12px; }}
QFrame#DropZone[hot="true"] {{ border-color: {accent}; background: {accent_soft}; }}

QLabel[role="title"] {{ font-size: 21px; font-weight: 600; }}
QLabel[role="section"] {{ color: {muted}; font-size: 11px; font-weight: 600; letter-spacing: 0.6px; }}
QLabel[role="muted"] {{ color: {muted}; }}
QLabel[role="ok"] {{ color: {ok}; }}
QLabel[role="error"] {{ color: {danger}; }}
QLabel[role="help"] {{ color: {muted}; font-size: 11.5px; }}

QListWidget#Files, QTreeWidget, QTableWidget, QListWidget#Results {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; outline: none; alternate-background-color: {surface2}; }}
QListWidget#Files::item, QListWidget#Results::item {{ padding: 6px 8px; border-bottom: 1px solid {border}; }}
QListWidget#Files::item:selected, QListWidget#Results::item:selected, QTableWidget::item:selected {{ background: {accent_soft}; color: {text}; }}
QListWidget#Thumbs {{ background: {bg}; border: none; outline: none; }}
QListWidget#Thumbs::item {{ border: 2px solid transparent; border-radius: 6px; padding: 6px; color: {muted}; }}
QListWidget#Thumbs::item:selected {{ border-color: {accent}; background: {accent_soft}; color: {text}; }}
QHeaderView::section {{ background: {surface2}; border: none; border-bottom: 1px solid {border}; padding: 6px 8px; font-weight: 600; color: {muted}; }}

QProgressBar {{ background: {surface2}; border: none; border-radius: 3px; height: 6px; max-height: 6px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 3px; }}
QSlider::groove:horizontal {{ height: 4px; background: {border_strong}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {surface}; border: 2px solid {accent}; width: 14px; height: 14px; margin: -7px 0; border-radius: 9px; }}
QTabBar::tab {{ background: transparent; border: none; padding: 8px 14px; color: {muted}; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {accent}; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {border_strong}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {border_strong}; border-radius: 4px; min-width: 30px; }}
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
                      (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "muted")]:
        pal.setColor(role, QColor(T[key]))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    app.setPalette(pal)
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "Helvetica Neue", "Arial"])
    f.setPointSizeF(9.75)
    app.setFont(f)
    assets = Path(__file__).parent / "assets"
    icons = {k: (assets / f"{k}.svg").as_posix() for k in ("check", "up", "down")}
    app.setStyleSheet(QSS.format(**icons, **T))
    return dark
