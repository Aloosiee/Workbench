from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .. import jobs
from ..engines import preview as engine
from . import theme
from .widgets import FlowLayout, label

DEBOUNCE_MS = 250


def _tagged(gen, *args):
    try:
        return gen, engine.render(*args)
    except Exception as e:
        return gen, engine.result(note=f"Couldn't make a preview: {e}", role="error")


class Shot(QLabel):
    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumHeight(120)
        self._pm = None

    def set_png(self, data):
        pm = QPixmap()
        pm.loadFromData(data, "PNG")
        self._pm = pm
        self._fit()

    def clear_png(self):
        self._pm = None
        self.clear()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def paintEvent(self, e):
        super().paintEvent(e)
        pm = self.pixmap()
        if pm.isNull():
            return
        size = pm.deviceIndependentSize().toSize()
        r = QRect(0, 0, size.width(), size.height())
        r.moveCenter(self.rect().center())
        p = QPainter(self)
        p.setPen(QColor(theme.T["border"]))
        p.drawRect(r.adjusted(0, 0, -1, -1))

    def _fit(self):
        if not self._pm or self._pm.isNull():
            return
        ratio = self.devicePixelRatioF()
        size = self.size() * ratio
        scaled = self._pm.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if scaled.width() > self._pm.width():
            scaled = self._pm
        scaled.setDevicePixelRatio(ratio)
        self.setPixmap(scaled)


class Tile(QWidget):
    def __init__(self, data, text, width):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        img = QLabel()
        img.setObjectName("PreviewTile")
        pm = QPixmap()
        pm.loadFromData(data, "PNG")
        ratio = self.devicePixelRatioF()
        pm = pm.scaledToWidth(int(width * ratio), Qt.SmoothTransformation)
        pm.setDevicePixelRatio(ratio)
        img.setPixmap(pm)
        img.setFixedSize(int(width), int(pm.height() / ratio))
        v.addWidget(img, 0, Qt.AlignHCenter)
        cap = label(text, "caption")
        cap.setAlignment(Qt.AlignHCenter)
        cap.setFixedWidth(int(width))
        cap.setWordWrap(True)
        v.addWidget(cap, 0, Qt.AlignHCenter)


class PreviewPane(QFrame):
    rendered = Signal()
    TILE_W = 104

    def __init__(self, tool_id):
        super().__init__()
        self.setObjectName("Card")
        self.tool_id = tool_id
        self.files, self.options = [], {}
        self.page = 0
        self.gen = 0
        self.busy = False
        self.last = None
        self.timer = QTimer(self, singleShot=True, interval=DEBOUNCE_MS)
        self.timer.timeout.connect(self._render)

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 16)
        v.setSpacing(10)
        head_box = QWidget()
        head_box.setFixedHeight(28)
        head = QHBoxLayout(head_box)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        head.addWidget(label("Preview", "section"))
        self.status = label("", "caption")
        head.addWidget(self.status)
        head.addStretch(1)
        self.pick = QComboBox()
        self.pick.setMaximumWidth(220)
        self.pick.hide()
        self.pick.currentIndexChanged.connect(lambda *_: self._reset_page())
        head.addWidget(self.pick)
        self.prev = QToolButton(text="‹", toolTip="Previous page", autoRaise=True)
        self.next = QToolButton(text="›", toolTip="Next page", autoRaise=True)
        self.page_label = label("", "caption")
        self.prev.clicked.connect(lambda: self.go(self.page - 1))
        self.next.clicked.connect(lambda: self.go(self.page + 1))
        for w in (self.prev, self.page_label, self.next):
            head.addWidget(w)
        v.addWidget(head_box)

        self.shot = Shot()
        v.addWidget(self.shot, 1)

        self.grid_scroll = QScrollArea()
        self.grid_scroll.setObjectName("PageScroll")
        self.grid_scroll.setWidgetResizable(True)
        self.grid_scroll.setFrameShape(QFrame.NoFrame)
        self.grid_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.grid_holder = QWidget()
        self.grid_holder.setObjectName("PageBody")
        self.grid = FlowLayout(self.grid_holder, spacing=12)
        self.grid_scroll.setWidget(self.grid_holder)
        v.addWidget(self.grid_scroll, 1)

        self.text = QPlainTextEdit(readOnly=True)
        v.addWidget(self.text, 1)

        self.caption = label("", "caption", wrap=True)
        self.note = label("", "help", wrap=True)
        v.addWidget(self.caption)
        v.addWidget(self.note)
        self._show(engine.result(note="Add a file to see the result here."))

    def set_files(self, files):
        files = list(files)
        if files == self.files:
            return
        current = self.pick.currentData()
        self.files = files
        self.pick.blockSignals(True)
        self.pick.clear()
        for f in files:
            self.pick.addItem(Path(f).name, f)
        keep = files.index(current) if current in files else 0
        self.pick.setCurrentIndex(keep)
        self.pick.blockSignals(False)
        self.pick.setVisible(len(files) > 1 and self.tool_id not in ("pdf-merge",))
        if current not in files:
            self.page = 0
        self.schedule()

    def set_options(self, options):
        self.options = dict(options)
        self.schedule()

    def go(self, page):
        self.page = max(0, page)
        self.schedule(0)

    def _reset_page(self):
        self.page = 0
        self.schedule(0)

    def schedule(self, delay=DEBOUNCE_MS):
        self.timer.start(delay)

    def theme_changed(self):
        if self.tool_id in ("med-volume", "med-fade", "med-trim", "med-audio", "med-convert"):
            self.schedule(0)

    def _render(self):
        self.gen += 1
        gen = self.gen
        if not self.files:
            self._show(engine.result(note="Add a file to see the result here."))
            return
        self.busy = True
        self.status.setText("Updating…")
        width = max(320, int(self.width() * self.devicePixelRatioF()))
        jobs.call(_tagged, gen, self.tool_id, list(self.files), max(0, self.pick.currentIndex()), dict(self.options), self.page, width, theme.T["accent"],
                  on_done=self._done)

    def _done(self, tagged):
        gen, res = tagged
        if gen != self.gen:
            return
        self.busy = False
        self.status.setText("")
        self._show(res)
        self.rendered.emit()

    def _show(self, res):
        self.last = res
        items, text = res["items"], res["text"]
        single = len(items) == 1 and res["big"]
        self.shot.setVisible(single)
        self.grid_scroll.setVisible(len(items) > 0 and not single)
        self.text.setVisible(text is not None)
        if text is not None:
            self.text.setPlainText(text)
        if single:
            self.shot.set_png(items[0]["png"])
        else:
            self.shot.clear_png()
        self._fill_grid([] if single else items, wide=res["big"], cols=res.get("cols", 0))
        self.caption.setText(res["caption"])
        self.caption.setVisible(bool(res["caption"]))
        self.note.setText(res["note"])
        self.note.setProperty("role", "error" if res["role"] == "error" else "help")
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)
        self.note.setVisible(bool(res["note"]))
        pages = res["pages"]
        for w in (self.prev, self.page_label, self.next):
            w.setVisible(pages > 1)
        if pages:
            self.page = res["page"]
            self.page_label.setText(f"{self.page + 1} / {pages}")
            self.prev.setEnabled(self.page > 0)
            self.next.setEnabled(self.page < pages - 1)

    def _fill_grid(self, items, wide=False, cols=0):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        room = max(160, self.grid_scroll.viewport().width() - 16)
        if wide:
            width = room
        elif cols:
            width = max(self.TILE_W, (room - (cols - 1) * 12) // cols)
        else:
            width = self.TILE_W
        for it in items:
            self.grid.addWidget(Tile(it["png"], it["label"], width))
        self.grid_holder.updateGeometry()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        res = self.last
        if res and res["items"] and not (len(res["items"]) == 1 and res["big"]) and e.oldSize().width() != e.size().width():
            self._fill_grid(res["items"], wide=res["big"], cols=res.get("cols", 0))
