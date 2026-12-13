from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPixmap, QShortcut, QTransform
from PySide6.QtWidgets import QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QListView, QListWidget, QListWidgetItem, QStackedLayout, QWidget

from ..jobs import submit
from ..ui import theme
from ..ui.widgets import SETTINGS, DropZone, ToolFrame, button, command, label, open_path, repolish

THUMB_W = 132


class _ThumbSignals(QObject):
    thumb = Signal(int, int, bytes)
    count = Signal(int, int)
    error = Signal(str)
    done = Signal()


class ThumbLoader(QRunnable):
    def __init__(self, path, gen, width):
        super().__init__()
        self.path, self.gen, self.width = path, gen, width
        self.signals = _ThumbSignals()
        self.stop = False

    def run(self):
        try:
            import pymupdf

            doc = pymupdf.open(self.path)
            if doc.needs_pass:
                raise ValueError("This PDF is password protected. Unlock it first.")
            self.signals.count.emit(self.gen, doc.page_count)
            for i, page in enumerate(doc):
                if self.stop:
                    break
                z = self.width / max(page.rect.width, 1)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
                self.signals.thumb.emit(self.gen, i, pix.tobytes("png"))
            doc.close()
            self.signals.done.emit()
        except Exception as e:
            self.signals.error.emit(str(e))


class Thumbs(QListWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("Thumbs")
        self.setViewMode(QListView.IconMode)
        self.setMovement(QListView.Snap)
        self.setResizeMode(QListView.Adjust)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setIconSize(QSize(THUMB_W, int(THUMB_W * 1.42)))
        self.setGridSize(QSize(THUMB_W + 34, int(THUMB_W * 1.42) + 46))
        self.setSpacing(6)
        self.setWordWrap(True)
        self.setUniformItemSizes(True)
        self.setWrapping(True)


class OrganizePage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        self.path = None
        self.gen = 0
        self.base = {}
        self.total = 0
        self.loader = None

        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.open_btn = command("Open", "open", "Ctrl+O")
        self.open_btn.clicked.connect(self.browse)
        self.name = label("", "muted")
        self.rl = command("Rotate left", "rotate_left", "Ctrl+L")
        self.rr = command("Rotate right", "rotate_right", "Ctrl+R")
        self.dup = command("Duplicate", "duplicate")
        self.rev = command("Reverse", "reverse")
        self.dl = command("Delete", "delete", "Delete key", danger=True)
        self.reset = command("Reset", "reset", "Undo all changes")
        self.rl.clicked.connect(lambda: self.rotate(-90))
        self.rr.clicked.connect(lambda: self.rotate(90))
        self.dup.clicked.connect(self.duplicate)
        self.rev.clicked.connect(self.reverse)
        self.dl.clicked.connect(self.delete)
        self.reset.clicked.connect(lambda: self.load(self.path))
        bar.addWidget(self.open_btn)
        bar.addSpacing(6)
        for b in (self.rl, self.rr, self.dup, self.rev, self.dl, self.reset):
            bar.addWidget(b)
        bar.addSpacing(12)
        bar.addWidget(self.name, 1)
        bar.addSpacing(12)
        self.save_btn = button("Save PDF", primary=True, tip="Ctrl+S")
        self.save_btn.clicked.connect(self.save)
        bar.addWidget(self.save_btn)
        self.body.addLayout(bar)
        self.commands = [(b, b.text(), b.toolTip()) for b in (self.open_btn, self.rl, self.rr, self.dup, self.rev, self.dl, self.reset)]
        self.compact = False

        holder = QFrame()
        holder.setObjectName("Card")
        self.stack = QStackedLayout(holder)
        self.zone = DropZone("Open a PDF", "Pages show up as thumbnails. Drag them into a new order, select several with Ctrl or Shift, then rotate or delete.")
        self.zone.clicked.connect(self.browse)
        self.thumbs = Thumbs()
        self.stack.addWidget(self.zone)
        self.stack.addWidget(self.thumbs)
        self.body.addWidget(holder, 1)
        self.status = label("", "muted")
        self.body.addWidget(self.status)
        self.setAcceptDrops(True)
        self.thumbs.setAcceptDrops(True)
        QShortcut(QKeySequence.Delete, self.thumbs, activated=self.delete)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_commands()

    def _fit_commands(self):
        if not hasattr(self, "full_width"):
            self.full_width = sum(b.sizeHint().width() + 2 for b, _, _ in self.commands) + 6
        m = self.layout().contentsMargins()
        room = self.width() - m.left() - m.right() - self.save_btn.sizeHint().width() - 24
        compact = self.full_width > room
        if compact == self.compact:
            return
        self.compact = compact
        for b, text, tip in self.commands:
            b.setText("" if compact else text)
            b.setToolTip(f"{text} ({tip})" if compact and tip else text if compact else tip)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: self.rotate(-90))
        QShortcut(QKeySequence("Ctrl+R"), self, activated=lambda: self.rotate(90))
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.browse)
        QShortcut(QKeySequence("Ctrl+A"), self.thumbs, activated=self.thumbs.selectAll)
        self.thumbs.model().rowsMoved.connect(lambda *a: self._relabel())
        self._sync()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p.lower().endswith(".pdf"):
                self.load(p)
                return

    def browse(self):
        start = SETTINGS.value("last_open_dir", str(Path.home()))
        f, _ = QFileDialog.getOpenFileName(self, "Open PDF", start, "PDF (*.pdf)")
        if f:
            SETTINGS.setValue("last_open_dir", str(Path(f).parent))
            self.load(f)

    def _placeholder(self):
        pm = QPixmap(THUMB_W, int(THUMB_W * 1.41))
        pm.fill(QColor(theme.T["surface2"]))
        return pm

    def load(self, path):
        if not path:
            return
        if self.loader:
            self.loader.stop = True
        self.gen += 1
        self.path = path
        self.base = {}
        self.thumbs.clear()
        self.name.setText(Path(path).name)
        self.status.setText("Loading pages…")
        self.loader = ThumbLoader(path, self.gen, THUMB_W * max(1, int(self.devicePixelRatioF() + 0.5)))
        self.loader.signals.count.connect(self._on_count)
        self.loader.signals.thumb.connect(self._on_thumb)
        self.loader.signals.error.connect(self._on_error)
        submit(self.loader)
        self.stack.setCurrentIndex(1)
        self._sync()

    def _on_count(self, gen, n):
        if gen != self.gen:
            return
        self.total = n
        ph = QIcon(self._placeholder())
        for i in range(n):
            it = QListWidgetItem(ph, f"{i + 1}")
            it.setData(Qt.UserRole, i)
            it.setData(Qt.UserRole + 1, 0)
            it.setTextAlignment(Qt.AlignHCenter)
            self.thumbs.addItem(it)
        self._relabel()
        self._sync()

    def _on_thumb(self, gen, idx, data):
        if gen != self.gen:
            return
        pm = QPixmap()
        pm.loadFromData(data, "PNG")
        pm.setDevicePixelRatio(max(1.0, pm.width() / THUMB_W))
        self.base[idx] = pm
        for r in range(self.thumbs.count()):
            it = self.thumbs.item(r)
            if it.data(Qt.UserRole) == idx:
                self._paint(it)

    def _on_error(self, msg):
        self.status.setText(msg)
        self.status.setProperty("role", "error")
        repolish(self.status)
        self.thumbs.clear()
        self.stack.setCurrentIndex(0)
        self.path = None
        self._sync()

    def _paint(self, it):
        pm = self.base.get(it.data(Qt.UserRole))
        if pm is None:
            return
        rot = it.data(Qt.UserRole + 1) % 360
        if rot:
            dpr = pm.devicePixelRatio()
            pm = pm.transformed(QTransform().rotate(rot), Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
        it.setIcon(QIcon(pm))

    def _selected(self):
        return self.thumbs.selectedItems()

    def rotate(self, deg):
        for it in self._selected():
            it.setData(Qt.UserRole + 1, (it.data(Qt.UserRole + 1) + deg) % 360)
            self._paint(it)
        self._relabel()

    def delete(self):
        sel = self._selected()
        if not sel:
            return
        if len(sel) >= self.thumbs.count():
            self.status.setText("A PDF needs at least one page.")
            return
        for it in sel:
            self.thumbs.takeItem(self.thumbs.row(it))
        self._relabel()

    def duplicate(self):
        for it in self._selected():
            row = self.thumbs.row(it)
            c = it.clone()
            self.thumbs.insertItem(row + 1, c)
            self._paint(c)
        self._relabel()

    def reverse(self):
        items = [self.thumbs.takeItem(0) for _ in range(self.thumbs.count())]
        for it in reversed(items):
            self.thumbs.addItem(it)
        self._relabel()

    def plan(self):
        return [(self.thumbs.item(r).data(Qt.UserRole), self.thumbs.item(r).data(Qt.UserRole + 1)) for r in range(self.thumbs.count())]

    def _relabel(self):
        changed = False
        for r in range(self.thumbs.count()):
            it = self.thumbs.item(r)
            src, rot = it.data(Qt.UserRole), it.data(Qt.UserRole + 1)
            changed |= src != r or rot != 0
            note = f"  ·  {rot}°" if rot else ""
            moved = "" if src == r else f"  (was {src + 1})"
            it.setText(f"{r + 1}{moved}{note}")
        n = self.thumbs.count()
        if self.path:
            self.status.setProperty("role", "muted")
            repolish(self.status)
            self.status.setText(f"{n} pages" + ("  ·  unsaved changes" if changed or n != self.total else ""))

    def _sync(self):
        on = self.path is not None
        for b in (self.rl, self.rr, self.dup, self.rev, self.dl, self.reset, self.save_btn):
            b.setEnabled(on)

    def save(self):
        if not self.path:
            return
        p = Path(self.path)
        dest, _ = QFileDialog.getSaveFileName(self, "Save PDF", str(p.with_name(p.stem + "_organized.pdf")), "PDF (*.pdf)")
        if not dest:
            return
        if Path(dest).resolve() == p.resolve():
            self.status.setText("Choose a different file name than the original.")
            return
        self.save_btn.setEnabled(False)
        self.status.setText("Saving…")

        from ..jobs import Job

        job = Job("workbench.engines.pdf:organize_task", self.path, dest, self.plan())
        job.signals.finished.connect(lambda outs, secs: self._saved(outs[0]))
        job.signals.failed.connect(self._on_save_error)
        self._save_job = job
        submit(job)

    def _saved(self, out):
        self.save_btn.setEnabled(True)
        self.status.setProperty("role", "ok")
        repolish(self.status)
        self.status.setText(f"Saved {Path(out).name}")
        open_path(out)

    def _on_save_error(self, msg):
        self.save_btn.setEnabled(True)
        self.status.setProperty("role", "error")
        repolish(self.status)
        self.status.setText(msg)

