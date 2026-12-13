import io
import subprocess

import pymupdf
import pytest
from PIL import Image

from workbench.engines import media
from workbench.engines.preview import render
from workbench.registry import TOOLS
from workbench.ui.tool_page import has_preview

from .test_engines import make_pdf


def png_size(data):
    with Image.open(io.BytesIO(data)) as im:
        return im.size


def ink(data, box=None):
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        if box:
            im = im.crop(box)
        return sum(1 for px in im.get_flattened_data() if max(px) - min(px) > 60)


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("preview")
    pdf_path = make_pdf(d / "doc.pdf", pages=6)
    img = d / "photo.jpg"
    noise = Image.effect_noise((1200, 800), 40)
    Image.merge("RGB", (noise, noise.rotate(180), Image.linear_gradient("L").resize((1200, 800)))).save(img, quality=95)
    clip = d / "clip.mp4"
    subprocess.run([media.ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip)], check=True)
    song = d / "tone.wav"
    subprocess.run([media.ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=300", "-t", "6", str(song)], check=True)
    return {"pdf": pdf_path, "img": str(img), "clip": str(clip), "song": str(song), "dir": d}


def test_every_file_tool_but_office_has_a_preview():
    with_pane = {t.id for t in TOOLS if t.spec and has_preview(t)}
    file_tools = {t.id for t in TOOLS if t.spec and t.category in ("PDF", "Images", "Media")}
    assert file_tools - with_pane == {"pdf-office"}


def test_no_files():
    r = render("pdf-rotate", [])
    assert not r["items"] and "Add a file" in r["note"]


def test_rotate_turns_selected_page_only(files):
    plain = render("pdf-rotate", [files["pdf"]], options={"angle": 90, "pages": "2"}, page=0, width=400)
    turned = render("pdf-rotate", [files["pdf"]], options={"angle": 90, "pages": "2"}, page=1, width=400)
    w0, h0 = png_size(plain["items"][0]["png"])
    w1, h1 = png_size(turned["items"][0]["png"])
    assert h0 > w0 and w1 > h1
    assert "isn't in the selection" in plain["note"]
    assert turned["pages"] == 6 and turned["page"] == 1


def test_watermark_draws_on_page(files):
    base = render("pdf-watermark", [files["pdf"]], options={"text": ""}, width=400)
    marked = render("pdf-watermark", [files["pdf"]], options={"text": "DRAFT", "size": 80, "opacity": 1.0, "angle": 0, "color": "#ff0000", "pages": ""}, width=400)
    assert ink(marked["items"][0]["png"]) > ink(base["items"][0]["png"]) + 200
    assert "Enter watermark text" in base["note"]


def test_page_numbers_in_chosen_corner(files):
    opts = {"position": "Top right", "template": "Page {n} of {total}", "start": 1, "size": 20, "skip_first": False}
    r = render("pdf-numbers", [files["pdf"]], options=opts, page=2, width=600)
    w, h = png_size(r["items"][0]["png"])
    plain = render("pdf-numbers", [files["pdf"]], options={**opts, "skip_first": True}, page=0, width=600)
    corner = (w // 2, 0, w, h // 10)
    with Image.open(io.BytesIO(r["items"][0]["png"])) as im:
        dark = sum(1 for px in im.convert("L").crop(corner).get_flattened_data() if px < 128)
    assert dark > 50
    assert "first page is skipped" in plain["note"]


def test_split_extract_delete_reorder_show_resulting_pages(files):
    split = render("pdf-split", [files["pdf"]], options={"mode": "every", "every": 2, "ranges": ""})
    assert len(split["items"]) == 3 and split["items"][1]["label"].startswith("File 2")
    kept = render("pdf-extract", [files["pdf"]], options={"mode": "extract", "ranges": "2-3"})
    assert [i["label"] for i in kept["items"]] == ["Page 2", "Page 3"]
    deleted = render("pdf-delete", [files["pdf"]], options={"pages": "1, 6"})
    assert [i["label"] for i in deleted["items"]] == ["Page 2", "Page 3", "Page 4", "Page 5"]
    assert render("pdf-delete", [files["pdf"]], options={"pages": "1-6"})["role"] == "error"
    rev = render("pdf-reorder", [files["pdf"]], options={"order": "reverse"})
    assert rev["items"][0]["label"].endswith("was page 6")


def test_merge_lists_files_in_order(files):
    other = make_pdf(files["dir"] / "two.pdf", pages=2)
    r = render("pdf-merge", [other, files["pdf"]])
    assert r["items"][0]["label"].startswith("two.pdf") and "8 pages" in r["caption"]


def test_images_to_pdf_page_size(files):
    r = render("pdf-from-images", [files["img"]], options={"page_size": "A4", "orientation": "Portrait", "margin": 20, "combine": True})
    w, h = png_size(r["items"][0]["png"])
    assert h > w and "210 × 297 mm" in r["caption"]


def test_pdf_to_images_reports_pixels(files):
    r = render("pdf-to-images", [files["pdf"]], options={"dpi": 72, "fmt": "jpg", "quality": 50, "pages": ""})
    assert "595 × 842 px JPG" in r["caption"]


def test_pdf_text_and_metadata(files):
    t = render("pdf-text", [files["pdf"]], options={"layout": True}, page=3)
    assert "Page 4 hello world" in t["text"]
    m = render("pdf-meta", [files["pdf"]], options={"mode": "Set fields", "title": "Report", "author": "", "subject": "", "keywords": ""})
    assert "After saving\nTitle: Report" in m["text"]


def test_unlock_needs_password(files):
    locked = str(files["dir"] / "locked.pdf")
    doc = pymupdf.open(files["pdf"])
    doc.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    assert "Enter the password" in render("pdf-unlock", [locked], options={"password": ""})["note"]
    assert render("pdf-unlock", [locked], options={"password": "bad"})["role"] == "error"
    assert render("pdf-unlock", [locked], options={"password": "pw"})["items"]


@pytest.mark.parametrize("tool,opts,expect", [
    ("img-resize", {"mode": "By percentage", "percent": 25}, "1200 × 800 → 300 × 200 px"),
    ("img-crop", {"mode": "Aspect ratio", "ratio": "1:1"}, "→ 800 × 800 px"),
    ("img-rotate", {"rotate": "90° clockwise", "flip_h": False, "flip_v": False}, "→ 800 × 1200 px"),
    ("img-social", {"preset": "X header (1500×500)", "format": "png", "quality": 90}, "→ 1500 × 500 px  ·  PNG"),
    ("img-convert", {"format": "webp", "quality": 80}, "WEBP"),
    ("img-compress", {"quality": 40, "format": "Keep original"}, "−"),
    ("img-batch", {"format": "jpg", "quality": 80, "max_width": 600, "max_height": 0}, "→ 600 × 400 px"),
])
def test_image_tools_show_the_real_output(files, tool, opts, expect):
    r = render(tool, [files["img"]], options=opts, width=500)
    assert expect in r["caption"], r["caption"]
    w, h = png_size(r["items"][0]["png"])
    assert max(w, h) <= 2000


def test_strip_note(files):
    assert "Metadata removed" in render("img-strip", [files["img"]], options={"keep_orientation": True})["note"]


def test_video_previews(files):
    clip = files["clip"]
    trim = render("med-trim", [clip], options={"start": "1", "end": "3", "precise": False})
    assert len(trim["items"]) == 2 and "Keeps 0:02.0" in trim["caption"]
    comp = render("med-compress", [clip], options={"quality": "Balanced", "max_height": "240p", "audio_kbps": 128})
    assert png_size(comp["items"][0]["png"])[1] == 240
    gif = render("med-gif", [clip], options={"start": "0", "duration": "2", "fps": 10, "width": 160})
    assert png_size(gif["items"][0]["png"])[0] == 160 and "about 20 frames" in gif["caption"]
    frames = render("med-frames", [clip], options={"mode": "Total count", "value": 4, "fmt": "jpg"})
    assert len(frames["items"]) == 4
    assert render("med-mute", [clip])["items"]
    assert "to WEBM" in render("med-convert", [clip], options={"fmt": "webm"})["caption"]


def test_audio_previews_draw_waveforms(files):
    song = files["song"]
    vol = render("med-volume", [song], options={"normalize": False, "gain_db": -20.0}, width=400)
    before, after = vol["items"]
    assert ink(after["png"]) < ink(before["png"])
    fade = render("med-fade", [song], options={"fade_in": 2.0, "fade_out": 0.0}, width=400)
    assert fade["items"]
    trim = render("med-trim", [song], options={"start": "1", "end": "2"})
    assert len(trim["items"]) == 1
    assert render("med-mute", [song])["role"] == "error"
    assert "Audio only, MP3" in render("med-audio", [files["clip"]], options={"fmt": "mp3"})["caption"]


def test_merge_caption_uses_singular_for_one(files):
    one = make_pdf(files["dir"] / "one.pdf", pages=1)
    assert render("pdf-merge", [one])["caption"].startswith("1 file in this order") and "1 page in total" in render("pdf-merge", [one])["caption"]
