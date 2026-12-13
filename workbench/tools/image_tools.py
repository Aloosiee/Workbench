from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..jobs import call
from ..registry import IMG
from ..ui.widgets import Card, FileList, ToolFrame, button, human_size, label, repolish, reveal


class ExifPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        self.files = FileList(IMG, multiple=False, noun="an image", icon="Images")
        self.files.changed.connect(self._changed)
        self.drop_target = self.files
        col = self.cards()
        col.addWidget(self.files)
        col.addSpacing(20)
        self.info_card = Card("Images", "What this photo reveals", "Drop a photo to see what it reveals about you.")
        self.summary = self.info_card.subtitle
        body = self.info_card.body(spacing=10)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.preview.setFixedSize(296, 220)
        top.addWidget(self.preview)
        side = QVBoxLayout()
        self.gps = label("", wrap=True)
        self.map_btn = button("Open location in browser")
        self.map_btn.clicked.connect(self._map)
        side.addWidget(self.gps)
        side.addWidget(self.map_btn, 0, Qt.AlignLeft)
        side.addStretch(1)
        top.addLayout(side, 1)
        body.addLayout(top)
        col.addWidget(self.info_card)
        meta = Card("options", "Metadata")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Group", "Tag", "Value"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setMinimumHeight(360)
        hh = self.table.horizontalHeader()
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        meta.body(margins=(16, 0, 16, 16)).addWidget(self.table)
        col.addWidget(meta)
        run = QHBoxLayout()
        run.setContentsMargins(0, 12, 0, 0)
        self.result = label("", "muted", wrap=True)
        self.strip_btn = button("Remove metadata", primary=True, tip="Saves a copy next to the original, without EXIF, GPS or camera data")
        self.strip_btn.setMinimumWidth(120)
        self.strip_btn.clicked.connect(self._strip)
        run.addWidget(self.result, 1)
        run.addWidget(self.strip_btn, 0, Qt.AlignRight)
        col.addLayout(run)
        col.addStretch(1)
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
        self.preview.setVisible(on)
        self.summary.setText("Reading…" if on else "Drop a photo to see what it reveals about you.")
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
