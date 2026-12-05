from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ..engines import color as C
from ..ui.widgets import ColorButton, ToolFrame, button, label, panel, repolish, section


class Swatch(QFrame):
    def __init__(self, h=110, on_click=None):
        super().__init__()
        self.setFixedHeight(h)
        self.on_click = on_click
        self.value = "#000000"
        if on_click:
            self.setCursor(Qt.PointingHandCursor)

    def set(self, hexv):
        self.value = hexv
        self.setStyleSheet(f"background: {hexv}; border-radius: 8px; border: 1px solid rgba(0,0,0,0.08);")
        self.setToolTip(hexv)

    def mousePressEvent(self, e):
        if self.on_click:
            self.on_click(self.value)


class ColorPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        row = QHBoxLayout()
        row.setSpacing(18)

        left = panel()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(18, 18, 18, 18)
        lv.setSpacing(10)
        lv.addWidget(section("Color"))
        self.swatch = Swatch(120)
        lv.addWidget(self.swatch)
        inp = QHBoxLayout()
        self.input = QLineEdit("#2f6fed")
        self.input.setProperty("mono", True)
        self.input.setPlaceholderText("#hex, rgb(), hsl() or oklch()")
        self.input.textChanged.connect(self._parse)
        self.picker = ColorButton("#2f6fed")
        self.picker.setText("Pick…")
        self.picker.changed.connect(lambda v: self.input.setText(v))
        inp.addWidget(self.input, 1)
        inp.addWidget(self.picker)
        lv.addLayout(inp)
        self.err = label("", "error")
        lv.addWidget(self.err)
        grid = QGridLayout()
        grid.setVerticalSpacing(6)
        self.rows = {}
        for i, name in enumerate(["HEX", "RGB", "HSL", "HSV", "OKLCH"]):
            e = QLineEdit()
            e.setReadOnly(True)
            e.setProperty("mono", True)
            b = button("Copy", flat=True)
            b.clicked.connect(lambda _=False, e=e: self._copy(e.text()))
            grid.addWidget(QLabel(name), i, 0)
            grid.addWidget(e, i, 1)
            grid.addWidget(b, i, 2)
            self.rows[name] = e
        lv.addLayout(grid)
        lv.addSpacing(6)
        lv.addWidget(section("Shades (OKLCH lightness)"))
        shades = QHBoxLayout()
        shades.setSpacing(4)
        self.shades = []
        for _ in range(9):
            s = Swatch(40, on_click=lambda v: self.input.setText(v))
            self.shades.append(s)
            shades.addWidget(s)
        lv.addLayout(shades)
        lv.addWidget(label("Click a shade to use it.", "help"))
        lv.addStretch(1)
        row.addWidget(left, 1)

        right = panel()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(18, 18, 18, 18)
        rv.setSpacing(10)
        rv.addWidget(section("Contrast checker (WCAG 2)"))
        pick = QHBoxLayout()
        self.fg = ColorButton("#1b1b1f")
        self.bg = ColorButton("#ffffff")
        swap = button("Swap", flat=True)
        swap.clicked.connect(self._swap)
        self.fg.changed.connect(self._contrast)
        self.bg.changed.connect(self._contrast)
        pick.addWidget(QLabel("Text"))
        pick.addWidget(self.fg, 1)
        pick.addWidget(QLabel("Background"))
        pick.addWidget(self.bg, 1)
        pick.addWidget(swap)
        rv.addLayout(pick)
        use = button("Use the color on the left as text", flat=True)
        use.clicked.connect(lambda: self.fg.set(self.rows["HEX"].text()))
        rv.addWidget(use, 0, Qt.AlignLeft)
        self.sample = QFrame()
        self.sample.setObjectName("Sample")
        sv = QVBoxLayout(self.sample)
        sv.setContentsMargins(20, 18, 20, 18)
        self.big = QLabel("Large text sample, 24 px")
        self.small = QLabel("Normal body text at 14 px. The quick brown fox jumps over the lazy dog.")
        self.small.setWordWrap(True)
        sv.addWidget(self.big)
        sv.addWidget(self.small)
        rv.addWidget(self.sample)
        self.ratio = QLabel()
        self.ratio.setStyleSheet("font-size: 30px; font-weight: 600;")
        rv.addWidget(self.ratio)
        badges = QGridLayout()
        self.badges = {}
        for i, key in enumerate(["AA normal", "AA large", "AAA normal", "AAA large"]):
            l = label("")
            badges.addWidget(QLabel(key), i // 2, (i % 2) * 2)
            badges.addWidget(l, i // 2, (i % 2) * 2 + 1)
            self.badges[key] = l
        rv.addLayout(badges)
        rv.addWidget(label("Normal text needs 4.5:1 for AA and 7:1 for AAA. Large text (24 px, or 18.7 px bold) needs 3:1 and 4.5:1.", "help", wrap=True))
        rv.addStretch(1)
        row.addWidget(right, 1)
        self.body.addLayout(row, 1)
        self._parse()
        self._contrast()

    def _copy(self, text):
        QGuiApplication.clipboard().setText(text)
        self.err.setProperty("role", "muted")
        repolish(self.err)
        self.err.setText(f"Copied {text}")

    def _parse(self, *_):
        try:
            rgb = C.parse(self.input.text())
        except ValueError as e:
            self.err.setProperty("role", "error")
            repolish(self.err)
            self.err.setText(str(e) if self.input.text().strip() else "")
            return
        self.err.setText("")
        hexv = C.to_hex(rgb)
        self.swatch.set(hexv)
        for k, v in C.formats(rgb).items():
            self.rows[k].setText(v)
        for s, h in zip(self.shades, C.shades(rgb)):
            s.set(h)

    def _swap(self):
        a, b = self.fg.value(), self.bg.value()
        self.fg.set(b)
        self.bg.set(a)

    def _contrast(self, *_):
        fg, bg = C.parse(self.fg.value()), C.parse(self.bg.value())
        r = C.contrast(fg, bg)
        self.sample.setStyleSheet(f"QFrame#Sample {{ background: {self.bg.value()}; border-radius: 8px; border: 1px solid rgba(0,0,0,0.08); }}")
        self.big.setStyleSheet(f"color: {self.fg.value()}; font-size: 24px; background: transparent;")
        self.small.setStyleSheet(f"color: {self.fg.value()}; font-size: 14px; background: transparent;")
        self.ratio.setText(f"{r:.2f} : 1")
        for k, ok in C.wcag(r).items():
            self.badges[k].setText("Pass" if ok else "Fail")
            self.badges[k].setProperty("role", "ok" if ok else "error")
            repolish(self.badges[k])
