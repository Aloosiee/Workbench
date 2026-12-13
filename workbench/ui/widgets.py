from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider,
    QScrollArea, QSpinBox, QStackedLayout, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget, QToolButton,
)

from . import theme

SETTINGS = QSettings("Workbench", "Workbench")


def human_size(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def open_path(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def reveal(path):
    p = Path(path)
    if sys.platform == "win32" and p.is_file():
        subprocess.Popen(["explorer", "/select,", str(p)])
    else:
        open_path(p if p.is_dir() else p.parent)


def button(text, primary=False, flat=False, danger=False, tip=""):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    if primary:
        b.setProperty("primary", True)
    if flat:
        b.setProperty("flat", True)
    if danger:
        b.setProperty("danger", True)
    if tip:
        b.setToolTip(tip)
    return b


def label(text="", role=None, wrap=False):
    l = QLabel(text)
    if role:
        l.setProperty("role", role)
    l.setWordWrap(wrap)
    return l


def section(text):
    return label(text, "section")


def panel():
    f = QFrame()
    f.setObjectName("Panel")
    return f


def icon_label(name, size=20, role="text"):
    from .icons import pixmap

    l = QLabel()
    l.setFixedSize(size, size)
    l.setPixmap(pixmap(name, theme.T[role], size))
    l.setProperty("icon", name)
    l.setProperty("icon_role", role)
    return l


def command(text, icon_name, tip="", danger=False):
    from .icons import icon

    b = button(text, flat=True, tip=tip)
    b.setProperty("cmd_icon", icon_name)
    b.setProperty("cmd_role", "danger" if danger else "text")
    b.setIcon(icon(icon_name, theme.T["danger" if danger else "text"]))
    b.setIconSize(QSize(16, 16))
    if danger:
        b.setProperty("danger", True)
    return b


def refresh_icons(root):
    from .icons import icon, pixmap

    for b in root.findChildren(QPushButton):
        name = b.property("cmd_icon")
        if name:
            b.setIcon(icon(name, theme.T[b.property("cmd_role") or "text"]))
    for l in root.findChildren(QLabel):
        name = l.property("icon")
        if name:
            l.setPixmap(pixmap(name, theme.T[l.property("icon_role") or "text"], l.width()))
    for w in root.findChildren(QWidget):
        hook = getattr(w, "theme_changed", None)
        if callable(hook):
            hook()


def separator():
    f = QFrame()
    f.setObjectName("CardSep")
    return f


class Card(QFrame):
    def __init__(self, icon=None, title="", subtitle="", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(0)
        self.head = QWidget()
        self.head.setMinimumHeight(66)
        h = QHBoxLayout(self.head)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(16)
        if icon:
            h.addWidget(icon_label(icon), 0, Qt.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        self.title = label(title)
        self.subtitle = label(subtitle, "caption", wrap=True)
        self.subtitle.setVisible(bool(subtitle))
        texts.addWidget(self.title)
        texts.addWidget(self.subtitle)
        h.addLayout(texts, 1)
        self.right = QHBoxLayout()
        self.right.setSpacing(8)
        h.addLayout(self.right)
        self.outer.addWidget(self.head)

    def set_subtitle(self, text):
        self.subtitle.setText(text)
        self.subtitle.setVisible(bool(text))

    def add_right(self, w):
        self.right.addWidget(w, 0, Qt.AlignVCenter)
        return w

    def body(self, margins=(52, 0, 16, 16), spacing=10):
        v = QVBoxLayout()
        v.setContentsMargins(*margins)
        v.setSpacing(spacing)
        self.outer.addLayout(v)
        return v


def repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)


class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=12, min_item_width=0):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self._min_w = min_item_width
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._layout(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _layout(self, rect, test):
        if self._min_w and self._items:
            return self._grid(rect, test)
        x, y, line_h = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            nx = x + hint.width() + self._sp
            if nx - self._sp > rect.right() + 1 and line_h > 0:
                x, y = rect.x(), y + line_h + self._sp
                nx = x + hint.width() + self._sp
                line_h = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x = nx
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


    def _grid(self, rect, test):
        sp = self._sp
        cols = max(1, (rect.width() + sp) // (self._min_w + sp))
        w = (rect.width() - (cols - 1) * sp) // cols
        h = max(it.sizeHint().height() for it in self._items)
        for i, it in enumerate(self._items):
            r, c = divmod(i, cols)
            if not test:
                it.setGeometry(QRect(rect.x() + c * (w + sp), rect.y() + r * (h + sp), w, h))
        rows = (len(self._items) + cols - 1) // cols
        return rows * h + (rows - 1) * sp


class FileDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 44)

    def paint(self, p, option, index):
        p.save()
        if option.state & QStyle.State_Selected:
            p.fillRect(option.rect, QColor(theme.T["accent_soft"]))
        elif option.state & QStyle.State_MouseOver:
            p.fillRect(option.rect, QColor(theme.T["surface2"]))
        p.setPen(QColor(theme.T["border"]))
        p.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        path = index.data(Qt.UserRole)
        r = option.rect.adjusted(12, 5, -12, -5)
        num = f"{index.row() + 1}"
        f = QFont(option.font)
        p.setFont(f)
        p.setPen(QColor(theme.T["muted"]))
        p.drawText(QRect(r.left(), r.top(), 22, r.height()), Qt.AlignVCenter | Qt.AlignLeft, num)
        r.setLeft(r.left() + 26)
        bold = QFont(f)
        bold.setWeight(QFont.DemiBold)
        p.setFont(bold)
        p.setPen(QColor(theme.T["text"]))
        name = p.fontMetrics().elidedText(Path(path).name, Qt.ElideMiddle, r.width())
        p.drawText(QRect(r.left(), r.top(), r.width(), r.height() // 2 + 1), Qt.AlignLeft | Qt.AlignVCenter, name)
        small = QFont(f)
        if f.pixelSize() > 0:
            small.setPixelSize(max(9, round(f.pixelSize() * 0.88)))
        else:
            small.setPointSizeF(f.pointSizeF() * 0.88)
        p.setFont(small)
        p.setPen(QColor(theme.T["muted"]))
        meta = index.data(Qt.UserRole + 1) or ""
        sub = p.fontMetrics().elidedText(meta, Qt.ElideMiddle, r.width())
        p.drawText(QRect(r.left(), r.top() + r.height() // 2, r.width(), r.height() // 2), Qt.AlignLeft | Qt.AlignVCenter, sub)
        p.restore()


def collect(paths, accepts):
    acc = {a.lower() for a in accepts}
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for root, _, names in os.walk(p):
                for n in sorted(names):
                    if Path(n).suffix.lower() in acc:
                        out.append(str(Path(root) / n))
        elif p.is_file() and (not acc or p.suffix.lower() in acc):
            out.append(str(p))
    return out


class _List(QListWidget):
    dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("Files")
        self.setItemDelegate(FileDelegate(self))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls() and e.source() is not self:
            self.dropped.emit([u.toLocalFile() for u in e.mimeData().urls()])
            e.acceptProposedAction()
        else:
            super().dropEvent(e)
            self.viewport().update()


class DropZone(QFrame):
    clicked = Signal()

    def __init__(self, title, hint, compact=False, icon="PDF"):
        super().__init__()
        self.setObjectName("DropZone")
        self.setCursor(Qt.PointingHandCursor)
        self.btn = button("Choose files", primary=True)
        self.btn.clicked.connect(self.clicked)
        t = label(title)
        if compact:
            self.setMinimumHeight(66)
            lay = QHBoxLayout(self)
            lay.setContentsMargins(16, 10, 16, 10)
            lay.setSpacing(16)
            lay.addWidget(icon_label(icon), 0, Qt.AlignVCenter)
            texts = QVBoxLayout()
            texts.setSpacing(0)
            texts.addWidget(t)
            texts.addWidget(label(hint, "caption", wrap=True))
            lay.addLayout(texts, 1)
            lay.addWidget(self.btn, 0, Qt.AlignVCenter)
            return
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(6)
        t.setProperty("role", "subtitle")
        t.setAlignment(Qt.AlignCenter)
        h = label(hint, "muted", wrap=True)
        h.setAlignment(Qt.AlignCenter)
        h.setMaximumWidth(460)
        lay.addWidget(t, 0, Qt.AlignHCenter)
        lay.addWidget(h, 0, Qt.AlignHCenter)
        lay.addSpacing(10)
        lay.addWidget(self.btn, 0, Qt.AlignCenter)

    def mousePressEvent(self, e):
        self.clicked.emit()

    def set_hot(self, hot):
        self.setProperty("hot", hot)
        repolish(self)


class FileList(QWidget):
    changed = Signal(list)

    ROW_H = 44
    MAX_ROWS = 7

    def __init__(self, accepts, multiple=True, reorderable=False, noun="files", icon="PDF"):
        super().__init__()
        self.accepts = accepts
        self.multiple = multiple
        exts = ", ".join(sorted({a.lstrip(".").upper() for a in accepts if a not in (".jpeg", ".jfif", ".tif")}))
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        kinds = "Any file type" if not accepts else exts if len(exts) < 70 else exts[:70] + "…"
        where = "Drop files or a folder here, or anywhere on this page" if multiple else "Drop a file here, or anywhere on this page"
        self.zone = DropZone(f"Add {noun}", f"{where}. {kinds}", compact=True, icon=icon)
        self.zone.clicked.connect(self.browse)
        lay.addWidget(self.zone)

        holder = QFrame()
        holder.setObjectName("Card")
        self.holder = holder
        v = QVBoxLayout(holder)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(16, 8, 8, 8)
        top.setSpacing(4)
        self.count = label("", "muted")
        top.addWidget(self.count)
        top.addStretch()
        if reorderable:
            top.addWidget(label("Drag to reorder", "help"))
            top.addSpacing(8)
            self.sort_btn = button("Sort A–Z", flat=True)
            self.sort_btn.clicked.connect(self.sort_by_name)
            top.addWidget(self.sort_btn)
        self.add_btn = button("Add files", flat=True)
        self.add_btn.clicked.connect(self.browse)
        self.rm_btn = button("Remove", flat=True)
        self.rm_btn.clicked.connect(self.remove_selected)
        self.clear_btn = button("Clear", flat=True)
        self.clear_btn.clicked.connect(self.clear)
        for b in (self.add_btn, self.rm_btn, self.clear_btn):
            top.addWidget(b)
        if not multiple:
            self.add_btn.setText("Choose another")
            self.clear_btn.hide()
        v.addLayout(top)
        self.list = _List()
        self.list.setFixedHeight(self.ROW_H + 2)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        if reorderable:
            self.list.setDragDropMode(QAbstractItemView.DragDrop)
            self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.dropped.connect(self.add)
        self.list.model().rowsMoved.connect(lambda *a: self._emit())
        v.addWidget(self.list)
        lay.addWidget(holder)
        holder.hide()
        QShortcut(QKeySequence.Delete, self.list, activated=self.remove_selected)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.zone.set_hot(True)

    def dragLeaveEvent(self, e):
        self.zone.set_hot(False)

    def dropEvent(self, e):
        self.zone.set_hot(False)
        self.add([u.toLocalFile() for u in e.mimeData().urls()])

    def browse(self):
        start = SETTINGS.value("last_open_dir", str(Path.home()))
        pattern = " ".join(f"*{a}" for a in self.accepts) or "*"
        if self.multiple:
            files, _ = QFileDialog.getOpenFileNames(self, "Choose files", start, f"Supported ({pattern});;All files (*)")
        else:
            f, _ = QFileDialog.getOpenFileName(self, "Choose a file", start, f"Supported ({pattern});;All files (*)")
            files = [f] if f else []
        if files:
            SETTINGS.setValue("last_open_dir", str(Path(files[0]).parent))
            self.add(files)

    def add(self, paths):
        found = collect(paths, self.accepts)
        if not found:
            return
        if not self.multiple:
            self.list.clear()
            found = found[:1]
        existing = set(self.files())
        for f in found:
            if f in existing:
                continue
            it = QListWidgetItem(Path(f).name)
            it.setData(Qt.UserRole, f)
            try:
                size = human_size(os.path.getsize(f))
            except OSError:
                size = "?"
            it.setData(Qt.UserRole + 1, f"{size}  ·  {Path(f).parent}")
            it.setToolTip(f)
            self.list.addItem(it)
        self._emit()

    def files(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def remove_selected(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))
        self._emit()

    def sort_by_name(self):
        items = sorted(self.files(), key=lambda p: Path(p).name.lower())
        self.list.clear()
        self.add(items)

    def clear(self):
        self.list.clear()
        self._emit()

    def _emit(self):
        n = self.list.count()
        self.zone.setVisible(not n)
        self.holder.setVisible(bool(n))
        self.list.setFixedHeight(self.ROW_H * min(max(n, 1), self.MAX_ROWS) + 2)
        self.count.setText(f"{n} file{'s' if n != 1 else ''}")
        self.list.viewport().update()
        self.changed.emit(self.files())


class ColorButton(QPushButton):
    changed = Signal(str)

    def __init__(self, value="#000000", caption=None):
        super().__init__()
        self.caption = caption
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self.pick)
        self.set(value)

    def set(self, value):
        self._v = value
        self.setText(self.caption or value)
        fg = "#000" if QColor(value).lightness() > 140 else "#fff"
        font = "" if self.caption else "font-family: Consolas, monospace;"
        self.setStyleSheet(f"QPushButton {{ background: {value}; color: {fg}; border: 1px solid {theme.T['border_strong']}; {font} }}")
        self.changed.emit(value)

    def value(self):
        return self._v

    def pick(self):
        c = QColorDialog.getColor(QColor(self._v), self, "Pick a color")
        if c.isValid():
            self.set(c.name())


class Slider(QWidget):
    def __init__(self, value, lo, hi):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.s = QSlider(Qt.Horizontal)
        self.s.setRange(int(lo), int(hi))
        self.s.setValue(int(value))
        self.v = QLabel(str(int(value)))
        self.v.setMinimumWidth(28)
        self.v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.s.valueChanged.connect(lambda x: self.v.setText(str(x)))
        h.addWidget(self.s, 1)
        h.addWidget(self.v)

    def value(self):
        return self.s.value()


class PasswordField(QWidget):
    def __init__(self, placeholder=""):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.e = QLineEdit()
        self.e.setEchoMode(QLineEdit.Password)
        self.e.setPlaceholderText(placeholder)
        self.t = button("Show", flat=True)
        self.t.setCheckable(True)
        self.t.toggled.connect(lambda on: (self.e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password), self.t.setText("Hide" if on else "Show")))
        h.addWidget(self.e, 1)
        h.addWidget(self.t)

    def value(self):
        return self.e.text()


class OptionsForm(QWidget):
    changed = Signal()

    def __init__(self, options):
        super().__init__()
        self.opts = options
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(10)
        self.form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.getters, self.rows, self.hidden = {}, {}, {}
        for o in options:
            if o.kind == "hidden":
                self.hidden[o.key] = o.default
                continue
            w, get, signal = self._make(o)
            self.getters[o.key] = get
            if signal is not None:
                signal.connect(self._refresh)
            for s in self._edits(w, signal):
                s.connect(lambda *_: self.changed.emit())
            if o.help:
                box = QWidget()
                v = QVBoxLayout(box)
                v.setContentsMargins(0, 0, 0, 0)
                v.setSpacing(3)
                v.addWidget(w)
                v.addWidget(label(o.help, "help", wrap=True))
                w = box
            lab = QLabel(o.label if o.kind != "bool" else "")
            self.form.addRow(lab, w)
            self.rows[o.key] = (lab, w)
        self._refresh()

    def _make(self, o):
        k = o.kind
        if k == "int":
            w = QSpinBox()
            w.setRange(int(o.min), int(o.max))
            w.setValue(int(o.default))
            w.setSuffix(o.suffix)
            w.setSingleStep(int(o.step) or 1)
            return w, w.value, w.valueChanged
        if k == "float":
            w = QDoubleSpinBox()
            w.setRange(o.min, o.max)
            w.setDecimals(2)
            w.setSingleStep(o.step)
            w.setValue(float(o.default))
            w.setSuffix(o.suffix)
            return w, w.value, w.valueChanged
        if k == "slider":
            w = Slider(o.default, o.min, o.max)
            return w, w.value, None
        if k == "choice":
            w = QComboBox()
            for c in o.choices:
                text, val = (c if isinstance(c, tuple) else (c, c))
                w.addItem(text, val)
            idx = max(0, w.findData(o.default))
            w.setCurrentIndex(idx)
            return w, w.currentData, w.currentIndexChanged
        if k == "bool":
            w = QCheckBox(o.label)
            w.setChecked(bool(o.default))
            return w, w.isChecked, w.toggled
        if k == "color":
            w = ColorButton(o.default)
            return w, w.value, None
        if k == "password":
            w = PasswordField(o.placeholder)
            return w, w.value, None
        w = QLineEdit(str(o.default or ""))
        w.setPlaceholderText(o.placeholder)
        return w, w.text, None

    @staticmethod
    def _edits(w, signal):
        if isinstance(w, Slider):
            return [w.s.valueChanged]
        if isinstance(w, ColorButton):
            return [w.changed]
        if isinstance(w, PasswordField):
            return [w.e.textChanged]
        if isinstance(w, QLineEdit):
            return [w.textChanged]
        return [signal] if signal is not None else []

    def _refresh(self, *_):
        for o in self.opts:
            if o.show_if and o.key in self.rows:
                key, vals = o.show_if
                cur = self.getters[key]() if key in self.getters else self.hidden.get(key)
                visible = cur in vals
                self.form.setRowVisible(self.rows[o.key][1], visible)

    def values(self):
        out = dict(self.hidden)
        for k, g in self.getters.items():
            out[k] = g()
        return out


class OutputChooser(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.combo = QComboBox()
        self.combo.addItem("Same folder as the input", "same")
        self.combo.addItem("Choose a folder…", "custom")
        self.path = label("", "help", wrap=True)
        v.addWidget(self.combo)
        v.addWidget(self.path)
        self._custom = SETTINGS.value("output_dir", "")
        mode = SETTINGS.value("output_mode", "same")
        self.combo.setCurrentIndex(1 if mode == "custom" and self._custom else 0)
        self.combo.activated.connect(self._changed)
        self._show()

    def _changed(self, i):
        if self.combo.itemData(i) == "custom":
            d = QFileDialog.getExistingDirectory(self, "Save results to", self._custom or str(Path.home()))
            if d:
                self._custom = d
                SETTINGS.setValue("output_dir", d)
            elif not self._custom:
                self.combo.setCurrentIndex(0)
        SETTINGS.setValue("output_mode", self.combo.currentData())
        self._show()

    def _show(self):
        self.path.setVisible(self.combo.currentData() == "custom")
        self.path.setText(self._custom)

    def resolve(self, files):
        if self.combo.currentData() == "custom" and self._custom:
            return self._custom
        return str(Path(files[0]).parent) if files else str(Path.home())


class RunBox(QWidget):
    run = Signal()
    cancel = Signal()

    def __init__(self, action):
        super().__init__()
        self.action = action
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(10)
        self.btn = button(action, primary=True)
        self.btn.setMinimumWidth(120)
        self.btn.clicked.connect(self._click)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.status = label("", "muted", wrap=True)
        self.status.hide()
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(self.status, 1)
        row.addStretch()
        row.addWidget(self.btn, 0, Qt.AlignRight | Qt.AlignVCenter)
        v.addLayout(row)
        v.addWidget(self.bar)
        self.running = False
        self.started = 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self._tick)

    def _click(self):
        (self.cancel if self.running else self.run).emit()

    def set_enabled(self, on, why=""):
        if not self.running:
            self.btn.setEnabled(on)
            self.btn.setToolTip(why)

    def start(self):
        self.running = True
        self.btn.setEnabled(True)
        self.btn.setText("Cancel")
        self.btn.setProperty("primary", False)
        repolish(self.btn)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.say("Working…", "muted")
        self.started = time.monotonic()
        self.clock.start()

    def _tick(self):
        if self.running and not self.status.text().startswith("Cancelling"):
            m, s = divmod(int(time.monotonic() - self.started), 60)
            self.say(f"Working…  {m}:{s:02d}", "muted")

    def progress(self, done, total):
        if total > 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))

    def stop(self):
        self.clock.stop()
        self.running = False
        self.btn.setText(self.action)
        self.btn.setProperty("primary", True)
        repolish(self.btn)
        self.bar.hide()

    def say(self, text, role="muted"):
        self.status.setText(text)
        self.status.setProperty("role", role)
        repolish(self.status)
        self.status.setVisible(bool(text))


class Results(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.list = QListWidget()
        self.list.setObjectName("Results")
        self.list.setMaximumHeight(170)
        self.list.itemDoubleClicked.connect(lambda it: open_path(it.data(Qt.UserRole)))
        self.list.setToolTip("Double-click to open")
        row = QHBoxLayout()
        self.open_btn = button("Open file")
        self.folder_btn = button("Show in folder")
        self.open_btn.clicked.connect(self._open)
        self.folder_btn.clicked.connect(self._folder)
        row.addWidget(self.open_btn)
        row.addWidget(self.folder_btn)
        v.addWidget(self.list)
        v.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setProperty("mono", True)
        self.log.setMaximumHeight(110)
        self.log.hide()
        v.addWidget(self.log)
        self.outputs = []
        self.hide()

    def clear(self):
        self.outputs = []
        self.list.clear()
        self.log.clear()
        self.log.hide()
        self.hide()

    def add_log(self, msg):
        self.log.appendPlainText(msg)
        self.log.show()
        self.show()

    def set_outputs(self, outs):
        self.outputs = outs
        self.list.clear()
        for o in outs[:500]:
            try:
                size = human_size(os.path.getsize(o))
            except OSError:
                size = ""
            it = QListWidgetItem(f"{Path(o).name}    {size}")
            it.setData(Qt.UserRole, o)
            it.setToolTip(o)
            self.list.addItem(it)
        if len(outs) > 500:
            self.list.addItem(f"… and {len(outs) - 500} more")
        self.list.setVisible(bool(outs))
        self.open_btn.setVisible(len(outs) == 1)
        self.folder_btn.setVisible(bool(outs))
        self.show()

    def _open(self):
        if self.outputs:
            open_path(self.outputs[0])

    def _folder(self):
        if self.outputs:
            reveal(self.outputs[0])


CATEGORY_LABELS = {"QR": "QR codes"}


def category_label(cat):
    return CATEGORY_LABELS.get(cat, cat)


class ColumnScroll(QScrollArea):
    def setWidget(self, w):
        super().setWidget(w)
        w.installEventFilter(self)

    def eventFilter(self, obj, e):
        if obj is self.widget() and e.type() == QEvent.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(obj, e)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        w = self.widget()
        if w is None:
            return hint
        return QSize(w.minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width(), hint.height())


class ToolFrame(QWidget):
    back = Signal()
    category = Signal(str)
    MAX_WIDTH = 1000
    SIDE_COLUMN = 520
    SPLIT_MIN = 860
    NARROW_SIDE_H = 440
    SIDE_STRETCH = (5, 6)

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.drop_target = None
        self.side = None
        self.side_wide = None
        self.setObjectName("Page")
        self.setAcceptDrops(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 28, 36, 20)
        outer.setSpacing(20)
        head = QHBoxLayout()
        head.setSpacing(12)
        from ..registry import CATEGORIES

        if tool.category in CATEGORIES:
            crumb = QPushButton(category_label(tool.category))
            crumb.setObjectName("Crumb")
            crumb.setCursor(Qt.PointingHandCursor)
            crumb.setToolTip(f"All {category_label(tool.category)} tools")
            crumb.clicked.connect(lambda: self.category.emit(tool.category))
            self.crumb = crumb
            head.addWidget(crumb, 0, Qt.AlignVCenter)
            head.addWidget(icon_label("chevron_right", 16, "muted"), 0, Qt.AlignVCenter)
        head.addWidget(label(tool.name, "title"), 0, Qt.AlignVCenter)
        head.addStretch()
        outer.addLayout(head)
        self.body = QVBoxLayout()
        self.body.setSpacing(14)
        outer.addLayout(self.body, 1)

    def cards(self, spacing=4, side=None):
        scroll = ColumnScroll()
        scroll.setObjectName("PageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName("PageBody")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 12, 0)
        column = QWidget()
        column.setMaximumWidth(self.MAX_WIDTH)
        v = QVBoxLayout(column)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(spacing)
        row.addWidget(column, 1)
        row.addStretch(0)
        scroll.setWidget(holder)
        self.scroll = scroll
        self.column = column
        self.column_layout = v
        if side is None:
            self.body.addWidget(scroll, 1)
            return v
        column.setMaximumWidth(self.SIDE_COLUMN)
        split = QHBoxLayout()
        split.setSpacing(16)
        split.addWidget(scroll, self.SIDE_STRETCH[0])
        self.split = split
        self.side = side
        self.body.addLayout(split, 1)
        self._place_side(True)
        return v

    def side_slot(self):
        return 1

    def _place_side(self, wide):
        if self.side is None or wide == self.side_wide:
            return
        self.side_wide = wide
        if wide:
            self.column_layout.removeWidget(self.side)
            self.side.setMinimumHeight(0)
            self.side.setMaximumHeight(16777215)
            self.split.addWidget(self.side, self.SIDE_STRETCH[1])
            self.column.setMaximumWidth(self.SIDE_COLUMN)
            self.scroll.setMaximumWidth(self.SIDE_COLUMN + 12 + self.scroll.verticalScrollBar().sizeHint().width())
        else:
            self.split.removeWidget(self.side)
            self.side.setFixedHeight(self.NARROW_SIDE_H)
            self.column_layout.insertWidget(self.side_slot(), self.side)
            self.column.setMaximumWidth(self.MAX_WIDTH)
            self.scroll.setMaximumWidth(16777215)
        self.side.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_side(self.width() >= self.SPLIT_MIN)

    def dragEnterEvent(self, e):
        if self.drop_target is not None and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if self.drop_target is not None and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        if self.drop_target is not None and e.mimeData().hasUrls():
            self.drop_target.add([u.toLocalFile() for u in e.mimeData().urls()])
            e.acceptProposedAction()

    def activated(self):
        pass
