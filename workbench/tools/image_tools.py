from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..jobs import call
from ..registry import IMG
from ..ui.widgets import FileList, ToolFrame, button, human_size, label, panel, repolish, reveal, section


class ExifPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        row = QHBoxLayout()
        row.setSpacing(18)
        left = QVBoxLayout()
        left.setSpacing(10)
        self.files = FileList(IMG, multiple=False, noun="an image")
        self.files.setFixedHeight(120)
        self.files.changed.connect(self._changed)
        left.addWidget(self.files)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(220)
        self.summary = label("", "muted", wrap=True)
        self.gps = label("", wrap=True)
        self.map_btn = button("Open location in browser")
        self.map_btn.clicked.connect(self._map)
        self.strip_btn = button("Remove metadata", primary=True)
        self.strip_btn.clicked.connect(self._strip)
        self.result = label("", "muted", wrap=True)
        left.addWidget(self.preview)
        left.addWidget(self.summary)
        left.addWidget(self.gps)
        left.addWidget(self.map_btn)
        left.addStretch(1)
        left.addWidget(self.strip_btn)
        left.addWidget(self.result)
        lw = panel()
        lw.setFixedWidth(330)
        lv = QVBoxLayout(lw)
        lv.setContentsMargins(16, 16, 16, 16)
        lv.addLayout(left)
        row.addWidget(lw)

        right = QVBoxLayout()
        right.addWidget(section("Metadata"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Group", "Tag", "Value"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        right.addWidget(self.table, 1)
        row.addLayout(right, 1)
        self.body.addLayout(row, 1)
        self.coords = None
        self._changed([])

    def load(self, path):
        self.files.add([path])

    def _changed(self, files):
        self.path = files[0] if files else None
        on = self.path is not None
        self.strip_btn.setEnabled(on)
        self.map_btn.hide()
        self.gps.hide()
        self.result.setText("")
        self.table.setRowCount(0)
        self.preview.clear()
        self.summary.setText("" if on else "Drop a photo to see what it reveals about you.")
        if not on:
            return
        from PySide6.QtGui import QImageReader

        reader = QImageReader(self.path)
        reader.setAutoTransform(True)
        reader.setScaledSize(reader.size().scaled(1200, 1200, Qt.KeepAspectRatio) if reader.size().width() > 1200 else reader.size())
        pm = QPixmap.fromImage(reader.read())
        if not pm.isNull():
            self.preview.setPixmap(pm.scaled(296, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        call(self._read, self.path, on_done=self._show, on_error=lambda e: self.summary.setText(e))

    @staticmethod
    def _read(path):
        import wb_core

        rows = wb_core.read_exif(path)
        try:
            w, h = wb_core.image_info(path)
        except ValueError:
            w = h = 0
        return path, rows, (w, h), wb_core.read_gps(path), os.path.getsize(path)

    def _show(self, data):
        path, rows, (w, h), gps, size = data
        if path != self.path:
            return
        self.summary.setText(f"{w} × {h} px  ·  {human_size(size)}  ·  {len(rows)} metadata fields")
        self.table.setRowCount(len(rows))
        for r, (g, t, v) in enumerate(rows):
            for c, text in enumerate((g, t, v)):
                it = QTableWidgetItem(text)
                it.setToolTip(text)
                self.table.setItem(r, c, it)
        if not rows:
            self.table.setRowCount(1)
            self.table.setItem(0, 2, QTableWidgetItem("No EXIF metadata in this file."))
        self.coords = gps
        if gps:
            self.gps.setText(f"GPS location: {gps[0]:.6f}, {gps[1]:.6f}")
            self.gps.setProperty("role", "error")
            repolish(self.gps)
            self.gps.show()
            self.map_btn.show()

    def _map(self):
        if self.coords:
            lat, lon = self.coords
            QDesktopServices.openUrl(QUrl(f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}"))

    def _strip(self):
        if not self.path:
            return

        def work(p):
            import wb_core

            [(src, out, err, a, b, _, _)] = wb_core.strip_metadata([p], str(Path(p).parent))
            if err:
                raise ValueError(err)
            return out, a, b

        self.strip_btn.setEnabled(False)
        call(work, self.path, on_done=self._stripped, on_error=self._strip_err)

    def _stripped(self, res):
        out, a, b = res
        self.strip_btn.setEnabled(True)
        self.result.setText(f"Saved {Path(out).name} ({human_size(a)} → {human_size(b)})")
        self.result.setProperty("role", "ok")
        repolish(self.result)
        reveal(out)

    def _strip_err(self, msg):
        self.strip_btn.setEnabled(True)
        self.result.setText(msg)
        self.result.setProperty("role", "error")
        repolish(self.result)
