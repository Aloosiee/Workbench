import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QLocale, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tests.test_compress import make_scanned, make_text


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from workbench.app import apply_theme

    apply_theme(a)
    return a


def wait(cond, limit=120):
    loop = QEventLoop()
    t0 = time.time()
    chk = QTimer()
    chk.timeout.connect(lambda: (cond() or time.time() - t0 > limit) and loop.quit())
    chk.start(30)
    loop.exec()
    chk.stop()
    return cond()


def make_page(tmp_path):
    from workbench.registry import BY_ID
    from workbench.tools.compress_tool import CompressPage

    page = CompressPage(BY_ID["pdf-compress"])
    page.resize(1100, 760)
    page.show()
    page.out._custom = str(tmp_path / "out")
    page.out.combo.setCurrentIndex(1)
    return page


def type_into(box, text):
    box.setFocus()
    box.selectAll()
    QTest.keyClick(box, Qt.Key_Backspace)
    QTest.keyClicks(box, text)


def test_controls_work_before_analysis_finishes(app, tmp_path):
    page = make_page(tmp_path)
    assert not page.runbox.btn.isEnabled()
    assert "Add a PDF" in page.runbox.status.text()
    p = make_scanned(tmp_path / "s.pdf", 3)
    page.files.add([p])
    assert page.t_row.isVisibleTo(page) and page.box.isVisibleTo(page)
    assert page.runbox.btn.isEnabled()
    assert page.box.text() and float(page.box.text()) > 0
    type_into(page.box, "0.4")
    assert abs(page._target_bytes() - 0.4 * 1048576) < 1
    v1 = page.slider.value()
    type_into(page.box, "1.2")
    assert page.slider.value() > v1
    page.slider.setValue(100)
    assert page.box.text() and page.runbox.btn.isEnabled()
    type_into(page.box, "")
    assert not page.runbox.btn.isEnabled()
    assert "Enter a target size" in page.runbox.status.text()
    type_into(page.box, "1,5")
    assert page.box.text() == "1,5" and abs(page._box_value() - 1.5) < 1e-9
    assert page.runbox.btn.isEnabled() and page.runbox.status.text() == ""
    type_into(page.box, "abc")
    assert page.box.text() == "" and not page.runbox.btn.isEnabled()
    assert wait(lambda: page.analysis is not None)
    assert "Enter a size" in page.t_estimate.text()
    type_into(page.box, "0.6")
    assert "Expected about" in page.t_estimate.text() or "can't get that small" in page.t_estimate.text()
    assert page.runbox.btn.isEnabled()


def test_compress_now_without_waiting_and_hits_target(app, tmp_path):
    page = make_page(tmp_path)
    p = make_scanned(tmp_path / "s.pdf", 3)
    size = os.path.getsize(p)
    page.files.add([p])
    target_mb = size * 0.3 / 1048576
    type_into(page.box, f"{target_mb:.2f}")
    QTest.mouseClick(page.runbox.btn, Qt.LeftButton)
    assert page.runbox.running
    assert wait(lambda: page.job is None, 180)
    assert "Done" in page.runbox.status.text(), page.runbox.status.text()
    out = page.results.outputs[0]
    assert os.path.getsize(out) <= target_mb * 1048576 * 1.03


def test_estimate_after_analysis_and_slider_drag(app, tmp_path):
    page = make_page(tmp_path)
    p = make_scanned(tmp_path / "s.pdf", 3)
    page.files.add([p])
    assert wait(lambda: page.analysis is not None)
    assert "From about" in page.t_range.text()
    before = page.box.text()
    QTest.keyClick(page.slider, Qt.Key_PageDown)
    assert page.box.text() != before
    est = page.t_estimate.text()
    assert "Expected about" in est
    type_into(page.box, "0.001")
    assert "can't get that small" in page.t_estimate.text() and page.runbox.btn.isEnabled()
    type_into(page.box, "9999")
    assert "not smaller" in page.t_estimate.text() and page.runbox.btn.isEnabled()


def test_text_pdf_and_several_files(app, tmp_path):
    page = make_page(tmp_path)
    t = make_text(tmp_path / "t.pdf")
    page.files.add([t])
    assert wait(lambda: page.analysis is not None)
    assert "clean the file up" in page.t_estimate.text()
    assert page.runbox.btn.isEnabled()
    page.files.add([make_scanned(tmp_path / "s.pdf", 2)])
    assert page.unit.text() == "%" and page.box.text() == "40"
    type_into(page.box, "150")
    assert not page.runbox.btn.isEnabled()
    type_into(page.box, "25")
    assert page.runbox.btn.isEnabled()
    page.files.clear()
    assert not page.runbox.btn.isEnabled() and not page.t_row.isVisibleTo(page)


def choose_preset(page, name):
    i = page.preset.findText(name)
    page.preset.setCurrentIndex(i)
    page.preset.activated.emit(i)


def test_image_settings_preset_always_ready_with_a_file(app, tmp_path):
    page = make_page(tmp_path)
    page.files.add([make_scanned(tmp_path / "s.pdf", 2)])
    type_into(page.box, "")
    assert not page.runbox.btn.isEnabled()
    assert not page.adv_body.isVisibleTo(page)
    QTest.mouseClick(page.adv_toggle, Qt.LeftButton)
    assert page.adv_body.isVisibleTo(page)
    choose_preset(page, "Ebook (150 ppi)")
    assert page.runbox.btn.isEnabled()
    assert not page.slider.isEnabled() and page.t_manual.isVisibleTo(page)
    QTest.mouseClick(page.runbox.btn, Qt.LeftButton)
    assert wait(lambda: page.job is None, 120)
    assert "Done" in page.runbox.status.text()


def test_image_settings_follow_target_until_edited(app, tmp_path):
    page = make_page(tmp_path)
    page.files.add([make_scanned(tmp_path / "s.pdf", 3)])
    assert wait(lambda: page.analysis is not None)
    assert page.preset.currentText() == "From target size"
    page.slider.setValue(0)
    low = page.settings()["color"]
    page.slider.setValue(1000)
    assert page.settings()["color"] != low
    assert page.preset.currentText() == "From target size"
    page.groups["color"].ppi.setValue(97)
    assert page.preset.currentText() == "Custom" and not page.box.isEnabled()
    choose_preset(page, "From target size")
    assert page.box.isEnabled() and page.slider.isEnabled() and not page.t_manual.isVisibleTo(page)
    assert page.settings()["color"]["ppi"] != 97


def test_french_locale_comma(app, tmp_path):
    QLocale.setDefault(QLocale(QLocale.French, QLocale.Canada))
    try:
        page = make_page(tmp_path)
        page.files.add([make_scanned(tmp_path / "s.pdf", 2)])
        type_into(page.box, "2,5")
        assert abs(page._box_value() - 2.5) < 1e-9 and page.runbox.btn.isEnabled()
        type_into(page.box, "2.5")
        assert abs(page._box_value() - 2.5) < 1e-9
    finally:
        QLocale.setDefault(QLocale.c())
