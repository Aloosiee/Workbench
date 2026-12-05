from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..jobs import Job, submit
from .widgets import FileList, OptionsForm, OutputChooser, Results, RunBox, ToolFrame, panel, section


class ToolPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        spec = tool.spec
        self.spec = spec
        row = QHBoxLayout()
        row.setSpacing(18)
        noun = {"PDF": "PDFs", "Images": "images", "Media": "video or audio files"}.get(tool.category, "files")
        if spec.accepts and all(a in (".pdf",) for a in spec.accepts):
            noun = "PDFs" if spec.multiple else "a PDF"
        elif tool.id == "pdf-office":
            noun = "documents"
        self.files = FileList(spec.accepts, spec.multiple, spec.reorderable, noun)
        self.files.changed.connect(self._files_changed)
        row.addWidget(self.files, 1)

        side = panel()
        side.setFixedWidth(340)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(18, 18, 18, 18)
        sv.setSpacing(10)
        self.form = OptionsForm(spec.options)
        if spec.options:
            sv.addWidget(section("Options"))
            sv.addWidget(self.form)
            sv.addSpacing(6)
        sv.addWidget(section("Save to"))
        self.out = OutputChooser()
        sv.addWidget(self.out)
        sv.addSpacing(6)
        self.runbox = RunBox(spec.action)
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
        scroll.setFixedWidth(352)
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(0, 0, 12, 0)
        hv.addWidget(side)
        hv.addStretch(1)
        scroll.setWidget(holder)
        row.addWidget(scroll)
        self.body.addLayout(row, 1)

        self.job = None
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.files.browse)
        self._files_changed([])

    def _files_changed(self, files):
        need = self.spec.min_files
        ok = len(files) >= need
        why = "" if ok else (f"Add at least {need} files" if need > 1 else "Add a file first")
        self.runbox.set_enabled(ok, why)
        if not self.runbox.running and files:
            self.runbox.say("" if ok else why)

    def start(self):
        files = self.files.files()
        if self.runbox.running or len(files) < self.spec.min_files:
            return
        opts = self.form.values()
        out_dir = self.out.resolve(files)
        self.results.clear()
        self.runbox.start()
        self.job = Job(self.spec.run, files, out_dir, **opts)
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
        n = len(outs)
        self.runbox.say(f"Done in {secs:.1f} s  ·  {n} file{'s' if n != 1 else ''} saved", "ok")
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
