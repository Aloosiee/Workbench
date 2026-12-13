import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from workbench.app import apply_theme

    apply_theme(a)
    return a


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    import workbench.app as A
    import workbench.ui.widgets as W

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    monkeypatch.setattr(W, "SETTINGS", settings)
    monkeypatch.setattr(A, "SETTINGS", settings)
    w = A.Window()
    w.resize(1200, 800)
    w.show()
    yield w
    w.close()


def nav_entries(w, kind=None):
    from workbench.app import KIND, VALUE

    out = []
    for i in range(w.nav.count()):
        it = w.nav.item(i)
        if kind is None or it.data(KIND) == kind:
            out.append((it.data(KIND), it.data(VALUE), it.text()))
    return out


def section_of(w, tool_id):
    from workbench.app import KIND, VALUE

    head = None
    for i in range(w.nav.count()):
        it = w.nav.item(i)
        if it.data(KIND) == "head":
            head = it.text()
        elif it.data(VALUE) == tool_id:
            return head
    return None


def test_pin_from_home_adds_to_side_panel(window):
    assert section_of(window, "pdf-merge") is None
    row = window.home.rows["pdf-merge"]
    QTest.mouseClick(row.pin, Qt.LeftButton)
    assert section_of(window, "pdf-merge") == "Pinned"
    assert row.pinned and row.pin.isVisibleTo(row)
    QTest.mouseClick(row.pin, Qt.LeftButton)
    assert section_of(window, "pdf-merge") is None
    assert ("hint", None, "Pin tools from the list") in nav_entries(window, "hint")


def test_recent_lists_unpinned_tools_and_highlights_current(window):
    window.open_tool("img-crop")
    window.open_tool("pdf-rotate")
    assert section_of(window, "pdf-rotate") == "Recent"
    assert window.nav.currentItem().data(Qt.UserRole + 1) == "pdf-rotate"
    window.home.rows["pdf-rotate"].pin_toggled.emit("pdf-rotate", True)
    assert section_of(window, "pdf-rotate") == "Pinned"
    recent = [v for k, v, _ in nav_entries(window, "tool") if section_of(window, v) == "Recent"]
    assert "pdf-rotate" not in recent and "img-crop" in recent


def test_nav_and_breadcrumb_switch_pages(window):
    from workbench.app import VALUE

    page = None
    for i in range(window.nav.count()):
        if window.nav.item(i).data(VALUE) == "Images":
            window.nav.setCurrentRow(i)
    assert window.pages.currentWidget() is window.home and window.home.title.text() == "Images"
    assert set(window.home.rows) == {"img-compress", "img-convert", "img-resize", "img-crop", "img-rotate", "img-social", "img-batch", "img-strip", "img-exif"}
    window.home.rows["img-resize"].clicked.emit("img-resize")
    page = window.pages.currentWidget()
    assert page.tool.id == "img-resize"
    QTest.mouseClick(page.crumb, Qt.LeftButton)
    assert window.pages.currentWidget() is window.home and window.home.category == "Images"


def test_search_shows_results_and_enter_opens_first(window):
    QTest.keyClicks(window.search, "merge")
    assert window.home.title.text() == "Search results" and "pdf-merge" in window.home.rows
    QTest.keyClick(window.search, Qt.Key_Return)
    assert window.pages.currentWidget().tool.id == "pdf-merge"
    assert window.search.text() == ""


def test_theme_switch_keeps_pages_working(window):
    window.open_tool("pdf-compress")
    for _ in range(3):
        window._cycle_theme()
    assert window.theme_btn.text().startswith("Theme: ")
    assert window.pages.currentWidget().tool.id == "pdf-compress"
