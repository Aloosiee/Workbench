import inspect
import os
import shutil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
import pytest
from PIL import Image
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from workbench.jobs import resolve
from workbench.registry import TOOLS, search


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    from workbench.app import apply_theme

    apply_theme(a)
    return a


def test_specs_match_engines():
    for t in TOOLS:
        assert bool(t.spec) != bool(t.page), t.id
        if t.page:
            assert callable(resolve(t.page)), t.id
            continue
        fn = resolve(t.spec.run)
        params = inspect.signature(fn).parameters
        assert list(params)[:3] == ["files", "out_dir", "ctx"], t.id
        for o in t.spec.options:
            assert o.key in params, f"{t.id}: option {o.key} not accepted by {t.spec.run}"
            if o.show_if:
                assert any(x.key == o.show_if[0] for x in t.spec.options), t.id


def test_search():
    assert search("jpg to pdf")[0].id == "pdf-from-images"
    assert search("merge")[0].id == "pdf-merge"
    assert any(t.id == "img-strip" for t in search("gps"))
    assert search("zzzz") == []


def wait(signal_owner, timeout=60000):
    loop = QEventLoop()
    result = {}
    s = signal_owner.signals
    s.finished.connect(lambda outs, secs: (result.update(outs=outs), loop.quit()))
    s.failed.connect(lambda m: (result.update(err=m), loop.quit()))
    QTimer.singleShot(timeout, loop.quit)
    loop.exec()
    return result


def run_page(tool_id, files, tmp_path, **opts):
    from workbench.registry import BY_ID
    from workbench.ui.tool_page import ToolPage

    page = ToolPage(BY_ID[tool_id])
    page.files.add(files)
    page.out._custom = str(tmp_path / "out")
    page.out.combo.setCurrentIndex(1)
    for k, v in opts.items():
        w = page.form.getters[k].__self__
        if hasattr(w, "setValue"):
            w.setValue(v)
        elif hasattr(w, "setCurrentIndex"):
            w.setCurrentIndex(w.findData(v))
    page.start()
    assert page.job is not None
    res = wait(page.job)
    QApplication.processEvents()
    return page, res


def test_image_compress_through_ui(app, tmp_path):
    files = []
    for i in range(6):
        p = tmp_path / f"n{i}.png"
        Image.effect_noise((600, 400), 40).convert("RGB").save(p)
        files.append(str(p))
    page, res = run_page("img-compress", files, tmp_path, format="webp")
    assert "err" not in res, res
    assert len(res["outs"]) == 6 and all(o.endswith(".webp") for o in res["outs"])
    assert "Done" in page.runbox.status.text()
    assert page.results.list.count() == 6


def test_pdf_merge_through_ui(app, tmp_path):
    files = []
    for i in range(3):
        d = pymupdf.open()
        d.new_page()
        p = tmp_path / f"d{i}.pdf"
        d.save(p)
        files.append(str(p))
    page, res = run_page("pdf-merge", files, tmp_path)
    assert pymupdf.open(res["outs"][0]).page_count == 3


def test_error_is_shown(app, tmp_path):
    p = tmp_path / "x.pdf"
    d = pymupdf.open()
    d.new_page()
    d.save(p)
    page, res = run_page("pdf-delete", [str(p)], tmp_path)
    assert "Enter the pages" in res["err"]
    assert "Enter the pages" in page.runbox.status.text()
    assert not page.runbox.running


def test_custom_pages_build(app):
    from workbench.registry import BY_ID

    for tid in ("pdf-organize", "img-exif", "qr", "sec-password", "sec-hash", "sec-redact", "color"):
        page = resolve(BY_ID[tid].page)(BY_ID[tid])
        assert page is not None


def test_qr_payloads(app):
    from workbench.tools import qr_tool

    assert qr_tool.wifi("Home;Net", "p:w", "WPA/WPA2/WPA3", False) == "WIFI:T:WPA;S:Home\\;Net;P:p\\:w;;"
    assert qr_tool.email("a@b.c", "Hi there", "") == "mailto:a@b.c?subject=Hi%20there"
    assert "FN:Ada Lovelace" in qr_tool.vcard("Ada", "Lovelace", "", "", "", "", "", "")
