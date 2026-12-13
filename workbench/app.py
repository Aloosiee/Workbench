from __future__ import annotations

import sys
import time

T0 = time.perf_counter()

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QPushButton, QScrollArea, QStackedWidget, QStyle, QStyledItemDelegate, QStyleOptionButton, QStylePainter, QToolButton, QVBoxLayout,
    QWidget,
)

from . import __version__
from .registry import BY_ID, CATEGORIES, TOOLS, search
from .ui import theme
from .ui.icons import icon, pixmap
from .ui.widgets import SETTINGS, FlowLayout, category_label, label, refresh_icons, section

RECENT_SHOWN = 3
KIND, VALUE = Qt.UserRole, Qt.UserRole + 1


def pinned_ids():
    return [i for i in (SETTINGS.value("pinned", []) or []) if i in BY_ID]


def recent_ids():
    pins = set(pinned_ids())
    return [i for i in (SETTINGS.value("recent", []) or []) if i in BY_ID and i not in pins][:RECENT_SHOWN]


def set_pinned(tool_id, on):
    pins = [i for i in pinned_ids() if i != tool_id]
    if on:
        pins.append(tool_id)
    SETTINGS.setValue("pinned", pins)


class ToolRow(QFrame):
    clicked = Signal(str)
    pin_toggled = Signal(str, bool)

    def __init__(self, tool, pinned):
        super().__init__()
        self.tool = tool
        self.pinned = pinned
        self.setObjectName("ToolRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40)
        self.setToolTip(tool.blurb)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 0, 4, 0)
        h.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(pixmap(tool.category, theme.T["muted"], 16))
        ic.setFixedSize(16, 16)
        h.addWidget(ic)
        h.addWidget(QLabel(tool.name), 1)
        self.pin = QToolButton()
        self.pin.setObjectName("Pin")
        self.pin.setFixedSize(32, 32)
        self.pin.setCursor(Qt.PointingHandCursor)
        self.pin.clicked.connect(lambda: self.pin_toggled.emit(tool.id, not self.pinned))
        h.addWidget(self.pin)
        self.set_pinned(pinned)

    def set_pinned(self, on):
        self.pinned = on
        color = theme.T["accent"] if on else theme.T["muted"]
        self.pin.setIcon(icon("pin", color, 14, filled=on))
        self.pin.setToolTip(f"Unpin {self.tool.name}" if on else f"Pin {self.tool.name} to the side panel")
        self.pin.setAccessibleName(self.pin.toolTip())
        self.pin.setVisible(on or self.underMouse())

    def enterEvent(self, e):
        self.pin.setVisible(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.pin.setVisible(self.pinned)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.tool.id)


class Home(QWidget):
    open_tool = Signal(str)
    pins_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("Page")
        self.category = None
        self.query = ""
        self.rows = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 28, 36, 0)
        outer.setSpacing(16)
        self.title = label("All tools", "title")
        outer.addWidget(self.title)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("PageScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll, 1)
        self.render()

    def set_category(self, cat):
        self.category = cat
        self.render()

    def set_query(self, q):
        self.query = q.strip()
        self.render()

    def matches(self):
        tools = search(self.query)
        if self.category and not self.query:
            tools = [t for t in tools if t.category == self.category]
        return tools

    def _grid(self, tools, pins):
        w = QWidget()
        flow = FlowLayout(w, spacing=4, min_item_width=230)
        for t in tools:
            row = ToolRow(t, t.id in pins)
            row.clicked.connect(self.open_tool)
            row.pin_toggled.connect(self._pin)
            self.rows[t.id] = row
            flow.addWidget(row)
        return w

    def _pin(self, tool_id, on):
        set_pinned(tool_id, on)
        self.sync_pins()
        self.pins_changed.emit()

    def sync_pins(self):
        pins = set(pinned_ids())
        for tid, row in self.rows.items():
            row.set_pinned(tid in pins)

    def render(self):
        self.rows = {}
        pins = set(pinned_ids())
        content = QWidget()
        content.setObjectName("PageBody")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 0, 12, 28)
        v.setSpacing(6)
        tools = self.matches()
        if self.query:
            self.title.setText("Search results")
            if tools:
                v.addWidget(self._grid(tools, pins))
            else:
                v.addWidget(label(f"No tools match “{self.query}”.", "muted"))
        elif self.category:
            self.title.setText(category_label(self.category))
            v.addWidget(self._grid(tools, pins))
        else:
            self.title.setText("All tools")
            for cat in CATEGORIES:
                group = [t for t in tools if t.category == cat]
                if group:
                    v.addWidget(section(category_label(cat)))
                    v.addWidget(self._grid(group, pins))
                    v.addSpacing(18)
        v.addStretch(1)
        self.scroll.setWidget(content)


class NavButton(QPushButton):
    ICON_X = 12
    TEXT_X = 42

    def paintEvent(self, e):
        p = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.text = ""
        opt.icon = QIcon()
        p.drawControl(QStyle.CE_PushButton, opt)
        r = self.rect().adjusted(4, 0, -4, 0)
        if not self.icon().isNull():
            p.drawPixmap(QRect(r.left() + self.ICON_X, r.center().y() - 8, 16, 16), self.icon().pixmap(16, 16))
        p.setPen(self.palette().color(QPalette.ButtonText))
        text = p.fontMetrics().elidedText(self.text(), Qt.ElideRight, r.width() - self.TEXT_X - 8)
        p.drawText(QRect(r.left() + self.TEXT_X, r.top(), r.width() - self.TEXT_X, r.height()), Qt.AlignLeft | Qt.AlignVCenter, text)


class NavDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        kind = index.data(KIND)
        if kind == "head":
            return QSize(option.rect.width(), 34)
        if kind == "hint":
            return QSize(option.rect.width(), 26)
        return QSize(option.rect.width(), 36)

    def paint(self, p, option, index):
        kind = index.data(KIND)
        T = theme.T
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = option.rect.adjusted(4, 1, -4, -1)
        f = QFont(option.font)
        if kind == "head":
            f.setPixelSize(12)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor(T["muted"]))
            p.drawText(QRect(r.left() + NavButton.ICON_X, r.top(), r.width() - NavButton.ICON_X, r.height() - 3), Qt.AlignLeft | Qt.AlignBottom, index.data(Qt.DisplayRole))
            p.restore()
            return
        if kind == "hint":
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor(T["muted"]))
            p.drawText(QRect(r.left() + NavButton.TEXT_X, r.top(), r.width() - NavButton.TEXT_X, r.height()), Qt.AlignLeft | Qt.AlignVCenter, index.data(Qt.DisplayRole))
            p.restore()
            return
        selected = bool(option.state & QStyle.State_Selected)
        if selected or option.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["selected"] if selected else T["hover"]))
            p.drawRoundedRect(r, 4, 4)
        if selected:
            p.setBrush(QColor(T["accent"]))
            p.drawRoundedRect(QRect(r.left(), r.center().y() - 8, 3, 16), 1.5, 1.5)
        name = index.data(Qt.DecorationRole)
        if name:
            p.drawPixmap(QRect(r.left() + NavButton.ICON_X, r.center().y() - 8, 16, 16), pixmap(name, T["text"], 16))
        p.setFont(f)
        p.setPen(QColor(T["text"]))
        text = p.fontMetrics().elidedText(index.data(Qt.DisplayRole), Qt.ElideRight, r.width() - 52)
        p.drawText(QRect(r.left() + NavButton.TEXT_X, r.top(), r.width() - 48, r.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
        p.restore()


class Nav(QListWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("Nav")
        self.setItemDelegate(NavDelegate(self))
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.TabFocus)

    def add(self, kind, text, value=None, icon_name=None):
        it = QListWidgetItem(text)
        it.setData(KIND, kind)
        it.setData(VALUE, value)
        it.setData(Qt.DecorationRole, None)
        if icon_name:
            it.setData(Qt.DecorationRole, icon_name)
            it.setData(Qt.AccessibleTextRole, text)
        if kind in ("head", "hint"):
            it.setFlags(Qt.NoItemFlags)
        self.addItem(it)
        return it

    def select(self, kind, value):
        self.blockSignals(True)
        self.clearSelection()
        self.setCurrentItem(None)
        for i in range(self.count()):
            it = self.item(i)
            if it.data(KIND) == kind and it.data(VALUE) == value:
                self.setCurrentItem(it)
                break
        self.blockSignals(False)
        self.viewport().update()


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
        side.setFixedWidth(272)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(4, 10, 4, 10)
        sv.setSpacing(2)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Search tools")
        self.search.setToolTip("Search tools (Ctrl+K)")
        self.search.setClearButtonEnabled(True)
        self.search_icon = self.search.addAction(icon("search", theme.T["muted"]), QLineEdit.TrailingPosition)
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self._open_first)
        sw = QHBoxLayout()
        sw.setContentsMargins(8, 0, 8, 8)
        sw.addWidget(self.search)
        sv.addLayout(sw)
        self.nav = Nav()
        self.nav.currentItemChanged.connect(self._nav)
        sv.addWidget(self.nav, 1)
        self.update_btn = self._foot_button("Updates", "update")
        self.update_btn.clicked.connect(self.open_updates)
        sv.addWidget(self.update_btn)
        self.theme_btn = self._foot_button("", "theme")
        self.theme_btn.clicked.connect(self._cycle_theme)
        sv.addWidget(self.theme_btn)
        core = label("", "help")
        core.setObjectName("CoreInfo")
        self.core_label = core
        sv.addSpacing(4)
        sv.addWidget(core)
        h.addWidget(side)

        layer = QWidget()
        layer.setObjectName("Layer")
        layer.setAttribute(Qt.WA_StyledBackground, True)
        lv = QVBoxLayout(layer)
        lv.setContentsMargins(1, 1, 0, 0)
        self.pages = QStackedWidget()
        self.pages.setObjectName("Pages")
        lv.addWidget(self.pages)
        self.home = Home()
        self.home.setFocusPolicy(Qt.ClickFocus)
        self.home.open_tool.connect(self.open_tool)
        self.home.pins_changed.connect(self.rebuild_nav)
        self.pages.addWidget(self.home)
        h.addWidget(layer, 1)
        self.setCentralWidget(root)

        self.cache = {}
        self.current = ("home", None)
        self._home_cat = None
        self.rebuild_nav()
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.focus_search)
        QShortcut(QKeySequence("Escape"), self, activated=self._escape)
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

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_shown", False):
            self._shown = True
            self.home.setFocus()

    def _foot_button(self, text, icon_name):
        b = NavButton(text)
        b.setObjectName("NavFoot")
        b.setProperty("flat", True)
        b.setProperty("navicon", icon_name)
        b.setCursor(Qt.PointingHandCursor)
        b.setIcon(icon(icon_name, theme.T["text"]))
        b.setIconSize(QSize(16, 16))
        return b

    def rebuild_nav(self):
        nav = self.nav
        nav.blockSignals(True)
        nav.clear()
        nav.add("home", "Home", None, "home")
        nav.add("head", "Pinned")
        pins = pinned_ids()
        for tid in pins:
            nav.add("tool", BY_ID[tid].name, tid, BY_ID[tid].category)
        if not pins:
            nav.add("hint", "Pin tools from the list")
        recent = recent_ids()
        if recent:
            nav.add("head", "Recent")
            for tid in recent:
                nav.add("tool", BY_ID[tid].name, tid, BY_ID[tid].category)
        nav.add("head", "Tools")
        for cat in CATEGORIES:
            n = sum(1 for t in TOOLS if t.category == cat)
            it = nav.add("cat", category_label(cat), cat, cat)
            it.setToolTip(f"{n} tool{'s' if n != 1 else ''}")
        nav.blockSignals(False)
        nav.select(*self.current)

    def _badge(self, text, accent=True):
        self.update_btn.setText(text)
        if accent:
            self.update_btn.setStyleSheet(f"QPushButton {{ color: {theme.T['accent']}; font-weight: 600; }}")
        else:
            self.update_btn.setStyleSheet("")

    def busy(self):
        from .ui.tool_page import ToolPage

        return any(isinstance(p, ToolPage) and p.runbox.running for p in self.cache.values())

    def _connect_page(self, page):
        page.back.connect(self.go_home)
        page.category.connect(self.show_category)

    def updates_page(self):
        page = self.cache.get("updates")
        if page is None:
            from .ui.updates_page import UpdatesPage

            page = UpdatesPage(busy_check=self.busy)
            self._connect_page(page)
            page.available.connect(lambda rel: self._badge(f"Update available: {rel.version}"))
            if self.update_note:
                page.say(*self.update_note)
            self.cache["updates"] = page
            self.pages.addWidget(page)
        return page

    def open_updates(self):
        page = self.updates_page()
        self._show(page, ("updates", None))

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

    def _show(self, page, current):
        if self.pages.currentWidget() is self.home:
            self._home_cat = self.home.category
        self.pages.setCurrentWidget(page)
        self.current = current
        self.nav.select(*current)

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def _search_changed(self, text):
        self.home.set_query(text)
        if text.strip():
            self.home.category = None
            self.pages.setCurrentWidget(self.home)
            self.current = ("search", None)
            self.nav.select(*self.current)
        elif self.pages.currentWidget() is self.home:
            self.show_category(self.home.category)

    def _open_first(self):
        hits = self.home.matches()
        if self.search.text().strip() and hits:
            self.open_tool(hits[0].id)

    def _escape(self):
        if self.search.hasFocus() and self.search.text():
            self.search.clear()
            return
        self.go_home()

    def _nav(self, item, _prev):
        if item is None:
            return
        kind, value = item.data(KIND), item.data(VALUE)
        if kind == "tool":
            self.open_tool(value)
        elif kind == "cat":
            self.show_category(value)
        elif kind == "home":
            self.show_category(None)

    def show_category(self, cat):
        if self.search.text():
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.home.query = ""
        self.home.set_category(cat)
        self.pages.setCurrentWidget(self.home)
        self._home_cat = cat
        self.current = ("cat", cat) if cat else ("home", None)
        self.nav.select(*self.current)

    def go_home(self):
        if self.pages.currentWidget() is not self.home:
            self.show_category(self._home_cat)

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
            self._connect_page(page)
            self.cache[tool_id] = page
            self.pages.addWidget(page)
        if self.search.text():
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.home.set_query("")
        recent = [i for i in (SETTINGS.value("recent", []) or []) if i != tool_id]
        SETTINGS.setValue("recent", [tool_id] + recent[:7])
        self._show(page, ("tool", tool_id))
        self.rebuild_nav()
        page.activated()

    def _cycle_theme(self):
        order = ["system", "light", "dark"]
        cur = SETTINGS.value("theme", "system")
        nxt = order[(order.index(cur) + 1) % 3 if cur in order else 0]
        SETTINGS.setValue("theme", nxt)
        apply_theme(QApplication.instance())
        self._update_theme_btn()
        self.search_icon.setIcon(icon("search", theme.T["muted"]))
        for b in (self.update_btn, self.theme_btn):
            b.setIcon(icon(b.property("navicon"), theme.T["text"]))
        refresh_icons(self)
        self.home.render()
        self.nav.viewport().update()

    def _update_theme_btn(self):
        self.theme_btn.setText(f"Theme: {SETTINGS.value('theme', 'system').capitalize()}")

    def prewarm(self):
        from .jobs import call

        def load():
            import wb_core

            import pymupdf

            return wb_core.threads()

        call(load, on_done=lambda n: self.core_label.setText(f"Version {__version__}  ·  Rust core on {n} threads"),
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
