from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    "home": "M3 9l7-6 7 6v8H3z M8 17v-5h4v5",
    "PDF": "M5 2.5h7l3.5 3.5v11.5H5z M12 2.5V6h3.5",
    "Images": "M2.5 4h15v12h-15z M3 14.5l4.5-4.5 4 4 2-2 3.5 3.5",
    "Media": "M2.5 4.5h15v11h-15z M8.5 7.5l4 2.5-4 2.5z",
    "QR": "M3 3h5v5H3z M12 3h5v5h-5z M3 12h5v5H3z M12 12h2v2h-2z M15 15h2v2h-2z",
    "Security": "M10 2.5l6 2.5v5c0 3.5-2.6 6.3-6 7.5-3.4-1.2-6-4-6-7.5V5z",
    "Color": "M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M10 3v14 M3 10h7",
    "update": "M16 10a6 6 0 1 1-1.8-4.3 M16 3v3.5h-3.5",
    "theme": "M10 3a7 7 0 1 0 0 14z M10 3a7 7 0 0 1 0 14",
    "search": "M13 13l4 4 M14 9A5 5 0 1 1 4 9a5 5 0 0 1 10 0z",
    "pin": "M7 2.5h6l-1 5 3 3H5l3-3z M10 10.5v7",
    "chevron_right": "M8 5l5 5-5 5",
    "chevron_down": "M5 8l5 5 5-5",
    "chevron_up": "M5 12l5-5 5 5",
    "target": "M10 3v9 M6.5 8.5L10 12l3.5-3.5 M4 16.5h12",
    "sliders": "M4 5h12 M4 10h12 M4 15h12 M7 3.5v3 M13 8.5v3 M9 13.5v3",
    "folder": "M2.5 5.5h5l1.5 1.5h8.5v9h-15z",
    "open": "M2.5 5.5h5l1.5 1.5h8.5v9h-15z M10 9.5v5 M7.5 12l2.5-2.5 2.5 2.5",
    "rotate_left": "M4.5 10a5.5 5.5 0 1 0 1.6-3.9 M4 3.5v3h3",
    "rotate_right": "M15.5 10a5.5 5.5 0 1 1-1.6-3.9 M16 3.5v3h-3",
    "duplicate": "M7 7h10v10H7z M4 13V4h9",
    "reverse": "M6 16V4 M3 7l3-3 3 3 M14 4v12 M11 13l3 3 3-3",
    "delete": "M4 5.5h12 M8 5.5v-2h4v2 M5.5 5.5l1 11h7l1-11",
    "reset": "M4 4v4h4 M4.5 8a6 6 0 1 1-.5 3",
    "save": "M4 3h10l3 3v11H4z M7 3v4h6V3 M7 17v-5h7v5",
    "options": "M3 5.5h14 M3 10h14 M3 14.5h9",
}


def svg(name, color, filled=False, width=1.4):
    fill = color if filled else "none"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="{fill}" stroke="{color}" '
        f'stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"><path d="{PATHS[name]}"/></svg>'
    )


def pixmap(name, color, size=16, filled=False):
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    ratio = max(ratio, 1.0)
    px = max(1, round(size * ratio))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    renderer = QSvgRenderer(QByteArray(svg(name, color, filled).encode()))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name, color, size=16, filled=False):
    return QIcon(pixmap(name, color, size, filled))
