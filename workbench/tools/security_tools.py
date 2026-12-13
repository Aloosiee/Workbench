from __future__ import annotations

import base64
import math
import uuid
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLineEdit, QPlainTextEdit,
    QProgressBar, QSlider, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from ..jobs import Job, submit
from ..ui import theme
from ..ui.widgets import Card, FileList, FlowLayout, ToolFrame, button, label, repolish


def copy_secret(text, status_label=None, clear_after=45):
    cb = QGuiApplication.clipboard()
    cb.setText(text)
    if status_label is not None:
        status_label.setText(f"Copied. Clipboard clears in {clear_after} s.")
    QTimer.singleShot(clear_after * 1000, lambda: cb.text() == text and cb.clear())


def strength(bits):
    if bits < 40:
        return "Weak", "danger"
    if bits < 60:
        return "Fair", "warn"
    if bits < 80:
        return "Strong", "ok"
    return "Very strong", "ok"


class Generator(QWidget):
    def __init__(self, build_options, generate, entropy):
        super().__init__()
        self.generate_fn, self.entropy_fn = generate, entropy
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 16, 0, 0)
        v.setSpacing(12)
        out_row = QHBoxLayout()
        self.out = QLineEdit()
        self.out.setObjectName("BigOut")
        self.out.setReadOnly(True)
        self.gen = button("Generate", tip="Ctrl+G")
        self.copy = button("Copy", primary=True)
        self.gen.clicked.connect(self.refresh)
        self.copy.clicked.connect(lambda: copy_secret(self.out.text(), self.note))
        out_row.addWidget(self.out, 1)
        out_row.addWidget(self.gen)
        out_row.addWidget(self.copy)
        v.addLayout(out_row)
        meter = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setRange(0, 128)
        self.bar.setTextVisible(False)
        self.bar.setFixedWidth(220)
        self.rating = label("")
        self.note = label("", "muted")
        meter.addWidget(self.bar)
        meter.addWidget(self.rating)
        meter.addStretch()
        meter.addWidget(self.note)
        v.addLayout(meter)
        box = Card("options", "Options")
        bl = QFormLayout()
        bl.setVerticalSpacing(10)
        box.body(margins=(52, 0, 16, 16)).addLayout(bl)
        build_options(bl, self.refresh)
        v.addSpacing(8)
        v.addWidget(box)
        v.addStretch(1)

    def refresh(self, *_):
        try:
            value = self.generate_fn()
        except ValueError as e:
            self.out.setText("")
            self.rating.setText(str(e))
            return
        self.out.setText(value)
        bits = self.entropy_fn(value)
        name, role = strength(bits)
        self.bar.setValue(min(128, int(bits)))
        color = theme.T[role]
        self.bar.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; border-radius: 3px; }}")
        self.rating.setText(f"{name}  ·  about {bits:.0f} bits of entropy")
        self.note.setText("")


class PasswordPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        import wb_core

        self.core = wb_core
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        self.pw = Generator(self._pw_opts, self._pw, self._pw_bits)
        self.pp = Generator(self._pp_opts, self._pp, self._pp_bits)
        self.key = Generator(self._key_opts, self._key, self._key_bits)
        tabs.addTab(self.pw, "Password")
        tabs.addTab(self.pp, "Passphrase")
        tabs.addTab(self.key, "Secret key / UUID")
        self.tabs = tabs
        col = self.cards()
        col.addWidget(tabs)
        col.addWidget(label("Generated with the operating system's secure random source in the Rust core. Nothing is stored or sent anywhere.", "help", wrap=True))
        col.addStretch(1)
        for g in (self.pw, self.pp, self.key):
            g.refresh()
        from PySide6.QtGui import QKeySequence, QShortcut

        QShortcut(QKeySequence("Ctrl+G"), self, activated=lambda: self.tabs.currentWidget().refresh())

    def _pw_opts(self, form, cb):
        row = QHBoxLayout()
        self.len_slider = QSlider(Qt.Horizontal)
        self.len_slider.setRange(6, 128)
        self.len_slider.setValue(20)
        self.len_spin = QSpinBox()
        self.len_spin.setRange(6, 128)
        self.len_spin.setValue(20)
        self.len_slider.valueChanged.connect(self.len_spin.setValue)
        self.len_spin.valueChanged.connect(self.len_slider.setValue)
        self.len_spin.valueChanged.connect(cb)
        row.addWidget(self.len_slider, 1)
        row.addWidget(self.len_spin)
        form.addRow("Length", row)
        self.cls = {}
        for key, text in (("lower", "Lowercase (a-z)"), ("upper", "Uppercase (A-Z)"), ("digits", "Numbers (0-9)"), ("symbols", "Symbols (!@#…)"), ("avoid_ambiguous", "Avoid look-alikes (l, 1, O, 0)")):
            c = QCheckBox(text)
            c.setChecked(key != "avoid_ambiguous")
            c.toggled.connect(cb)
            self.cls[key] = c
            form.addRow("", c)

    def _pw(self):
        return self.core.password(self.len_spin.value(), **{k: c.isChecked() for k, c in self.cls.items()})

    def _pw_bits(self, value):
        pool = 0
        amb = self.cls["avoid_ambiguous"].isChecked()
        for key, n, n_amb in (("lower", 26, 24), ("upper", 26, 24), ("digits", 10, 8), ("symbols", 25, 25)):
            if self.cls[key].isChecked():
                pool += n_amb if amb else n
        return len(value) * math.log2(max(pool, 2))

    def _pp_opts(self, form, cb):
        self.words = QSpinBox()
        self.words.setRange(3, 20)
        self.words.setValue(5)
        self.words.valueChanged.connect(cb)
        self.sep = QComboBox()
        for t, v in (("Hyphen  -", "-"), ("Space", " "), ("Period  .", "."), ("Underscore  _", "_"), ("None", "")):
            self.sep.addItem(t, v)
        self.sep.currentIndexChanged.connect(cb)
        self.cap = QCheckBox("Capitalize words")
        self.num = QCheckBox("Add a number")
        self.cap.toggled.connect(cb)
        self.num.toggled.connect(cb)
        form.addRow("Words", self.words)
        form.addRow("Separator", self.sep)
        form.addRow("", self.cap)
        form.addRow("", self.num)
        form.addRow("", label(f"Words come from the EFF long wordlist ({self.core.wordlist_size()} words).", "help"))

    def _pp(self):
        return self.core.passphrase(self.words.value(), self.sep.currentData(), self.cap.isChecked(), self.num.isChecked())

    def _pp_bits(self, value):
        bits = self.words.value() * math.log2(self.core.wordlist_size())
        if self.num.isChecked():
            bits += math.log2(100) + math.log2(self.words.value())
        return bits

    def _key_opts(self, form, cb):
        self.kfmt = QComboBox()
        self.kfmt.addItems(["Hex", "Base64", "Base64 URL-safe", "UUID v4", "UUID v7"])
        self.kfmt.currentIndexChanged.connect(cb)
        self.kbytes = QComboBox()
        for n in (16, 24, 32, 48, 64):
            self.kbytes.addItem(f"{n} bytes ({n * 8} bits)", n)
        self.kbytes.setCurrentIndex(2)
        self.kbytes.currentIndexChanged.connect(cb)
        form.addRow("Format", self.kfmt)
        form.addRow("Size", self.kbytes)

    def _key(self):
        fmt = self.kfmt.currentText()
        self.kbytes.setEnabled(not fmt.startswith("UUID"))
        if fmt == "UUID v4":
            return str(uuid.UUID(bytes=bytes(self.core.random_bytes(16)), version=4))
        if fmt == "UUID v7":
            return _uuid7(bytes(self.core.random_bytes(10)))
        raw = bytes(self.core.random_bytes(self.kbytes.currentData()))
        if fmt == "Hex":
            return raw.hex()
        if fmt == "Base64":
            return base64.b64encode(raw).decode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    def _key_bits(self, value):
        fmt = self.kfmt.currentText()
        if fmt == "UUID v4":
            return 122
        if fmt == "UUID v7":
            return 74
        return self.kbytes.currentData() * 8


def _uuid7(rand10):
    import time

    ms = int(time.time() * 1000)
    b = bytearray(ms.to_bytes(6, "big") + rand10)
    b[6] = 0x70 | (b[6] & 0x0F)
    b[8] = 0x80 | (b[8] & 0x3F)
    return str(uuid.UUID(bytes=bytes(b)))


ALGOS = [("md5", "MD5"), ("sha1", "SHA-1"), ("sha256", "SHA-256"), ("sha384", "SHA-384"), ("sha512", "SHA-512"), ("blake3", "BLAKE3")]


def hash_job(files, out_dir, ctx, algos=()):
    import wb_core

    rows = wb_core.hash_files(files, list(algos), progress=lambda d, t: ctx.progress(d, t))
    return rows


class HashPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        import wb_core

        self.core = wb_core
        col = self.cards()
        algos = Card("Security", "Algorithms")
        top = FlowLayout(spacing=16)
        algos.body(spacing=8).addLayout(top)
        self.algos = {}
        for key, name in ALGOS:
            c = QCheckBox(name)
            c.setChecked(key in ("md5", "sha1", "sha256", "sha512"))
            c.toggled.connect(self._update_text)
            self.algos[key] = c
            top.addWidget(c)
        col.addWidget(algos)
        verify = Card("search", "Verify", "Paste the hash you expect. Matching results are highlighted.")
        cmp_row = QHBoxLayout()
        self.compare = QLineEdit()
        self.compare.setProperty("mono", True)
        self.compare.setPlaceholderText("Paste an expected hash to verify (optional)")
        self.compare.textChanged.connect(self._check)
        self.match = label("")
        cmp_row.addWidget(self.compare, 1)
        cmp_row.addWidget(self.match)
        verify.body(spacing=8).addLayout(cmp_row)
        col.addWidget(verify)
        col.addSpacing(16)

        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tw = QWidget()
        tv = QVBoxLayout(tw)
        tv.setContentsMargins(0, 12, 0, 0)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Type or paste text. Hashes update as you type (UTF-8).")
        self.text.textChanged.connect(self._update_text)
        self.text_out = self._table()
        sp = QSplitter(Qt.Vertical)
        sp.addWidget(self.text)
        sp.addWidget(self.text_out)
        sp.setSizes([160, 220])
        tv.addWidget(sp)
        tabs.addTab(tw, "Text")

        fw = QWidget()
        fv = QVBoxLayout(fw)
        fv.setContentsMargins(0, 12, 0, 0)
        fv.setSpacing(10)
        self.files = FileList([], multiple=True, noun="files")
        self.drop_target = self.files
        self.files.changed.connect(lambda f: self.hash_btn.setEnabled(bool(f)))
        fv.addWidget(self.files)
        row = QHBoxLayout()
        self.hash_btn = button("Hash files", primary=True)
        self.hash_btn.setEnabled(False)
        self.hash_btn.clicked.connect(self._hash_files)
        self.fstatus = label("", "muted")
        self.fbar = QProgressBar()
        self.fbar.setTextVisible(False)
        self.fbar.setFixedWidth(200)
        self.fbar.hide()
        row.addWidget(self.hash_btn)
        row.addWidget(self.fbar)
        row.addWidget(self.fstatus, 1)
        fv.addLayout(row)
        self.file_out = self._table(file_col=True)
        fv.addWidget(self.file_out, 1)
        tabs.addTab(fw, "Files")
        tabs.setMinimumHeight(480)
        self.files.changed.connect(lambda f: f and tabs.setCurrentIndex(1))
        col.addWidget(tabs)
        col.addWidget(label("Double-click a hash to copy it.", "help"))
        col.addStretch(1)
        self._update_text()

    def _table(self, file_col=False):
        cols = ["File", "Algorithm", "Hash"] if file_col else ["Algorithm", "Hash"]
        t = QTableWidget(0, len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().hide()
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setShowGrid(False)
        t.setWordWrap(False)
        hh = t.horizontalHeader()
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i in range(len(cols) - 1):
            hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(len(cols) - 1, QHeaderView.Stretch)
        t.cellDoubleClicked.connect(lambda r, c, t=t: self._copy_cell(t, r))
        return t

    def _copy_cell(self, t, r):
        it = t.item(r, t.columnCount() - 1)
        if it:
            QGuiApplication.clipboard().setText(it.text())
            self.match.setText("Copied")

    def _selected(self):
        return [k for k, c in self.algos.items() if c.isChecked()]

    def _fill(self, table, rows):
        table.setRowCount(len(rows))
        mono = self.compare.font()
        mono.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "monospace"])
        for r, vals in enumerate(rows):
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == len(vals) - 1:
                    it.setFont(mono)
                table.setItem(r, c, it)
        self._check()

    def _update_text(self, *_):
        algos = self._selected()
        if not algos:
            self.text_out.setRowCount(0)
            return
        res = self.core.hash_text(self.text.toPlainText(), algos)
        names = dict(ALGOS)
        self._fill(self.text_out, [(names[k], res[k]) for k, _ in ALGOS if k in res])

    def _hash_files(self):
        files = self.files.files()
        algos = self._selected()
        if not files or not algos:
            return
        self.hash_btn.setEnabled(False)
        self.fbar.setRange(0, 0)
        self.fbar.show()
        self.fstatus.setText(f"Hashing {len(files)} file(s)…")
        job = Job(hash_job, files, "", algos=algos)
        job.signals.progress.connect(lambda d, t: (self.fbar.setRange(0, t), self.fbar.setValue(d)))
        job.signals.finished.connect(self._files_done)
        job.signals.failed.connect(lambda m: (self.fstatus.setText(m), self.hash_btn.setEnabled(True), self.fbar.hide()))
        self._job = job
        submit(job)

    def _files_done(self, rows, secs):
        names = dict(ALGOS)
        out = []
        for path, hashes, err in rows:
            if err:
                out.append((Path(path).name, "error", err))
                continue
            for k, _ in ALGOS:
                if k in hashes:
                    out.append((Path(path).name, names[k], hashes[k]))
        self._fill(self.file_out, out)
        self.fbar.hide()
        self.hash_btn.setEnabled(True)
        self.fstatus.setText(f"Done in {secs:.2f} s")

    def _check(self, *_):
        want = self.compare.text().strip().lower()
        hit = None
        for t in (self.text_out, self.file_out):
            for r in range(t.rowCount()):
                it = t.item(r, t.columnCount() - 1)
                if it is None:
                    continue
                match = bool(want) and it.text().lower() == want
                it.setBackground(QColor(theme.T["accent_soft"]) if match else QColor(0, 0, 0, 0))
                if match:
                    hit = t.item(r, t.columnCount() - 2).text()
        if not want:
            self.match.setText("")
            return
        self.match.setText(f"Match ({hit})" if hit else "No match")
        self.match.setProperty("role", "ok" if hit else "error")
        repolish(self.match)


class RedactPage(ToolFrame):
    def __init__(self, tool):
        super().__init__(tool)
        from ..engines import redact

        self.engine = redact
        find = Card("Security", "What to redact")
        fb = find.body(spacing=10)
        flow_holder = QWidget()
        opts = FlowLayout(flow_holder, spacing=16)
        fb.addWidget(flow_holder)
        self.kinds = {}
        for k in redact.PATTERNS:
            c = QCheckBox(k)
            c.setChecked(k != "URLs")
            c.toggled.connect(self.schedule)
            self.kinds[k] = c
            opts.addWidget(c)
        row = QHBoxLayout()
        self.terms = QLineEdit()
        self.terms.setPlaceholderText("Also redact these words or names, comma separated")
        self.terms.textChanged.connect(self.schedule)
        self.style_box = QComboBox()
        self.style_box.addItem("Black bars  █████", "block")
        self.style_box.addItem("Labels  [EMAIL]", "label")
        self.style_box.currentIndexChanged.connect(self.schedule)
        row.addWidget(self.terms, 1)
        row.addWidget(self.style_box)
        fb.addLayout(row)
        self.body.addWidget(find)
        sp = QSplitter(Qt.Horizontal)
        self.src = QPlainTextEdit()
        self.src.setPlaceholderText("Paste text to redact…")
        self.src.textChanged.connect(self.schedule)
        self.dst = QPlainTextEdit()
        self.dst.setReadOnly(True)
        sp.addWidget(self.src)
        sp.addWidget(self.dst)
        self.body.addWidget(sp, 1)
        bottom = QHBoxLayout()
        self.counts = label("", "muted")
        load = button("Open text file")
        save = button("Save as…")
        copy = button("Copy result", primary=True)
        load.clicked.connect(self._load)
        save.clicked.connect(self._save)
        copy.clicked.connect(lambda: (QGuiApplication.clipboard().setText(self.dst.toPlainText()), self.counts.setText("Copied")))
        bottom.addWidget(self.counts, 1)
        bottom.addWidget(load)
        bottom.addWidget(save)
        bottom.addWidget(copy)
        self.body.addLayout(bottom)
        self.timer = QTimer(self, singleShot=True, interval=120, timeout=self.update_out)

    def schedule(self, *_):
        self.timer.start()

    def update_out(self):
        kinds = [k for k, c in self.kinds.items() if c.isChecked()]
        terms = [t for t in self.terms.text().split(",") if t.strip()]
        out, counts = self.engine.redact(self.src.toPlainText(), kinds, terms, self.style_box.currentData())
        self.dst.setPlainText(out)
        total = sum(counts.values())
        self.counts.setText("Nothing found" if not total else f"{total} redacted: " + ", ".join(f"{v} {k.lower()}" for k, v in counts.items()))

    def _load(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open text file", str(Path.home()), "Text (*.txt *.md *.csv *.log *.json);;All files (*)")
        if f:
            self.src.setPlainText(Path(f).read_text(encoding="utf-8", errors="replace"))

    def _save(self):
        f, _ = QFileDialog.getSaveFileName(self, "Save redacted text", str(Path.home() / "redacted.txt"), "Text (*.txt)")
        if f:
            Path(f).write_text(self.dst.toPlainText(), encoding="utf-8")
            self.counts.setText(f"Saved {Path(f).name}")
