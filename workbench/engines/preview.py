from __future__ import annotations

import io
import os
import subprocess
import tempfile
from pathlib import Path

from .common import Ctx, human_size, parse_pages

THUMB_W = 150
MAX_THUMBS = 24
WAVE_SECONDS = 60.0


def result(items=(), caption="", note="", role="muted", text=None, pages=0, page=0, big=True, cols=0):
    return {"items": list(items), "caption": caption, "note": note, "role": role, "text": text, "pages": pages, "page": page, "big": big, "cols": cols}


def item(png, label=""):
    return {"png": png, "label": label}


def render(tool_id, files, index=0, options=None, page=0, width=800, wave_color="#005fb8"):
    options = dict(options or {})
    if not files:
        return result(note="Add a file to see the result here.")
    index = min(max(int(index), 0), len(files) - 1)
    path = files[index]
    try:
        if tool_id.startswith("pdf-"):
            return _pdf(tool_id, files, path, options, page, width)
        if tool_id.startswith("img-"):
            return _image(tool_id, path, options, width)
        if tool_id.startswith("med-"):
            return _media(tool_id, path, options, width, wave_color)
    except ValueError as e:
        return result(note=str(e), role="error")
    return result(note="No preview for this tool.")


def _page_png(page, width):
    import pymupdf

    zoom = max(0.05, width / max(page.rect.width, 1))
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")


def _thumbs(doc, seq, labels):
    shown = seq[:MAX_THUMBS]
    return [item(_page_png(doc[p], THUMB_W), labels[k]) for k, p in enumerate(shown)]


def _more(seq):
    return f"  ·  showing the first {MAX_THUMBS}" if len(seq) > MAX_THUMBS else ""


def _pdf(tool_id, files, path, o, page, width):
    import pymupdf

    from . import pdf as P

    if tool_id == "pdf-office":
        return result(note="Office documents can't be previewed. The PDF is made by LibreOffice when you convert.")
    if tool_id == "pdf-from-images":
        doc = pymupdf.open()
        pg = P.add_image_page(doc, path, o.get("page_size", "Fit image"), o.get("orientation", "Auto"), int(o.get("margin", 0)))
        mm = lambda pt: round(pt / 72 * 25.4)
        cap = f"Page for {Path(path).name}  ·  {mm(pg.rect.width)} × {mm(pg.rect.height)} mm"
        if o.get("combine", True) and len(files) > 1:
            cap += f"  ·  {len(files)} pages in one PDF"
        return result([item(_page_png(pg, width))], cap)
    if tool_id == "pdf-merge":
        seq, total = [], 0
        for f in files[:MAX_THUMBS]:
            with P._open(f) as d:
                total += d.page_count
                seq.append(item(_page_png(d[0], THUMB_W), f"{Path(f).name}\n{d.page_count} page{'s' if d.page_count != 1 else ''}"))
        for f in files[MAX_THUMBS:]:
            total += P.page_count(f)
        return result(seq, f"{len(files)} file{'s' if len(files) != 1 else ''} in this order  ·  {total} page{'s' if total != 1 else ''} in total", big=False)

    if tool_id == "pdf-unlock":
        doc = pymupdf.open(path)
        if not doc.needs_pass:
            return _paged(doc, page, width, "This PDF has no password, so it stays as it is.")
        pw = o.get("password", "")
        if not pw:
            return result(note="Enter the password to see the pages.")
        if not doc.authenticate(pw):
            return result(note="That password doesn't open this file.", role="error")
        return _paged(doc, page, width, "The saved copy opens without a password.")

    doc = P._open(path)
    n = doc.page_count
    if tool_id in ("pdf-split", "pdf-extract"):
        mode = o.get("mode", "extract" if tool_id == "pdf-extract" else "ranges")
        groups = P.split_groups(n, mode, o.get("ranges", ""), o.get("every", 1))
        if mode == "extract":
            seq = groups[0]
            return result(_thumbs(doc, seq, [f"Page {p + 1}" for p in seq]), f"Keeps {len(seq)} of {n} pages in one file{_more(seq)}", big=False)
        firsts = [g[0] for g in groups]
        labels = [f"File {k + 1}\npage{'s' if len(g) > 1 else ''} {g[0] + 1}" + (f"–{g[-1] + 1}" if len(g) > 1 else "") for k, g in enumerate(groups)]
        return result(_thumbs(doc, firsts, labels), f"Makes {len(groups)} file{'s' if len(groups) != 1 else ''}{_more(firsts)}", big=False)
    if tool_id == "pdf-delete":
        if not o.get("pages", "").strip():
            return result(_thumbs(doc, list(range(n)), [f"Page {p + 1}" for p in range(n)]), "Enter the pages to delete.", big=False)
        drop = set(parse_pages(o["pages"], n))
        keep = [p for p in range(n) if p not in drop]
        if not keep:
            return result(note="That would delete every page.", role="error")
        return result(_thumbs(doc, keep, [f"Page {p + 1}" for p in keep]), f"Keeps {len(keep)} of {n} pages{_more(keep)}", big=False)
    if tool_id == "pdf-reorder":
        seq = P.reorder_sequence(o.get("order", ""), n)
        return result(_thumbs(doc, seq, [f"{k + 1}\nwas page {p + 1}" for k, p in enumerate(seq)]), f"New order of {len(seq)} pages{_more(seq)}", big=False)

    page = min(max(int(page), 0), n - 1)
    pg = doc[page]
    note = ""
    if tool_id == "pdf-rotate":
        if page in parse_pages(o.get("pages", ""), n):
            pg.set_rotation((pg.rotation + int(o.get("angle", 90))) % 360)
        else:
            note = "This page isn't in the selection, so it isn't rotated."
    elif tool_id == "pdf-watermark":
        if not o.get("text", "").strip():
            note = "Enter watermark text."
        elif page in parse_pages(o.get("pages", ""), n):
            P.stamp_watermark(pg, o["text"], o.get("size", 60), o.get("opacity", 0.15), o.get("angle", 45), P._rgb(o.get("color", "#d32f2f")))
        else:
            note = "This page isn't in the selection, so it has no watermark."
    elif tool_id == "pdf-numbers":
        label = P.number_label(page, n, o.get("template", "{n}"), o.get("start", 1), o.get("skip_first", False))
        if label is None:
            note = "The first page is skipped."
        else:
            P.stamp_number(pg, label, o.get("position", "Bottom center"), o.get("size", 10), P._rgb("#333333"))
    elif tool_id == "pdf-to-images":
        if page not in parse_pages(o.get("pages", ""), n):
            note = "This page isn't in the selection, so it isn't exported."
        else:
            dpi = int(o.get("dpi", 150))
            pix = pg.get_pixmap(dpi=dpi, alpha=False)
            jpg = o.get("fmt", "png") == "jpg"
            data = pix.tobytes("jpg", jpg_quality=int(o.get("quality", 90))) if jpg else pix.tobytes("png")
            shown = _reencode_png(data, width) if jpg else _page_png(pg, width)
            cap = f"Page {page + 1} of {n}  ·  {pix.width} × {pix.height} px {'JPG' if jpg else 'PNG'}, about {human_size(len(data))}"
            return result([item(shown)], cap, pages=n, page=page)
    elif tool_id == "pdf-text":
        text = pg.get_text("text", sort=bool(o.get("layout", True))).strip()
        return result(caption=f"Text of page {page + 1} of {n}", text=text or "This page has no text layer. Scanned pages need OCR first.", pages=n, page=page)
    elif tool_id == "pdf-meta":
        md = {k: v for k, v in (doc.metadata or {}).items() if v and k in ("title", "author", "subject", "keywords", "creator", "producer")}
        if o.get("mode", "Remove all") == "Remove all":
            after = {}
        else:
            after = dict(md)
            for k in ("title", "author", "subject", "keywords"):
                if o.get(k, "").strip():
                    after[k] = o[k].strip()
        fmt = lambda d: "\n".join(f"{k.capitalize()}: {v}" for k, v in d.items()) or "(none)"
        return result(caption="Document properties", text=f"Now\n{fmt(md)}\n\nAfter saving\n{fmt(after)}")
    elif tool_id == "pdf-protect":
        note = "Enter a password." if not o.get("password") else "The pages stay the same. Opening the file will ask for the password."
    elif tool_id == "pdf-repair":
        note = "Pages that open now are rewritten into a clean file."
    return _paged(doc, page, width, note, pg)


def _paged(doc, page, width, note="", pg=None):
    n = doc.page_count
    page = min(max(int(page), 0), n - 1)
    pg = pg if pg is not None else doc[page]
    return result([item(_page_png(pg, width))], f"Page {page + 1} of {n}", note, pages=n, page=page)


def _reencode_png(data, width):
    from PIL import Image

    im = Image.open(io.BytesIO(data))
    im.thumbnail((width, width * 4))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _image(tool_id, path, o, width):
    from PIL import Image

    from . import images as I

    if tool_id == "img-exif":
        return result(note="")
    fn = {"img-compress": I.compress, "img-convert": I.convert, "img-resize": I.resize, "img-crop": I.crop, "img-rotate": I.rotate,
          "img-social": I.social, "img-batch": I.batch, "img-strip": I.strip}[tool_id]
    with tempfile.TemporaryDirectory(prefix="wbpreview") as tmp:
        outs = fn([path], tmp, Ctx(), **o)
        if not outs:
            raise ValueError("This image couldn't be processed.")
        out = outs[0]
        with Image.open(path) as src:
            w0, h0 = src.size
        before, after = os.path.getsize(path), os.path.getsize(out)
        with Image.open(out) as im:
            w1, h1 = im.size
            im.load()
            shown = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA", "PA") else im.convert("RGB")
        shown.thumbnail((width, width * 4))
        buf = io.BytesIO()
        shown.save(buf, "PNG")
        ext = Path(out).suffix.lstrip(".").upper()
    change = ""
    if before:
        pct = round((after - before) * 100 / before)
        change = f" ({'+' if pct > 0 else '−' if pct < 0 else ''}{abs(pct)}%)"
    size = f"{w1} × {h1} px" if (w1, h1) == (w0, h0) else f"{w0} × {h0} → {w1} × {h1} px"
    cap = f"{size}  ·  {ext}  ·  {human_size(before)} → {human_size(after)}{change}"
    note = "Metadata removed. The pixels are unchanged." if tool_id == "img-strip" else ""
    return result([item(buf.getvalue())], cap, note)


def _ff(args, timeout=60):
    from .media import _flags, ffmpeg_path

    r = subprocess.run([ffmpeg_path(), "-hide_banner", "-nostdin", "-loglevel", "error", *args], capture_output=True, timeout=timeout, creationflags=_flags())
    if r.returncode != 0 or not r.stdout:
        tail = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] if r.stderr else []
        raise ValueError("ffmpeg couldn't make a preview" + (f": {tail[0]}" if tail else ""))
    return r.stdout


def _frame(path, t, width=0, height=0):
    scale = f"scale=-2:{int(height)}" if height else f"scale={int(width)}:-2"
    return _ff(["-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1", "-vf", scale, "-f", "image2pipe", "-vcodec", "png", "pipe:1"])


def _wave(path, start, dur, af, color, width, height=110):
    chain = f"[0:a]aformat=channel_layouts=mono,{af or 'anull'},showwavespic=s={int(width)}x{int(height)}:colors={color}"
    return _ff(["-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.05, dur):.3f}", "-i", str(path), "-filter_complex", chain, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"], timeout=120)


def _t(s):
    s = max(0.0, float(s))
    m, sec = divmod(s, 60)
    return f"{int(m)}:{sec:04.1f}" if m < 60 else f"{int(m // 60)}:{int(m % 60):02d}:{sec:04.1f}"


def _media(tool_id, path, o, width, color):
    from . import media as M

    info = M.probe(path)
    dur = info["duration"]
    has_video = bool(info["video"])
    mid = dur * 0.3 if dur else 0.0
    w = min(int(width), 1280)
    if tool_id == "med-trim":
        a = M.parse_time(o.get("start", "0"), 0.0)
        b = M.parse_time(o.get("end", ""), dur) or dur
        if b <= a:
            raise ValueError("End time must be after start time.")
        cap = f"Keeps {_t(b - a)} of {_t(dur)}"
        if has_video:
            return result([item(_frame(path, a, w // 2), f"Starts at {_t(a)}"), item(_frame(path, max(a, b - 0.1), w // 2), f"Ends at {_t(b)}")], cap, big=False, cols=2)
        return result([item(_wave(path, a, b - a, "", color, w), f"{_t(a)} to {_t(b)}")], cap)
    if tool_id in ("med-volume", "med-fade") or (tool_id in ("med-audio", "med-convert") and (not has_video or o.get("fmt") in ("mp3", "m4a", "wav", "flac", "ogg"))):
        if not info["audio"]:
            raise ValueError(f"{Path(path).name} has no audio track.")
    if tool_id == "med-volume":
        seg = min(dur, WAVE_SECONDS) or WAVE_SECONDS
        af = "loudnorm=I=-16:TP=-1.5:LRA=11" if o.get("normalize") else f"volume={float(o.get('gain_db', 3.0))}dB"
        cap = "Normalized to −16 LUFS" if o.get("normalize") else f"{float(o.get('gain_db', 3.0)):+g} dB"
        if dur > seg:
            cap += f"  ·  first {_t(seg)} shown"
        return result([item(_wave(path, 0, seg, "", color, w), "Before"), item(_wave(path, 0, seg, af, color, w), "After")], cap)
    if tool_id == "med-fade":
        fi, fo = float(o.get("fade_in", 2.0)), float(o.get("fade_out", 2.0))
        seg = min(dur, max(20.0, fi * 3, fo * 3))
        start_af = f"afade=t=in:st=0:d={fi}" if fi > 0 else ""
        items = [item(_wave(path, 0, seg, start_af, color, w), "Start")]
        end_start = max(0.0, dur - seg)
        end_af = f"afade=t=out:st={max(0.0, dur - fo) - end_start:.3f}:d={fo}" if fo > 0 else ""
        if dur > seg:
            items.append(item(_wave(path, end_start, seg, end_af, color, w), "End"))
        else:
            items = [item(_wave(path, 0, dur, ",".join(x for x in (start_af, end_af) if x), color, w), "Whole clip")]
        return result(items, f"Fade in {fi:g} s  ·  fade out {fo:g} s")
    if tool_id in ("med-audio", "med-convert") and (not has_video or o.get("fmt") in ("mp3", "m4a", "wav", "flac", "ogg")):
        seg = min(dur, WAVE_SECONDS) or WAVE_SECONDS
        fmt = str(o.get("fmt", "mp3")).upper()
        if tool_id == "med-convert" and o.get("fmt") in ("mp4", "webm", "mov", "mkv"):
            raise ValueError(f"{Path(path).name} is audio only. Pick an audio format.")
        cap = f"Audio only, {fmt}  ·  {_t(dur)}" + (f"  ·  first {_t(seg)} shown" if dur > seg else "")
        return result([item(_wave(path, 0, seg, "", color, w))], cap)
    if not has_video:
        raise ValueError(f"{Path(path).name} has no video.")
    vw, vh = info["width"], info["height"]
    if tool_id == "med-compress":
        mh = o.get("max_height", "Original")
        h = vh if mh == "Original" else min(vh, int(str(mh).rstrip("p")))
        nw = round(vw * h / vh / 2) * 2 if vh else vw
        size = f"{vw} × {vh}" + ("" if h == vh else f" → {nw} × {h}")
        return result([item(_frame(path, mid, height=h))], f"{size}  ·  H.264, {o.get('quality', 'Balanced').lower()}  ·  {_t(dur)}",
                      "The frame is shown at the new resolution. Compression artifacts appear only in the encoded file.")
    if tool_id == "med-gif":
        a = M.parse_time(o.get("start", "0"), 0.0)
        d = M.parse_time(o.get("duration", "5"), dur - a) or (dur - a)
        gw = int(o.get("width", 480))
        gh = round(vh * gw / vw) if vw else 0
        fps = int(o.get("fps", 12))
        return result([item(_frame(path, a, gw), f"First frame at {_t(a)}")], f"{gw} × {gh} px  ·  {fps} fps  ·  {_t(d)}  ·  about {int(d * fps)} frames")
    if tool_id == "med-frames":
        value = float(o.get("value", 1.0))
        rate = 1.0 / max(value, 0.01) if o.get("mode", "Every N seconds") == "Every N seconds" else max(int(value), 1) / max(dur, 0.001)
        total = max(1, int(dur * rate))
        times = [k / rate for k in range(min(total, 8))]
        return result([item(_frame(path, t, 200), _t(t)) for t in times], f"About {total} still{'s' if total != 1 else ''}  ·  {vw} × {vh} px {str(o.get('fmt', 'jpg')).upper()}", big=False, cols=3)
    if tool_id == "med-mute":
        return result([item(_frame(path, mid, w))], f"{vw} × {vh}  ·  {_t(dur)}", "The video is copied as it is. The sound track is removed.")
    if tool_id in ("med-convert", "med-audio"):
        fmt = str(o.get("fmt", "mp4")).upper()
        return result([item(_frame(path, mid, w))], f"{vw} × {vh}  ·  {_t(dur)}  ·  to {fmt}")
    return result([item(_frame(path, mid, w))], f"{vw} × {vh}  ·  {_t(dur)}")
