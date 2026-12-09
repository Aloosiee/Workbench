from __future__ import annotations

import math
import os

from PySide6.QtCore import Qt
from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QLineEdit, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QSlider, QSpinBox,
    QTabBar, QVBoxLayout, QWidget,
)

from ..engines import compress_settings as S
from ..jobs import Job, submit
from ..registry import PDF
from ..ui.widgets import FileList, OutputChooser, Results, RunBox, Slider, ToolFrame, human_size, label, panel, repolish, section

DOWNSAMPLE = [("Off", "off"), ("Bicubic downsampling to", "bicubic"), ("Average downsampling to", "average"), ("Subsampling to", "subsample")]
COMPRESSION = [("JPEG", "jpeg"), ("JPEG 2000", "jpx"), ("Smallest of JPEG and JPEG 2000", "auto"), ("ZIP (lossless)", "zip"), ("Keep original", "keep")]
MONO_COMPRESSION = [("Keep original", "keep"), ("CCITT Group 4", "g4"), ("ZIP (lossless)", "zip")]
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
            jpeg = self.comp.currentData() in ("jpeg", "jpx", "auto")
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
    ("text_layers", "Scanned books: shrink the color layer behind text 3× more"),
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
        self.touched = False
        self.lo = self.hi = 1.0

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
        self.t_status = label("Add a PDF, then pick the size you want.", "muted", wrap=True)
        v.addWidget(self.t_status)
        self.t_row = QWidget()
        r = QHBoxLayout(self.t_row)
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(8)
        r.addWidget(QLabel("Target"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, SLIDER_STEPS)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(50)
        self.slider.valueChanged.connect(self._slider_moved)
        self.box = QLineEdit()
        self.box.setFixedWidth(84)
        self.box.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.box.setPlaceholderText("size")
        self.box.setValidator(QRegularExpressionValidator(QRegularExpression(r"^\d{0,6}([.,]\d{0,3})?$"), self.box))
        self.box.textEdited.connect(self._box_edited)
        self.box.editingFinished.connect(self._box_finished)
        self.unit = QLabel("MB")
        r.addWidget(self.slider, 1)
        r.addWidget(self.box)
        r.addWidget(self.unit)
        v.addWidget(self.t_row)
        self.t_range = label("", "help")
        self.t_bar = QProgressBar()
        self.t_bar.setTextVisible(False)
        self.t_bar.setRange(0, 1000)
        self.t_bar.hide()
        self.t_estimate = label("", wrap=True)
        v.addWidget(self.t_range)
        v.addWidget(self.t_bar)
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
        v.addWidget(label("Images are only replaced when the new version is smaller. Downsampling uses the size each image is shown at on the page. Black-and-white images include the text layer of scanned books, so Group 4 at 200 ppi or more keeps text sharp.", "help", wrap=True))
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
            self._load_from_target()
        self._update_run()

    def _load_from_target(self):
        t = self._target_bytes()
        if self.analysis and self._single() and t:
            self.load_settings(S.level_settings(self._level_for(t)))
        self.preset.setCurrentText("From target size")

    def _single(self):
        return len(self.files.files()) == 1

    def _percent(self):
        return len(self.files.files()) > 1

    def _files_changed(self, files):
        self.gen += 1
        self.analysis = None
        self.touched = False
        if self.analysis_job:
            self.analysis_job.cancel()
            self.analysis_job = None
        self.t_bar.hide()
        self.t_estimate.setText("")
        self.t_estimate.setProperty("role", None)
        repolish(self.t_estimate)
        self.t_range.setText("")
        if not files:
            self.t_row.hide()
            self.t_status.setText("Add a PDF, then pick the size you want.")
        elif len(files) == 1:
            size = os.path.getsize(files[0])
            self.lo, self.hi = max(size * 0.01, 50 * 1024), max(size, 60 * 1024)
            self.unit.setText("MB")
            self.t_status.setText(f"{os.path.basename(files[0])} is {human_size(size)} now.")
            self.t_row.show()
            self._set_target(size * 0.5, touched=False)
            self._analyze(files[0])
        else:
            self.unit.setText("%")
            self.t_status.setText(f"{len(files)} PDFs. Each one is aimed at this share of its own size. A file that can't get that small is made as small as its content allows.")
            self.t_row.show()
            self._set_percent(40)
            self.t_range.setText("Percent of each file's current size, from 1 to 100")
        self._update_run()

    def _analyze(self, path):
        gen = self.gen
        self.t_bar.setValue(0)
        self.t_bar.show()
        self.t_estimate.setText("Working out how small this file can get. You can compress now or wait for the estimate.")
        job = Job("workbench.engines.pdf_compress:analyze", [path], "", isolate=True)
        job.signals.progress.connect(lambda d, t: gen == self.gen and t and self.t_bar.setValue(int(d * 1000 / t)))
        job.signals.finished.connect(lambda outs, secs: gen == self.gen and self._analyzed(outs[0]))
        job.signals.failed.connect(lambda m: gen == self.gen and self._analysis_failed(m))
        self.analysis_job = job
        submit(job)

    def _analysis_failed(self, msg):
        self.analysis_job = None
        self.t_bar.hide()
        self.t_estimate.setText(f"Couldn't estimate sizes: {msg}")
        self.t_estimate.setProperty("role", "error")
        repolish(self.t_estimate)
        self._update_run()

    def _analyzed(self, a):
        self.analysis_job = None
        self.analysis = a
        self.t_bar.hide()
        size, floor = a["size"], a["curve"][-1][1]
        share = a["compressible"] / size if size else 0
        kind = "mostly scanned pages or photos" if share > 0.6 else ("a mix of text and images" if share > 0.15 else "mostly text and drawings")
        self.t_status.setText(f"{a['pages']} pages, {kind}. {human_size(size)} now.")
        if floor < size * 0.9:
            self.lo, self.hi = max(floor, 50 * 1024), max(size, 60 * 1024)
            self.t_range.setText(f"From about {human_size(floor)} up to {human_size(size)}")
            if not self.touched:
                default = next((sz for t, sz in a["curve"] if t >= S.LEVELS[6]), floor)
                self._set_target(default, touched=False)
            elif self._target_bytes():
                self._set_target(self._target_bytes(), touched=True)
        else:
            self.t_range.setText("")
        self._estimate()
        self._update_run()

    def _bytes_from_slider(self, v):
        return self.lo * (self.hi / self.lo) ** (v / SLIDER_STEPS)

    def _slider_from_bytes(self, b):
        b = min(max(b, self.lo), self.hi)
        return int(round(SLIDER_STEPS * math.log(b / self.lo) / math.log(self.hi / self.lo))) if self.hi > self.lo else SLIDER_STEPS

    @staticmethod
    def _fmt_mb(b):
        mb = b / 1048576
        return f"{mb:.3f}" if mb < 1 else f"{mb:.2f}" if mb < 10 else f"{mb:.1f}" if mb < 100 else f"{mb:.0f}"

    def _set_target(self, b, touched):
        self.touched = touched
        self.slider.blockSignals(True)
        self.slider.setValue(self._slider_from_bytes(b))
        self.slider.blockSignals(False)
        self.box.setText(self._fmt_mb(b))
        self._estimate()
        self._update_run()

    def _set_percent(self, pct):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(SLIDER_STEPS * (pct - 1) / 99)))
        self.slider.blockSignals(False)
        self.box.setText(f"{pct:g}")
        self._estimate()
        self._update_run()

    def _slider_moved(self, v):
        self.touched = True
        if self._percent():
            self.box.setText(f"{round(1 + 99 * v / SLIDER_STEPS):g}")
        else:
            self.box.setText(self._fmt_mb(self._bytes_from_slider(v)))
        self._estimate()
        self._update_run()

    def _box_value(self):
        text = self.box.text().strip().replace(",", ".")
        try:
            v = float(text)
        except ValueError:
            return None
        return v if v > 0 else None

    def _box_edited(self, _text):
        self.touched = True
        v = self._box_value()
        if v is not None:
            self.slider.blockSignals(True)
            if self._percent():
                self.slider.setValue(int(round(SLIDER_STEPS * (min(max(v, 1), 100) - 1) / 99)))
            else:
                self.slider.setValue(self._slider_from_bytes(v * 1048576))
            self.slider.blockSignals(False)
        self._estimate()
        self._update_run()

    def _box_finished(self):
        v = self._box_value()
        if v is not None and self._percent() and v > 100:
            self._set_percent(100)

    def _target_bytes(self):
        v = self._box_value()
        if v is None or self._percent():
            return None
        return v * 1048576

    def _level_for(self, target):
        for t, size in self.analysis["curve"]:
            if size <= target:
                return t
        return 1.0

    def _say_estimate(self, text, role=None):
        self.t_estimate.setText(text)
        self.t_estimate.setProperty("role", role)
        repolish(self.t_estimate)

    def _estimate(self):
        files = self.files.files()
        if not files:
            return
        v = self._box_value()
        if self._percent():
            if v is None:
                self._say_estimate("Enter a percentage from 1 to 100.", "error")
            elif v > 100:
                self._say_estimate("A percentage can't be over 100.", "error")
            else:
                self._say_estimate(f"Each PDF will be aimed at about {v:g}% of its current size.")
            return
        if v is None:
            self._say_estimate("Enter a size in MB, like 25 or 2.5.", "error")
            return
        target = v * 1048576
        if self.analysis is None:
            if self.analysis_job is not None:
                self._say_estimate("Working out how small this file can get. You can compress now or wait for the estimate.")
            return
        a = self.analysis
        floor = a["curve"][-1][1]
        if floor >= a["size"] * 0.9:
            self._say_estimate("There are no photos or scans big enough to shrink here, so Workbench will only clean the file up without losing anything. That often saves 10 to 50%.")
            return
        if target >= a["size"]:
            self._say_estimate(f"That's not smaller than the file ({human_size(a['size'])}). Images will be left as they are and only lossless clean-up is applied.")
            return
        if target < floor:
            self._say_estimate(f"This file can't get that small. The smallest is about {human_size(floor)}, so Workbench will aim for that.", "error")
            return
        t = self._level_for(target)
        expected = dict(a["curve"])[t]
        if expected >= a["size"] * 0.97:
            self._say_estimate("At this size the images are left as they are. Only lossless clean-up is applied.")
        else:
            self._say_estimate(f"Expected about {human_size(expected)}, with {S.describe(t)}.")

    def _validity(self):
        files = self.files.files()
        if not files:
            return "Add a PDF first"
        if self.tabs.currentIndex() == 0:
            v = self._box_value()
            if v is None:
                return "Enter a percentage first" if self._percent() else "Enter a target size in MB first"
            if self._percent() and v > 100:
                return "The percentage must be between 1 and 100"
        return ""

    def _update_run(self):
        if self.runbox.running:
            return
        why = self._validity()
        self.runbox.set_enabled(not why, why)
        if why:
            self.runbox.say(why, "muted")
            self._why = True
        elif getattr(self, "_why", False):
            self.runbox.say("")
            self._why = False

    def start(self):
        files = self.files.files()
        if self.runbox.running or self._validity():
            return
        out_dir = self.out.resolve(files)
        if self.tabs.currentIndex() == 1:
            kw = {"mode": "settings", "settings": self.settings()}
        elif self._percent():
            kw = {"mode": "target", "target_pct": min(self._box_value(), 100)}
        else:
            a = self.analysis
            if a is not None and a["curve"][-1][1] >= a["size"] * 0.9:
                kw = {"mode": "settings", "settings": S.preset("Lossless (no image changes)")}
            else:
                kw = {"mode": "target", "target_mb": self._box_value(), "analysis": a}
            if self.analysis_job is not None:
                self.analysis_job.cancel()
                self.analysis_job = None
                self.t_bar.hide()
                self.gen += 1
        self._why = False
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
        self._update_run()

    def _failed(self, msg):
        self.runbox.stop()
        self.runbox.say(msg, "error")
        self.job = None
        self._update_run()

    def _cancelled(self):
        self.runbox.stop()
        self.runbox.say("Cancelled", "muted")
        self.job = None
        self._update_run()
