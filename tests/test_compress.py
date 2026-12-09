import io
import os
import time

import pymupdf
import pytest
from PIL import Image, ImageDraw

from workbench.engines import compress_settings as S
from workbench.engines import pdf_compress as C
from workbench.engines.common import Ctx
from workbench.worker import run_isolated


def scan_image(color=True, w=1700, h=2200, seed=0):
    im = Image.new("RGB", (w, h), (245, 240, 230))
    d = ImageDraw.Draw(im)
    for y in range(120, h - 120, 44):
        d.text((100, y), "lorem ipsum dolor sit amet consectetur " * 3, fill=(20, 20, 20))
    noise = Image.effect_noise((w, h), 30 + seed).convert("RGB")
    im = Image.blend(im, noise, 0.08)
    return im if color else im.convert("L")


def make_scanned(path, pages=4, color=True, quality=92):
    doc = pymupdf.open()
    for i in range(pages):
        b = io.BytesIO()
        scan_image(color, seed=i).save(b, "JPEG", quality=quality)
        p = doc.new_page(width=612, height=792)
        p.insert_image(p.rect, stream=b.getvalue())
    doc.save(path)
    return str(path)


def make_text(path, pages=10):
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"Chapter {i}\n" + "words " * 200, fontsize=10)
    doc.save(path)
    return str(path)


def render(path, page=0):
    with pymupdf.open(path) as d:
        pix = d[page].get_pixmap(dpi=40)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def mean_diff(a, b):
    from PIL import ImageChops, ImageStat

    return sum(ImageStat.Stat(ImageChops.difference(render(a), render(b))).mean) / 3


def test_scan_finds_images_and_ppi(tmp_path):
    p = make_scanned(tmp_path / "s.pdf", 2)
    with pymupdf.open(p) as doc:
        imgs = C.scan(doc)
    assert len(imgs) == 2
    assert all(i["kind"] == "color" and not i["skip"] for i in imgs)
    assert abs(imgs[0]["ppi"] - 200) < 1


def test_ladder_and_presets():
    assert len(S.LEVELS) == len(S.LADDER)
    assert S.level_params(0)[0] is None and S.level_params(1)[0] == 36
    assert S.level_settings(1)["mono"]["compression"] == "g4" and S.level_settings(0)["mono"]["compression"] == "keep"
    assert "text at 150 ppi" in S.describe(1)
    assert S.preset("Lossless (no image changes)")["color"]["compression"] == "keep"
    assert "ppi" in S.describe(0.5) and "full resolution" in S.describe(0)


def test_analysis_predicts_and_target_lands(tmp_path):
    p = make_scanned(tmp_path / "s.pdf", 4)
    a = C.analyze([p], "", Ctx())
    sizes = [s for _, s in a["curve"]]
    assert sizes == sorted(sizes, reverse=True)
    assert sizes[-1] < a["size"] * 0.4
    target = a["size"] * 0.35
    [out] = C.compress([p], tmp_path / "out", Ctx(), mode="target", target_mb=target / 1048576, analysis=a)
    got = os.path.getsize(out)
    assert got <= target
    assert got >= target * 0.3
    assert mean_diff(p, out) < 6


def test_target_percent_for_several_files(tmp_path):
    files = [make_scanned(tmp_path / f"s{i}.pdf", 2, color=bool(i)) for i in range(2)]
    outs = C.compress(files, tmp_path / "out", Ctx(), mode="target", target_pct=30)
    for f, o in zip(files, outs):
        assert os.path.getsize(o) <= os.path.getsize(f) * 0.30


def test_advanced_settings(tmp_path):
    p = make_scanned(tmp_path / "s.pdf", 2)
    s = S.preset("Screen (72 ppi, smallest)")
    s["grayscale"] = True
    s["strip_metadata"] = True
    [out] = C.compress([p], tmp_path / "out", Ctx(), mode="settings", settings=s)
    with pymupdf.open(out) as d:
        img = C.scan(d)[0]
        assert img["w"] == 612 and img["kind"] == "gray"
        assert not d.metadata.get("producer")
    s = S.preset("Lossless (no image changes)")
    [out2] = C.compress([p], tmp_path / "out", Ctx(), mode="settings", settings=s)
    with pymupdf.open(out2) as d:
        assert C.scan(d)[0]["w"] == 1700


def test_text_pdf_is_never_made_bigger(tmp_path):
    p = make_text(tmp_path / "t.pdf")
    a = C.analyze([p], "", Ctx())
    assert a["compressible"] == 0
    [out] = C.compress([p], tmp_path / "out", Ctx(), mode="target", target_mb=0.001, analysis=a)
    assert os.path.getsize(out) <= os.path.getsize(p)
    assert "words" in pymupdf.open(out)[3].get_text()


def test_mono_and_masks_survive(tmp_path):
    doc = pymupdf.open()
    im = scan_image(False).point(lambda v: 255 if v > 150 else 0).convert("1")
    b = io.BytesIO()
    im.save(b, "PNG")
    rgba = scan_image().convert("RGBA")
    rgba.putalpha(128)
    b2 = io.BytesIO()
    rgba.save(b2, "PNG")
    p = doc.new_page()
    p.insert_image(p.rect, stream=b.getvalue())
    p.insert_image(pymupdf.Rect(100, 100, 300, 300), stream=b2.getvalue())
    path = str(tmp_path / "m.pdf")
    doc.save(path)
    s = S.preset("Screen (72 ppi, smallest)")
    s["mono"].update(downsample="bicubic", compression="zip")
    [out] = C.compress([path], tmp_path / "out", Ctx(), mode="settings", settings=s)
    assert mean_diff(path, out) < 25
    with pymupdf.open(out) as d:
        kinds = sorted(i["kind"] for i in C.scan(d) if not i["skip"])
        assert "mono" in kinds and "color" in kinds


def test_password_protected_is_refused(tmp_path):
    import pikepdf

    p = make_text(tmp_path / "t.pdf", 1)
    with pikepdf.open(p) as pdf:
        pdf.save(tmp_path / "locked.pdf", encryption=pikepdf.Encryption(user="x", owner="x", R=6))
    with pytest.raises(ValueError, match="password"):
        C.compress([str(tmp_path / "locked.pdf")], tmp_path, Ctx())


def test_worker_process_runs_cancels_and_reports(tmp_path):
    p = make_scanned(tmp_path / "s.pdf", 3)
    seen = []
    res = run_isolated("workbench.engines.pdf_compress:compress", ([p], str(tmp_path / "out")), {"mode": "settings", "settings": S.preset("Ebook (150 ppi)")},
                       on_progress=lambda d, t: seen.append(d), on_log=seen.append)
    assert res[0] == "done" and os.path.exists(res[1][0]) and seen
    res = run_isolated("workbench.engines.pdf_compress:analyze", ([p], ""))
    assert res[0] == "done" and res[1]["pages"] == 3 and res[1]["curve"]
    t0 = time.time()
    res = run_isolated("workbench.engines.pdf_compress:compress", ([p] * 20, str(tmp_path / "out2")), {"mode": "settings", "settings": S.preset("Print (300 ppi)")},
                       cancelled=lambda: time.time() - t0 > 1.5, cleanup_dir=str(tmp_path / "out2"))
    assert res[0] == "cancelled" and time.time() - t0 < 8
    assert not list((tmp_path / "out2").glob("*.wbpart")) if (tmp_path / "out2").exists() else True
    res = run_isolated("workbench.engines.pdf:merge", ([str(tmp_path / "missing.pdf")], str(tmp_path)))
    assert res[0] == "failed"


def make_mrc(path, pages=2):
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=612, height=792)
        bg = Image.new("RGB", (816, 1056), (235, 232, 225))
        b = io.BytesIO()
        bg.save(b, "JPEG2000", quality_mode="dB", quality_layers=[40], no_jp2=True)
        page.insert_image(page.rect, stream=b.getvalue())
        text = Image.new("L", (2550, 3300), 0)
        d = ImageDraw.Draw(text)
        for y in range(200, 3100, 60):
            d.text((200, y), "The impulse response h(t) of an LTI system " * 3, fill=255)
        fg = Image.new("RGB", (2550, 3300), (30, 30, 35))
        fg = Image.blend(fg, Image.effect_noise((2550, 3300), 25).convert("RGB"), 0.15)
        fb = io.BytesIO()
        fg.save(fb, "JPEG2000", quality_mode="dB", quality_layers=[38], no_jp2=True)
        mb = io.BytesIO()
        text.convert("1").save(mb, "PNG")
        xref = page.insert_image(page.rect, stream=fb.getvalue(), mask=mb.getvalue())
    doc.save(path)
    return str(path)


def test_scanned_book_layers(tmp_path):
    p = make_mrc(tmp_path / "mrc.pdf")
    with pymupdf.open(p) as d:
        roles = sorted({(i["kind"], i["role"]) for i in C.scan(d)})
    assert ("color", "fg") in roles and ("mono", "mask") in roles
    [out] = C.compress([p], tmp_path / "out", Ctx(), mode="settings", settings=S.level_settings(0.9))
    with pymupdf.open(out) as d:
        imgs = C.scan(d)
        assert any(i["filter"] == "/CCITTFaxDecode" for i in imgs)
        fg = [i for i in imgs if i["role"] == "fg"][0]
        assert fg["w"] < 400
    assert os.path.getsize(out) < os.path.getsize(p) * 0.6
    assert mean_diff(p, out) < 4
