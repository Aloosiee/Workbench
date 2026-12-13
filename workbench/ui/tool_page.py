from __future__ import annotations

from PySide6.QtGui import QKeySequence, QShortcut

from ..jobs import Job, submit
from ..registry import IMG
from .preview_pane import PreviewPane
from .widgets import Card, FileList, OptionsForm, OutputChooser, Results, RunBox, ToolFrame


NO_PREVIEW = {"pdf-office"}


def has_preview(tool):
    return tool.category in ("PDF", "Images", "Media") and tool.id not in NO_PREVIEW


class ToolPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        spec = tool.spec
        self.spec = spec
        noun = {"PDF": "PDFs", "Images": "images", "Media": "video or audio files"}.get(tool.category, "files")
        icon = tool.category if tool.category in ("PDF", "Images", "Media") else "PDF"
        if spec.accepts and all(a in (".pdf",) for a in spec.accepts):
            noun = "PDFs" if spec.multiple else "a PDF"
        elif spec.accepts and set(spec.accepts) <= set(IMG):
            noun, icon = ("images" if spec.multiple else "an image"), "Images"
        elif tool.id == "pdf-office":
            noun = "documents"
        self.files = FileList(spec.accepts, spec.multiple, spec.reorderable, noun, icon=icon)
        self.files.changed.connect(self._files_changed)
        self.drop_target = self.files
        self.preview = PreviewPane(tool.id) if has_preview(tool) else None
        col = self.cards(side=self.preview)
        col.insertWidget(0, self.files)
        self.form = OptionsForm(spec.options)
        if self.preview:
            self.form.changed.connect(lambda: self.preview.set_options(self.form.values()))
            self.preview.set_options(self.form.values())
        if spec.options:
            col.addSpacing(20)
            opts = Card("options", "Options")
            opts.body(margins=(52, 0, 16, 16)).addWidget(self.form)
            col.addWidget(opts)
        col.addSpacing(20 if not spec.options else 0)
        save = Card("folder", "Save to")
        self.out = OutputChooser()
        self.out.setFixedWidth(280)
        save.add_right(self.out)
        col.addWidget(save)
        self.runbox = RunBox(spec.action)
        self.runbox.run.connect(self.start)
        self.runbox.cancel.connect(self.stop)
        col.addWidget(self.runbox)
        self.results = Results()
        col.addWidget(self.results)
        col.addStretch(1)

        self.job = None
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.files.browse)
        self._files_changed([])

    def _files_changed(self, files):
        if self.preview:
            self.preview.set_files(files)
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
