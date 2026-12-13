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


def test_single_file_list_offers_replace_not_clear(app, tmp_path):
    from PIL import Image

    from workbench.registry import IMG
    from workbench.ui.widgets import FileList

    img = tmp_path / "a.png"
    Image.new("RGB", (8, 8)).save(img)
    fl = FileList(IMG, multiple=False, noun="an image")
    fl.add([str(img)])
    assert fl.add_btn.text() == "Choose another" and not fl.clear_btn.isVisibleTo(fl)
    assert fl.holder.isVisibleTo(fl) and not fl.zone.isVisibleTo(fl)


def test_hash_page_shows_files_tab_when_files_arrive(window, tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    window.open_tool("sec-hash")
    page = window.pages.currentWidget()
    assert page.drop_target is page.files
    page.files.add([str(f)])
    assert page.files.isVisibleTo(page) and page.hash_btn.isEnabled()


def test_updates_status_line_appears_when_set(window):
    window.open_updates()
    page = window.pages.currentWidget()
    page.say("")
    assert not page.status.isVisibleTo(page)
    page.say("Checking GitHub…")
    assert page.status.isVisibleTo(page)


def wait_render(app, pane, timeout=10000):
    from PySide6.QtTest import QTest

    done = []
    pane.rendered.connect(lambda: done.append(1))
    waited = 0
    while not done and waited < timeout:
        QTest.qWait(20)
        waited += 20
    assert done, "preview did not render"


def test_preview_follows_files_and_options(app, window, tmp_path):
    from tests.test_engines import make_pdf

    pdf_path = make_pdf(tmp_path / "doc.pdf", pages=3)
    window.open_tool("pdf-rotate")
    page = window.pages.currentWidget()
    pane = page.preview
    assert pane is not None and pane.isVisibleTo(page)
    assert "Add a file" in pane.note.text()
    page.files.add([pdf_path])
    wait_render(app, pane)
    assert pane.shot.isVisibleTo(pane) and pane.page_label.text() == "1 / 3"
    pane.next.click()
    wait_render(app, pane)
    assert pane.page_label.text() == "2 / 3"
    pages_box = page.form.rows["pages"][1]
    pages_box.setText("1")
    wait_render(app, pane)
    assert "isn't in the selection" in pane.note.text()


def test_preview_moves_into_column_on_narrow_windows(app, window):
    window.open_tool("img-resize")
    page = window.pages.currentWidget()
    window.resize(1400, 800)
    app.processEvents()
    assert page.side_wide is True and page.preview.parent() is not page.column
    window.resize(900, 700)
    app.processEvents()
    assert page.side_wide is False and page.preview.parent() is page.column
    assert page.column_layout.indexOf(page.preview) == 1


def test_office_to_pdf_has_no_preview(window):
    window.open_tool("pdf-office")
    assert window.pages.currentWidget().preview is None


def overflowing(page):
    from PySide6.QtWidgets import QScrollArea, QWidget

    bad = []
    for w in page.findChildren(QWidget):
        if w.isVisible() and w.layout() is not None and w.layout().minimumSize().width() > w.width() + 1:
            bad.append(f"{type(w).__name__}#{w.objectName()} needs {w.layout().minimumSize().width()}, has {w.width()}")
    for s in page.findChildren(QScrollArea):
        if s.isVisible() and s.widget() is not None and s.widget().width() > s.viewport().width() + 1:
            bad.append(f"scroll content {s.widget().width()} wider than {s.viewport().width()}")
    return bad


@pytest.mark.parametrize("width", [900, 1180])
def test_every_tool_fits_without_clipping(app, window, tmp_path, width):
    from PIL import Image

    from tests.test_engines import make_pdf
    from workbench.registry import TOOLS

    pdf_path = make_pdf(tmp_path / "doc.pdf", pages=1)
    img = tmp_path / "pic.png"
    Image.new("RGB", (64, 48), "white").save(img)
    window.resize(width, 760)
    problems = {}
    for t in TOOLS:
        window.open_tool(t.id)
        page = window.pages.currentWidget()
        files = getattr(page, "files", None)
        if hasattr(files, "add"):
            files.add([pdf_path, str(img)])
        for _ in range(5):
            app.processEvents()
        bad = overflowing(page)
        if bad:
            problems[t.id] = bad
    assert not problems


def test_file_list_buttons_keep_their_text_next_to_preview(app, window, tmp_path):
    from tests.test_engines import make_pdf

    window.resize(1180, 760)
    window.open_tool("pdf-merge")
    page = window.pages.currentWidget()
    page.files.add([make_pdf(tmp_path / "a.pdf", pages=1), make_pdf(tmp_path / "b.pdf", pages=1)])
    QTest.qWait(50)
    assert page.side_wide
    for b in (page.files.sort_btn, page.files.add_btn, page.files.rm_btn, page.files.clear_btn):
        assert b.width() >= b.sizeHint().width()
    btn = page.runbox.btn
    assert btn.mapTo(page.scroll.viewport(), btn.rect().topRight()).x() < page.scroll.viewport().width()


def test_side_panel_footer_lines_up_with_nav(window):
    from workbench.app import NavButton

    assert isinstance(window.update_btn, NavButton) and isinstance(window.theme_btn, NavButton)
    assert window.update_btn.mapTo(window, window.update_btn.rect().topLeft()).x() == window.nav.mapTo(window, window.nav.rect().topLeft()).x()


def test_preview_file_picker_hidden_until_several_files(app, window, tmp_path):
    from tests.test_engines import make_pdf

    window.open_tool("pdf-rotate")
    pane = window.pages.currentWidget().preview
    assert not pane.pick.isVisibleTo(pane)
    pane.set_files([make_pdf(tmp_path / "a.pdf", pages=1), make_pdf(tmp_path / "b.pdf", pages=1)])
    assert pane.pick.isVisibleTo(pane)


def test_table_headers_align_left(window):
    window.open_tool("sec-hash")
    page = window.pages.currentWidget()
    assert page.text_out.horizontalHeader().defaultAlignment() & Qt.AlignLeft
    window.open_tool("img-exif")
    assert window.pages.currentWidget().table.horizontalHeader().defaultAlignment() & Qt.AlignLeft


def test_color_pick_button_keeps_its_caption(window):
    window.open_tool("color")
    picker = window.pages.currentWidget().picker
    picker.set("#123456")
    assert picker.text() == "Pick…" and picker.value() == "#123456"
    assert "monospace" not in picker.styleSheet()


def test_organize_commands_drop_labels_when_narrow(app, window):
    window.open_tool("pdf-organize")
    page = window.pages.currentWidget()
    window.resize(1400, 760)
    app.processEvents()
    assert page.rl.text() == "Rotate left"
    window.resize(900, 760)
    app.processEvents()
    assert page.rl.text() == "" and page.rl.toolTip() == "Rotate left (Ctrl+L)"
    assert page.dup.toolTip() == "Duplicate"
    window.resize(1400, 760)
    app.processEvents()
    assert page.rl.text() == "Rotate left" and page.rl.toolTip() == "Ctrl+L"


def test_qr_preview_moves_under_content_when_narrow(app, window):
    from PySide6.QtWidgets import QPlainTextEdit

    window.open_tool("qr")
    page = window.pages.currentWidget()
    window.resize(1400, 760)
    app.processEvents()
    assert page.side_wide
    window.resize(900, 760)
    app.processEvents()
    assert not page.side_wide and page.column_layout.indexOf(page.side) == 1
    assert page.forms.currentWidget().findChild(QPlainTextEdit).height() == 90
