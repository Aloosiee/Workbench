from __future__ import annotations

import sys
import time

T0 = time.perf_counter()

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QScrollArea,
    QStackedWidget, QVBoxLayout, QWidget,
)

from . import __version__
from .registry import ACCENTS, BY_ID, CATEGORIES, TOOLS, search
from .ui import theme
from .ui.widgets import SETTINGS, FlowLayout, button, label, section


class Card(QFrame):
    clicked = Signal(str)

    def __init__(self, tool):
        super().__init__()
        self.tool = tool
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(210)
        self.setFixedHeight(80)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(f"background: {ACCENTS[tool.category]}; border-radius: 4px;")
        title = QLabel(tool.name)
        title.setObjectName("CardTitle")
        top.addWidget(dot)
        top.addWidget(title, 1)
        blurb = QLabel(tool.blurb)
        blurb.setObjectName("CardBlurb")
        blurb.setWordWrap(True)
        blurb.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        v.addLayout(top)
        v.addWidget(blurb, 1)
        self.setToolTip(tool.blurb)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.tool.id)


class Home(QWidget):
    open_tool = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        self.category = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 16, 0)
        outer.setSpacing(14)
        head = QHBoxLayout()
        self.title = label("All tools", "title")
        head.addWidget(self.title)
        head.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Search tools   (Ctrl+K)")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(340)
        self.search.textChanged.connect(lambda _: self.render())
        self.search.returnPressed.connect(self._open_first)
        head.addWidget(self.search)
        head.addSpacing(12)
        outer.addLayout(head)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)
        self.render()

    def set_category(self, cat):
        self.category = cat
        self.title.setText(cat or "All tools")
        self.render()

    def _open_first(self):
        hits = self._matches()
        if hits:
            self.open_tool.emit(hits[0].id)

    def _matches(self):
        q = self.search.text()
        tools = search(q)
        if self.category and not q.strip():
            tools = [t for t in tools if t.category == self.category]
        return tools

    def _grid(self, tools):
        w = QWidget()
        flow = FlowLayout(w, spacing=12, min_item_width=210)
        for t in tools:
            c = Card(t)
            c.clicked.connect(self.open_tool)
            flow.addWidget(c)
        return w

    def render(self):
        content = QWidget()
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 4, 12, 28)
        v.setSpacing(10)
        q = self.search.text().strip()
        tools = self._matches()
        if q:
            v.addWidget(section(f"{len(tools)} result{'s' if len(tools) != 1 else ''}"))
            if tools:
                v.addWidget(self._grid(tools))
            else:
                v.addWidget(label("No tools match that search.", "muted"))
        else:
            recent = [BY_ID[i] for i in (SETTINGS.value("recent", []) or []) if i in BY_ID]
            if recent and not self.category:
                v.addWidget(section("Recent"))
                v.addWidget(self._grid(recent[:4]))
                v.addSpacing(10)
            for cat in CATEGORIES:
                group = [t for t in tools if t.category == cat]
                if not group:
                    continue
                if not self.category:
                    v.addWidget(section(cat))
                v.addWidget(self._grid(group))
                v.addSpacing(10)
        v.addStretch(1)
        self.scroll.setWidget(content)


def _dot_icon(color):
    pm = QPixmap(QSize(20, 20))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(6, 6, 8, 8)
    p.end()
    return QIcon(pm)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Workbench")
        self.resize(1180, 760)
        self.setMinimumSize(900, 600)
        root = QWidget()
        root.setObjectName("Root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(208)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 18, 12, 14)
        sv.setSpacing(2)
        brand = QLabel("Workbench")
        brand.setObjectName("Brand")
        sub = QLabel("Local file tools. Nothing leaves your PC.")
        sub.setObjectName("BrandSub")
        sub.setWordWrap(True)
        sv.addWidget(brand)
        sv.addWidget(sub)
        sv.addSpacing(16)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        self.nav.setIconSize(QSize(20, 20))
        all_item = QListWidgetItem(_dot_icon(theme.T["muted"]), f"All tools")
        all_item.setData(Qt.UserRole, None)
        self.nav.addItem(all_item)
        for cat in CATEGORIES:
            n = sum(1 for t in TOOLS if t.category == cat)
            it = QListWidgetItem(_dot_icon(ACCENTS[cat]), f"{cat}")
            it.setData(Qt.UserRole, cat)
            it.setToolTip(f"{n} tools")
            self.nav.addItem(it)
        self.nav.setCurrentRow(0)
        self.nav.currentItemChanged.connect(self._nav)
        sv.addWidget(self.nav, 1)
        self.update_btn = button("Updates", flat=True)
        self.update_btn.clicked.connect(self.open_updates)
        sv.addWidget(self.update_btn, 0, Qt.AlignLeft)
        self.theme_btn = button("", flat=True)
        self.theme_btn.clicked.connect(self._cycle_theme)
        sv.addWidget(self.theme_btn, 0, Qt.AlignLeft)
        core = label("", "help")
        core.setObjectName("CoreInfo")
        self.core_label = core
        sv.addWidget(core)
        h.addWidget(side)

        self.pages = QStackedWidget()
        self.pages.setObjectName("Pages")
        self.home = Home()
        self.home.open_tool.connect(self.open_tool)
        self.pages.addWidget(self.home)
        h.addWidget(self.pages, 1)
        self.setCentralWidget(root)

        self.cache = {}
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.focus_search)
        QShortcut(QKeySequence("Escape"), self, activated=self.go_home)
        QShortcut(QKeySequence("Ctrl+W"), self, activated=self.go_home)
        self._update_theme_btn()
        self.update_note = None
        prev = SETTINGS.value("updated_from", "")
        if prev:
            SETTINGS.remove("updated_from")
            if prev != __version__:
                self.update_note = (f"Updated from {prev} to {__version__}.", "ok")
                self._badge(f"Updated to {__version__}", accent=False)
            else:
                self.update_note = ("The last update didn't finish, so you're still on the same version. Try again below.", "error")

    def _badge(self, text, accent=True):
        self.update_btn.setText(text)
        if accent:
            self.update_btn.setStyleSheet(f"QPushButton {{ color: {theme.T['accent']}; font-weight: 600; }}")
        else:
            self.update_btn.setStyleSheet("")

    def busy(self):
        from .ui.tool_page import ToolPage

        return any(isinstance(p, ToolPage) and p.runbox.running for p in self.cache.values())

    def updates_page(self):
        page = self.cache.get("updates")
        if page is None:
            from .ui.updates_page import UpdatesPage

            page = UpdatesPage(busy_check=self.busy)
            page.back.connect(self.go_home)
            page.available.connect(lambda rel: self._badge(f"Update available: {rel.version}"))
            if self.update_note:
                page.say(*self.update_note)
            self.cache["updates"] = page
            self.pages.addWidget(page)
        return page

    def open_updates(self):
        page = self.updates_page()
        if self.pages.currentWidget() is self.home:
            self._home_cat = self.home.category
        self.pages.setCurrentWidget(page)

    def auto_check(self):
        from . import updater

        if not SETTINGS.value("auto_update_check", True, type=bool) or updater.self_update_blocker():
            return
        last = float(SETTINGS.value("last_update_check", 0) or 0)
        if time.time() - last < updater.CHECK_INTERVAL:
            return
        page = self.updates_page()

        def done(rel):
            SETTINGS.setValue("last_update_check", time.time())
            if rel is not None:
                page.show_release(rel)
                self._badge(f"Update available: {rel.version}")

        from .jobs import call

        call(updater.check, on_done=done, on_error=lambda e: None)

    def focus_search(self):
        self.go_home()
        self.home.search.setFocus()
        self.home.search.selectAll()

    def _nav(self, item, _prev):
        if item is None:
            return
        self.home.search.clear()
        self.home.set_category(item.data(Qt.UserRole))
        self.pages.setCurrentWidget(self.home)

    def go_home(self):
        if self.pages.currentWidget() is not self.home:
            self.pages.setCurrentWidget(self.home)
            cat = getattr(self, "_home_cat", None)
            self.nav.blockSignals(True)
            for i in range(self.nav.count()):
                if self.nav.item(i).data(Qt.UserRole) == cat:
                    self.nav.setCurrentRow(i)
            self.nav.blockSignals(False)
            self.home.set_category(cat)

    def open_tool(self, tool_id):
        tool = BY_ID[tool_id]
        page = self.cache.get(tool_id)
        if page is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                if tool.page:
                    from .jobs import resolve

                    page = resolve(tool.page)(tool)
                else:
                    from .ui.tool_page import ToolPage

                    page = ToolPage(tool)
            finally:
                QApplication.restoreOverrideCursor()
            page.back.connect(self.go_home)
            self.cache[tool_id] = page
            self.pages.addWidget(page)
        if self.pages.currentWidget() is self.home:
            self._home_cat = self.home.category
        self.pages.setCurrentWidget(page)
        page.activated()
        self.nav.blockSignals(True)
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == tool.category:
                self.nav.setCurrentRow(i)
        self.nav.blockSignals(False)
        recent = [i for i in (SETTINGS.value("recent", []) or []) if i != tool_id]
        SETTINGS.setValue("recent", [tool_id] + recent[:7])

    def _cycle_theme(self):
        order = ["system", "light", "dark"]
        cur = SETTINGS.value("theme", "system")
        nxt = order[(order.index(cur) + 1) % 3 if cur in order else 0]
        SETTINGS.setValue("theme", nxt)
        apply_theme(QApplication.instance())
        self._update_theme_btn()
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) is None:
                self.nav.item(i).setIcon(_dot_icon(theme.T["muted"]))
        self.home.render()

    def _update_theme_btn(self):
        self.theme_btn.setText(f"Theme: {SETTINGS.value('theme', 'system').capitalize()}")

    def prewarm(self):
        from .jobs import call

        def load():
            import wb_core

            import pymupdf

            return wb_core.threads()

        call(load, on_done=lambda n: self.core_label.setText(f"v{__version__}  ·  Rust core on {n} threads"),
             on_error=lambda e: self.core_label.setText("Rust core missing: run build.ps1"))


def apply_theme(app):
    mode = SETTINGS.value("theme", "system")
    theme.apply(app, None if mode == "system" else mode == "dark")


def _report(text):
    if sys.stdout is not None:
        print(text, flush=True)
        return
    import tempfile
    from pathlib import Path

    Path(tempfile.gettempdir(), "workbench-report.txt").write_text(text + "\n", encoding="utf-8")


def self_test():
    from .jobs import resolve

    import pikepdf
    import pymupdf
    import wb_core

    from .engines import media

    problems = []
    for t in TOOLS:
        try:
            resolve(t.page or t.spec.run)
        except Exception as e:
            problems.append(f"{t.id}: {e}")
    import subprocess
    import tempfile
    from pathlib import Path

    from .engines import images, pdf
    from .engines.common import Ctx

    checks = []

    def check(name, fn):
        try:
            fn()
            checks.append(f"  ok    {name}")
        except Exception as e:
            problems.append(f"{name}: {type(e).__name__}: {e}")
            checks.append(f"  FAIL  {name}")

    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        ctx = Ctx()

        def pdfs():
            for n in ("a", "b"):
                d = pymupdf.open()
                d.new_page().insert_text((72, 72), f"page {n}")
                d.save(t / f"{n}.pdf")
            [m] = pdf.merge([str(t / "a.pdf"), str(t / "b.pdf")], t, ctx)
            assert pdf.page_count(m) == 2
            [p] = pdf.protect([m], t, ctx, password="x")
            [u] = pdf.unlock([p], t, ctx, password="x")
            assert pdf.page_count(u) == 2

        def imgs():
            (t / "q.png").write_bytes(wb_core.qr_png("https://example.com"))
            [w] = images.convert([str(t / "q.png")], t, ctx, format="webp", quality=80)
            [j] = images.convert([str(t / "q.png")], t, ctx, format="jpg", quality=80)
            images.strip([j], t, ctx)
            assert wb_core.hash_files([w], ["sha256", "blake3"])[0][1]

        def ff():
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            r = subprocess.run([media.ffmpeg_path(), "-hide_banner", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=5", "-t", "1", "-y", str(t / "c.mp4")], capture_output=True, creationflags=flags)
            assert r.returncode == 0, r.stderr[-200:]
            assert media.probe(str(t / "c.mp4"))["width"] == 64

        def isolated():
            from .worker import run_isolated

            res = run_isolated("workbench.engines.pdf_compress:analyze", ([str(t / "a.pdf")], ""))
            assert res[0] == "done", res
            res = run_isolated("workbench.engines.pdf:merge", ([str(t / "a.pdf"), str(t / "b.pdf")], str(t)))
            assert res[0] == "done" and pdf.page_count(res[1][0]) == 2, res

        check("PDF merge, protect, unlock", pdfs)
        check("Worker process for PDF jobs", isolated)
        check("Rust image pipeline, QR, metadata, hashing", imgs)
        check("ffmpeg encode and probe", ff)

    lines = [
        f"wb_core {wb_core.__version__} ({wb_core.threads()} threads), pymupdf {pymupdf.__version__}, pikepdf {pikepdf.__version__}",
        f"ffmpeg: {media.ffmpeg_path()}",
        f"{len(TOOLS)} tools",
        *checks,
        f"{len(problems)} problems",
    ] + ["  " + p for p in problems]
    _report("\n".join(lines))
    return 1 if problems else 0


def check_update_cli():
    from . import updater

    try:
        rel = updater.check()
    except updater.UpdateError as e:
        _report(f"Update check failed: {e}")
        return 1
    _report(f"Installed {__version__}. " + (f"Version {rel.version} is available: {rel.url}" if rel else "No newer version."))
    return 0


def main():
    import multiprocessing

    multiprocessing.freeze_support()
    if "--self-test" in sys.argv:
        return self_test()
    if "--check-update" in sys.argv:
        return check_update_cli()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Workbench")
    app.setOrganizationName("Workbench")
    apply_theme(app)
    from pathlib import Path

    app.setWindowIcon(QIcon(str(Path(__file__).parent / "ui" / "assets" / "icon.png")))
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Workbench.Workbench")
        except Exception:
            pass
    w = Window()
    w.show()
    QTimer.singleShot(250, w.prewarm)
    QTimer.singleShot(2500, w.auto_check)
    if "--startup-time" in sys.argv:
        QTimer.singleShot(0, lambda: (_report(f"window shown in {(time.perf_counter() - T0) * 1000:.0f} ms"), app.quit()))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
