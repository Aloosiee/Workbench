from __future__ import annotations

import math
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QSlider, QSpinBox,
    QTabBar, QVBoxLayout, QWidget,
)

from ..engines import compress_settings as S
from ..jobs import Job, submit
from ..registry import PDF
from ..ui.widgets import FileList, OutputChooser, Results, RunBox, Slider, ToolFrame, human_size, label, panel, repolish, section

DOWNSAMPLE = [("Off", "off"), ("Bicubic downsampling to", "bicubic"), ("Average downsampling to", "average"), ("Subsampling to", "subsample")]
COMPRESSION = [("JPEG", "jpeg"), ("ZIP (lossless)", "zip"), ("Keep original", "keep")]
MONO_COMPRESSION = [("Keep original", "keep"), ("ZIP (lossless)", "zip")]
SLIDER_STEPS = 1000


def _combo(items, value):
    c = QComboBox()
    for text, val in items:
        c.addItem(text, val)
    c.setCurrentIndex(max(0, c.findData(value)))
    return c


class ImageGroup(QFrame):
    def __init__(self, title, kind, on_change):
        super().__init__()
        self.kind = kind
        self.setObjectName("Group")
        g = QGridLayout(self)
        g.setContentsMargins(0, 4, 0, 4)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(6)
        g.addWidget(section(title), 0, 0, 1, 4)
        d = S.DEFAULTS[kind]
        self.down = _combo(DOWNSAMPLE, d["downsample"])
        self.ppi = QSpinBox()
        self.ppi.setFixedWidth(96)
        self.ppi.setRange(9, 2400)
        self.ppi.setSuffix(" ppi")
        self.ppi.setValue(d["ppi"])
        self.above = QSpinBox()
        self.above.setFixedWidth(96)
        self.above.setRange(9, 4800)
        self.above.setSuffix(" ppi")
        self.above.setValue(d["above"])
        g.addWidget(self.down, 1, 0, 1, 4)
        g.addWidget(self.ppi, 2, 0)
        g.addWidget(label("for images above", "muted"), 2, 1)
        g.addWidget(self.above, 2, 2)
        g.setColumnStretch(3, 1)
        self.comp = _combo(MONO_COMPRESSION if kind == "mono" else COMPRESSION, d["compression"])
        g.addWidget(QLabel("Compression"), 3, 0)
        g.addWidget(self.comp, 3, 1, 1, 3)
        self.quality = None
        if kind != "mono":
            self.quality = Slider(d["quality"], 1, 100)
            self.qlabel = QLabel("Image quality")
            g.addWidget(self.qlabel, 4, 0)
            g.addWidget(self.quality, 4, 1, 1, 3)
            self.quality.s.valueChanged.connect(on_change)
        for w in (self.down, self.comp):
            w.currentIndexChanged.connect(self._sync)
            w.currentIndexChanged.connect(on_change)
        for w in (self.ppi, self.above):
            w.valueChanged.connect(on_change)
        self._sync()

    def _sync(self):
        on = self.down.currentData() != "off"
        self.ppi.setEnabled(on)
        self.above.setEnabled(on)
        if self.quality:
            jpeg = self.comp.currentData() == "jpeg"
            self.quality.setVisible(jpeg)
            self.qlabel.setVisible(jpeg)

    def value(self):
        v = {"downsample": self.down.currentData(), "ppi": self.ppi.value(), "above": max(self.above.value(), self.ppi.value()), "compression": self.comp.currentData()}
        if self.quality:
            v["quality"] = self.quality.value()
        return v

    def load(self, v):
        widgets = [self.down, self.ppi, self.above, self.comp] + ([self.quality.s] if self.quality else [])
        for w in widgets:
            w.blockSignals(True)
        self.down.setCurrentIndex(max(0, self.down.findData(v["downsample"])))
        self.ppi.setValue(int(v.get("ppi") or self.ppi.value()))
        self.above.setValue(int(v.get("above") or self.above.value()))
        self.comp.setCurrentIndex(max(0, self.comp.findData(v["compression"])))
        if self.quality and "quality" in v:
            self.quality.s.setValue(int(v["quality"]))
            self.quality.v.setText(str(int(v["quality"])))
        for w in widgets:
            w.blockSignals(False)
        self._sync()


OPTION_BOXES = [
    ("compress_streams", "Compress text and line art"),
    ("subset_fonts", "Subset embedded fonts"),
    ("grayscale", "Convert color images to grayscale"),
    ("strip_thumbnails", "Remove page thumbnails"),
    ("strip_metadata", "Remove document metadata"),
    ("strip_attachments", "Remove attached files"),
    ("strip_javascript", "Remove JavaScript"),
]


class CompressPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        self.analysis = None
        self.analysis_job = None
        self.gen = 0
        self.job = None
        self.loading = False

        row = QHBoxLayout()
        row.setSpacing(18)
        self.files = FileList(PDF, True, False, "PDFs")
        self.files.changed.connect(self._files_changed)
        row.addWidget(self.files, 1)

        side = panel()
        sv = QVBoxLayout(side)
        sv.setContentsMargins(18, 14, 18, 18)
        sv.setSpacing(10)
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.addTab("Target size")
        self.tabs.addTab("Advanced")
        self.views = [self._target_tab(), self._advanced_tab()]
        sv.addWidget(self.tabs)
        for v in self.views:
            sv.addWidget(v)
        self.tabs.currentChanged.connect(self._show_view)
        self.tabs.currentChanged.connect(self._tab_changed)
        sv.addWidget(section("Save to"))
        self.out = OutputChooser()
        sv.addWidget(self.out)
        sv.addSpacing(4)
        self.runbox = RunBox("Compress PDF")
        self.runbox.run.connect(self.start)
        self.runbox.cancel.connect(self.stop)
        sv.addWidget(self.runbox)
        self.results = Results()
        sv.addWidget(self.results)
        sv.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(452)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(0, 0, 12, 0)
        hv.addWidget(side)
        hv.addStretch(1)
        scroll.setWidget(holder)
        row.addWidget(scroll)
        self.body.addLayout(row, 1)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.files.browse)
        self._files_changed([])
        self._show_view(0)

    def _show_view(self, i):
        for j, v in enumerate(self.views):
            v.setVisible(j == i)

    def _target_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 6)
        v.setSpacing(8)
        self.t_status = label("Add a PDF to see how small it can get.", "muted", wrap=True)
        self.t_bar = QProgressBar()
        self.t_bar.setTextVisible(False)
        self.t_bar.setRange(0, 1000)
        self.t_bar.hide()
        v.addWidget(self.t_status)
        v.addWidget(self.t_bar)
        self.t_row = QWidget()
        r = QHBoxLayout(self.t_row)
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(8)
        r.addWidget(QLabel("Target"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, SLIDER_STEPS)
        self.slider.valueChanged.connect(self._slider_moved)
        self.spin = QDoubleSpinBox()
        self.spin.setKeyboardTracking(False)
        self.spin.setFixedWidth(112)
        self.spin.valueChanged.connect(self._spin_changed)
        r.addWidget(self.slider, 1)
        r.addWidget(self.spin)
        v.addWidget(self.t_row)
        self.t_range = label("", "help")
        self.t_estimate = label("", wrap=True)
        v.addWidget(self.t_range)
        v.addWidget(self.t_estimate)
        self.t_row.hide()
        return w

    def _advanced_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 6)
        v.setSpacing(12)
        pr = QHBoxLayout()
        pr.addWidget(QLabel("Preset"))
        self.preset = QComboBox()
        self.preset.addItems(["Custom", "From target size", "Screen (72 ppi, smallest)", "Ebook (150 ppi)", "Print (300 ppi)", "Lossless (no image changes)"])
        self.preset.setCurrentText("Ebook (150 ppi)")
        self.preset.activated.connect(self._preset_chosen)
        pr.addWidget(self.preset, 1)
        v.addLayout(pr)
        self.groups = {
            "color": ImageGroup("Color images", "color", self._custom),
            "gray": ImageGroup("Grayscale images", "gray", self._custom),
            "mono": ImageGroup("Monochrome images", "mono", self._custom),
        }
        for g in self.groups.values():
            v.addWidget(g)
        v.addWidget(section("Other"))
        self.boxes = {}
        for key, text in OPTION_BOXES:
            c = QCheckBox(text)
            c.setChecked(bool(S.DEFAULTS[key]))
            c.toggled.connect(self._custom)
            self.boxes[key] = c
            v.addWidget(c)
        v.addWidget(label("Images are only replaced when the new version is smaller. Downsampling uses the size each image is shown at on the page.", "help", wrap=True))
        self.load_settings(S.preset("Ebook (150 ppi)"))
        return w

    def _custom(self, *_):
        if not self.loading:
            self.preset.setCurrentText("Custom")

    def _preset_chosen(self, _=None):
        name = self.preset.currentText()
        if name == "From target size":
            self._load_from_target()
        elif name != "Custom":
            self.load_settings(S.preset(name))

    def load_settings(self, s):
        self.loading = True
        for k, g in self.groups.items():
            g.load(s[k])
        for k, c in self.boxes.items():
            c.setChecked(bool(s.get(k)))
        self.loading = False

    def settings(self):
        s = {k: g.value() for k, g in self.groups.items()}
        s.update({k: c.isChecked() for k, c in self.boxes.items()})
        return s

    def _tab_changed(self, i):
        if i == 1 and self.preset.currentText() in ("Ebook (150 ppi)", "From target size") and self.analysis and self._single():
            self.preset.setCurrentText("From target size")
            self._load_from_target()
        self._update_run()

    def _load_from_target(self):
        if self.analysis and self._single():
            self.load_settings(S.level_settings(self._level_for(self._target_bytes())))
        self.preset.setCurrentText("From target size")

    def _single(self):
        return len(self.files.files()) == 1

    def _files_changed(self, files):
        self.gen += 1
        self.analysis = None
        if self.analysis_job:
            self.analysis_job.cancel()
            self.analysis_job = None
        self.t_bar.hide()
        self.t_row.hide()
        self.t_range.setText("")
        self.t_estimate.setText("")
        if not files:
            self.t_status.setText("Add a PDF to see how small it can get.")
        elif len(files) == 1:
            self._analyze(files[0])
        else:
            self._percent_mode(len(files))
        self._update_run()

    def _percent_mode(self, n):
        self.t_status.setText(f"{n} PDFs. Each one is aimed at the share of its own size you pick. A file that can't get that small is made as small as its content allows.")
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setDecimals(0)
        self.spin.setRange(5, 100)
        self.spin.setSuffix(" %")
        self.spin.setValue(40)
        self.slider.setValue(int(SLIDER_STEPS * (40 - 5) / 95))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)
        self.t_row.show()
        self.t_range.setText("Percent of each file's current size")

    def _analyze(self, path):
        gen = self.gen
        self.t_status.setText(f"Checking {os.path.basename(path)}…")
        self.t_bar.setValue(0)
        self.t_bar.show()
        job = Job("workbench.engines.pdf_compress:analyze", [path], "", isolate=True)
        job.signals.progress.connect(lambda d, t: gen == self.gen and t and self.t_bar.setValue(int(d * 1000 / t)))
        job.signals.finished.connect(lambda outs, secs: gen == self.gen and self._analyzed(outs[0]))
        job.signals.failed.connect(lambda m: gen == self.gen and self._analysis_failed(m))
        self.analysis_job = job
        submit(job)

    def _analysis_failed(self, msg):
        self.analysis_job = None
        self.t_bar.hide()
        self.t_status.setText(msg)
        self.t_status.setProperty("role", "error")
        repolish(self.t_status)
        self._update_run()

    def _analyzed(self, a):
        self.analysis_job = None
        self.analysis = a
        self.t_bar.hide()
        self.t_status.setProperty("role", "muted")
        repolish(self.t_status)
        size, floor = a["size"], a["curve"][-1][1]
        share = a["compressible"] / size if size else 0
        kind = "mostly scanned pages or photos" if share > 0.6 else ("a mix of text and images" if share > 0.15 else "mostly text and drawings")
        self.t_status.setText(f"{a['pages']} pages, {kind}.")
        if floor >= size * 0.9:
            self.t_row.hide()
            self.t_range.setText("")
            self.t_estimate.setText("There are no photos or scans here big enough to shrink, so the size slider can't do much. Compressing still cleans up the file without losing anything, which often saves 10 to 50%.")
            self._update_run()
            return
        self.lo, self.hi = max(floor, 1024), size
        self.spin.blockSignals(True)
        self.spin.setSuffix(" MB")
        mb_lo, mb_hi = self.lo / 1048576, self.hi / 1048576
        self.spin.setDecimals(2 if mb_hi < 10 else 1)
        self.spin.setRange(round(mb_lo, 2), round(mb_hi, 2))
        self.spin.blockSignals(False)
        self.t_range.setText(f"Now {human_size(size)}  ·  smallest about {human_size(floor)}")
        default = next((sz for t, sz in a["curve"] if t >= S.LEVELS[6]), floor)
        self._set_target(default)
        self.t_row.show()
        self._update_run()

    def _bytes_from_slider(self, v):
        return self.lo * (self.hi / self.lo) ** (v / SLIDER_STEPS)

    def _slider_from_bytes(self, b):
        b = min(max(b, self.lo), self.hi)
        return int(round(SLIDER_STEPS * math.log(b / self.lo) / math.log(self.hi / self.lo))) if self.hi > self.lo else SLIDER_STEPS

    def _set_target(self, b):
        self.slider.blockSignals(True)
        self.spin.blockSignals(True)
        self.slider.setValue(self._slider_from_bytes(b))
        self.spin.setValue(b / 1048576)
        self.slider.blockSignals(False)
        self.spin.blockSignals(False)
        self._estimate()

    def _slider_moved(self, v):
        if self.analysis and self._single():
            self.spin.blockSignals(True)
            self.spin.setValue(self._bytes_from_slider(v) / 1048576)
            self.spin.blockSignals(False)
            self._estimate()
        else:
            self.spin.blockSignals(True)
            self.spin.setValue(5 + 95 * v / SLIDER_STEPS)
            self.spin.blockSignals(False)

    def _spin_changed(self, val):
        self.slider.blockSignals(True)
        if self.analysis and self._single():
            self.slider.setValue(self._slider_from_bytes(val * 1048576))
            self._estimate()
        else:
            self.slider.setValue(int(SLIDER_STEPS * (val - 5) / 95))
        self.slider.blockSignals(False)

    def _target_bytes(self):
        return self.spin.value() * 1048576

    def _level_for(self, target):
        for t, size in self.analysis["curve"]:
            if size <= target:
                return t
        return 1.0

    def _estimate(self):
        if not self.analysis:
            return
        target = self._target_bytes()
        t = self._level_for(target)
        expected = dict(self.analysis["curve"])[t]
        if expected >= self.analysis["size"] * 0.97:
            self.t_estimate.setText("At this size the images are left as they are. Only lossless clean-up is applied.")
        else:
            self.t_estimate.setText(f"Expected about {human_size(expected)}, with {S.describe(t)}.")

    def _update_run(self):
        files = self.files.files()
        busy = self.analysis_job is not None and self.tabs.currentIndex() == 0
        why = "Add a PDF first" if not files else ("Checking the file…" if busy else "")
        self.runbox.set_enabled(bool(files) and not busy, why)

    def start(self):
        files = self.files.files()
        if self.runbox.running or not files or (self.analysis_job and self.tabs.currentIndex() == 0):
            return
        out_dir = self.out.resolve(files)
        if self.tabs.currentIndex() == 1:
            kw = {"mode": "settings", "settings": self.settings()}
        elif len(files) == 1 and self.analysis:
            if not self.t_row.isVisible():
                kw = {"mode": "settings", "settings": S.preset("Lossless (no image changes)")}
            else:
                kw = {"mode": "target", "target_mb": self.spin.value(), "analysis": self.analysis}
        elif len(files) > 1:
            kw = {"mode": "target", "target_pct": self.spin.value()}
        else:
            kw = {"mode": "settings", "settings": S.preset("Ebook (150 ppi)")}
        self.results.clear()
        self.runbox.start()
        self.job = Job("workbench.engines.pdf_compress:compress", files, out_dir, **kw)
        s = self.job.signals
        s.progress.connect(self.runbox.progress)
        s.log.connect(self.results.add_log)
        s.finished.connect(self._done)
        s.failed.connect(self._failed)
        s.cancelled.connect(self._cancelled)
        submit(self.job)

    def stop(self):
        if self.job:
            self.job.cancel()
            self.runbox.say("Cancelling…")

    def _done(self, outs, secs):
        self.runbox.stop()
        self.runbox.say(f"Done in {secs:.1f} s  ·  {len(outs)} file{'s' if len(outs) != 1 else ''} saved", "ok")
        self.results.set_outputs(outs)
        self.job = None

    def _failed(self, msg):
        self.runbox.stop()
        self.runbox.say(msg, "error")
        self.job = None

    def _cancelled(self):
        self.runbox.stop()
        self.runbox.say("Cancelled", "muted")
        self.job = None
