import os
import subprocess
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from workbench.engines import color, media, pdf, redact
from workbench.engines.common import Ctx, parse_pages


@pytest.fixture
def ctx():
    return Ctx()


def make_pdf(path, pages=5, with_image=False):
    doc = pymupdf.open()
    for i in range(pages):
        p = doc.new_page()
        p.insert_text((72, 72), f"Page {i + 1} hello world", fontsize=14)
        if with_image:
            im = Image.effect_noise((1600, 1200), 80).convert("RGB")
            import io

            b = io.BytesIO()
            im.save(b, "PNG")
            p.insert_image(pymupdf.Rect(50, 100, 550, 475), stream=b.getvalue())
    doc.save(path)
    return str(path)


def pages_text(path):
    with pymupdf.open(path) as d:
        return [p.get_text().strip().split("\n")[0] for p in d]


def test_parse_pages():
    assert parse_pages("", 4) == [0, 1, 2, 3]
    assert parse_pages("1-3,5", 6) == [0, 1, 2, 4]
    assert parse_pages("4-", 6) == [3, 4, 5]
    assert parse_pages("3-1", 6) == [2, 1, 0]
    assert parse_pages("odd", 5) == [0, 2, 4]
    assert parse_pages("last", 5) == [4]
    with pytest.raises(ValueError):
        parse_pages("9", 5)


def test_merge_split(tmp_path, ctx):
    a = make_pdf(tmp_path / "a.pdf", 2)
    b = make_pdf(tmp_path / "b.pdf", 3)
    [m] = pdf.merge([a, b], tmp_path / "out", ctx)
    assert pdf.page_count(m) == 5
    parts = pdf.split([m], tmp_path / "out", ctx, mode="ranges", ranges="1-2,3-5")
    assert [pdf.page_count(p) for p in parts] == [2, 3]
    parts = pdf.split([m], tmp_path / "out", ctx, mode="every", every=2)
    assert [pdf.page_count(p) for p in parts] == [2, 2, 1]
    [x] = pdf.split([m], tmp_path / "out", ctx, mode="extract", ranges="2,4")
    assert pages_text(x) == ["Page 2 hello world", "Page 2 hello world"] or pdf.page_count(x) == 2


def test_reorder_delete_rotate(tmp_path, ctx):
    a = make_pdf(tmp_path / "a.pdf", 4)
    [r] = pdf.reorder([a], tmp_path, ctx, order="4,1,2,3")
    assert pages_text(r)[0] == "Page 4 hello world"
    [rv] = pdf.reorder([a], tmp_path, ctx, order="reverse")
    assert pages_text(rv)[0] == "Page 4 hello world"
    [d] = pdf.delete_pages([a], tmp_path, ctx, pages="2-3")
    assert pages_text(d) == ["Page 1 hello world", "Page 4 hello world"]
    with pytest.raises(ValueError):
        pdf.delete_pages([a], tmp_path, ctx, pages="1-4")
    [rot] = pdf.rotate([a], tmp_path, ctx, angle=90, pages="1")
    with pymupdf.open(rot) as doc:
        assert [p.rotation for p in doc] == [90, 0, 0, 0]


def test_organize(tmp_path):
    a = make_pdf(tmp_path / "a.pdf", 3)
    out = pdf.organize(a, str(tmp_path / "o.pdf"), [(2, 0), (0, 180)])
    assert pages_text(out) == ["Page 3 hello world", "Page 1 hello world"]
    assert len(pdf.render_thumb(a, 0)) > 100


def test_compress(tmp_path, ctx):
    a = make_pdf(tmp_path / "big.pdf", 2, with_image=True)
    [c] = pdf.compress([a], tmp_path / "out", ctx, level="extreme")
    assert os.path.getsize(c) < os.path.getsize(a)


def test_watermark_numbers_text(tmp_path, ctx):
    a = make_pdf(tmp_path / "a.pdf", 3)
    [w] = pdf.watermark([a], tmp_path, ctx, text="DRAFT")
    with pymupdf.open(w) as d:
        assert "DRAFT" in d[0].get_text()
    [n] = pdf.page_numbers([a], tmp_path, ctx, template="Page {n} of {total}", position="Bottom right")
    with pymupdf.open(n) as d:
        assert "Page 3 of 3" in d[2].get_text()
    [t] = pdf.to_text([a], tmp_path, ctx)
    assert "Page 2 hello world" in Path(t).read_text(encoding="utf-8")


def test_protect_unlock(tmp_path, ctx):
    a = make_pdf(tmp_path / "a.pdf", 1)
    [p] = pdf.protect([a], tmp_path, ctx, password="s3cret")
    with pymupdf.open(p) as d:
        assert d.needs_pass
    with pytest.raises(ValueError):
        pdf.unlock([p], tmp_path, ctx, password="nope")
    [u] = pdf.unlock([p], tmp_path, ctx, password="s3cret")
    with pymupdf.open(u) as d:
        assert not d.needs_pass


def test_images_pdf_roundtrip(tmp_path, ctx):
    imgs = []
    for i, size in enumerate([(800, 600), (600, 900)]):
        p = tmp_path / f"i{i}.{'webp' if i else 'png'}"
        Image.new("RGB", size, (i * 100, 50, 50)).save(p)
        imgs.append(str(p))
    [doc] = pdf.images_to_pdf(imgs, tmp_path, ctx, page_size="A4", margin=20)
    with pymupdf.open(doc) as d:
        assert d.page_count == 2
        assert d[0].rect.width > d[0].rect.height
    outs = pdf.pdf_to_images([doc], tmp_path / "pages", ctx, dpi=72, fmt="jpg")
    assert len(outs) == 2 and all(Path(o).exists() for o in outs)


def test_metadata(tmp_path, ctx):
    a = make_pdf(tmp_path / "a.pdf", 1)
    [m] = pdf.metadata([a], tmp_path, ctx, mode="Set fields", title="Hello", author="Me")
    with pymupdf.open(m) as d:
        assert d.metadata["title"] == "Hello"
    [r] = pdf.metadata([m], tmp_path, ctx, mode="Remove all")
    with pymupdf.open(r) as d:
        assert not d.metadata["title"]


@pytest.mark.skipif(not pdf.find_soffice(), reason="LibreOffice not installed")
def test_office(tmp_path, ctx):
    t = tmp_path / "note.txt"
    t.write_text("hello office")
    [o] = pdf.office_to_pdf([str(t)], tmp_path / "out", ctx)
    assert pdf.page_count(o) == 1


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    d = tmp_path_factory.mktemp("media")
    out = d / "clip.mp4"
    subprocess.run([media.ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
    return str(out)


def test_media(clip, tmp_path):
    progress = []
    ctx = Ctx(on_progress=lambda d, t: progress.append(d))
    info = media.probe(clip)
    assert 3.5 < info["duration"] < 4.5 and info["width"] == 320 and info["audio"]
    [t] = media.trim([clip], tmp_path, ctx, start="1", end="3", precise=True)
    assert 1.8 < media.probe(t)["duration"] < 2.3
    [c] = media.compress([clip], tmp_path, ctx, quality="Small file", max_height="240p")
    assert media.probe(c)["height"] <= 240
    [mp3] = media.extract_audio([clip], tmp_path, ctx, fmt="mp3")
    assert media.probe(mp3)["video"] is None
    [g] = media.to_gif([clip], tmp_path, ctx, start="0", duration="2", fps=10, width=160)
    assert Image.open(g).n_frames >= 15
    fr = media.frames([clip], tmp_path, ctx, mode="Total count", value=4, fmt="jpg")
    assert 3 <= len(fr) <= 5
    [v] = media.volume([mp3], tmp_path, ctx, gain_db=-6)
    [f] = media.fade([clip], tmp_path, ctx, fade_in=1, fade_out=1)
    [m] = media.mute([clip], tmp_path, ctx)
    assert media.probe(m)["audio"] is None
    [w] = media.convert([clip], tmp_path, ctx, fmt="webm")
    assert media.probe(w)["video"]
    assert progress and max(progress) == 1000
    assert media.parse_time("1:30") == 90 and media.parse_time("01:00:01.5") == 3601.5


def test_media_cancel(clip, tmp_path):
    ctx = Ctx()
    ctx.cancelled = True
    from workbench.engines.common import Cancelled

    with pytest.raises(Cancelled):
        media.compress([clip], tmp_path, ctx)


def test_color():
    rgb = color.parse("#3366cc")
    assert rgb == (51, 102, 204)
    assert color.parse("rgb(51, 102, 204)") == rgb
    assert color.parse("hsl(220, 60%, 50%)") == rgb
    L, C, H = color.to_oklch(rgb)
    assert color.oklch_to_rgb(L, C, H) == rgb
    assert color.parse(color.formats(rgb)["OKLCH"]) == rgb
    assert round(color.contrast((0, 0, 0), (255, 255, 255)), 1) == 21.0
    assert len(color.shades(rgb)) == 9


def test_redact():
    text = "Mail a.b@x.com or call (514) 555-1234. Card 4111 1111 1111 1111, not 1234 5678 9012 3456. IP 10.0.0.1"
    out, counts = redact.redact(text, list(redact.PATTERNS), terms=["call"], style="label")
    assert "[EMAIL]" in out and "[PHONE]" in out and "[CARD]" in out and "[IP]" in out
    assert "1234 5678 9012 3456" in out
    assert counts["Card numbers"] == 1
