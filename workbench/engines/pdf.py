from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf

from .common import Ctx, find_executable, human_size, parse_pages, stem, unique_path

IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp", ".jfif"]
OFFICE_EXTS = [".doc", ".docx", ".odt", ".rtf", ".txt", ".ppt", ".pptx", ".odp", ".xls", ".xlsx", ".ods", ".csv", ".html"]
PAGE_SIZES = {"A4": (595.28, 841.89), "Letter": (612, 792), "Legal": (612, 1008), "A3": (841.89, 1190.55), "A5": (419.53, 595.28)}


def _open(path, password=None):
    doc = pymupdf.open(path)
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise ValueError(f"{Path(path).name} is password protected. Unlock it first.")
    return doc


def _save(doc, path, compact=True):
    doc.save(path, garbage=4 if compact else 1, deflate=True, clean=compact, use_objstms=1 if compact else 0)
    doc.close()
    return path


def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def page_count(path):
    with pymupdf.open(path) as d:
        return d.page_count


def merge(files, out_dir, ctx: Ctx, name="merged"):
    out = pymupdf.open()
    for i, f in enumerate(files):
        ctx.check()
        src = _open(f)
        out.insert_pdf(src)
        src.close()
        ctx.progress(i + 1, len(files))
    return [_save(out, unique_path(out_dir, name or "merged", ".pdf"))]


def split(files, out_dir, ctx: Ctx, mode="ranges", ranges="", every=1):
    results = []
    for f in files:
        src = _open(f)
        n = src.page_count
        if mode == "every":
            k = max(1, int(every))
            groups = [list(range(i, min(i + k, n))) for i in range(0, n, k)]
        elif mode == "extract":
            groups = [parse_pages(ranges, n)]
        else:
            parts = [p for p in (ranges or "").split(",") if p.strip()] or [f"{i}" for i in range(1, n + 1)]
            groups = [parse_pages(p, n) for p in parts]
        for gi, pages in enumerate(groups):
            ctx.check()
            out = pymupdf.open()
            for p in pages:
                out.insert_pdf(src, from_page=p, to_page=p)
            label = f"{pages[0] + 1}-{pages[-1] + 1}" if len(pages) > 1 else f"{pages[0] + 1}"
            results.append(_save(out, unique_path(out_dir, f"{stem(f)}_p{label}", ".pdf")))
            ctx.progress(gi + 1, len(groups))
        src.close()
    return results


COMPRESS = {
    "light": None,
    "recommended": (200, 150, 75),
    "extreme": (110, 96, 50),
}


def compress(files, out_dir, ctx: Ctx, level="recommended"):
    results = []
    for i, f in enumerate(files):
        ctx.check()
        before = os.path.getsize(f)
        doc = _open(f)
        params = COMPRESS.get(level)
        if params:
            thr, target, q = params
            doc.rewrite_images(dpi_threshold=thr, dpi_target=target, quality=q)
        doc.subset_fonts()
        doc.scrub(metadata=False, xml_metadata=True, thumbnails=True, attached_files=False, embedded_files=False, javascript=False, reset_fields=False, reset_responses=False, redactions=False, remove_links=False, hidden_text=False)
        out = unique_path(out_dir, f"{stem(f)}_compressed", ".pdf")
        doc.save(out, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True, use_objstms=1)
        doc.close()
        after = os.path.getsize(out)
        if after >= before:
            with open(f, "rb") as a, open(out, "wb") as b:
                b.write(a.read())
            ctx.log(f"{Path(f).name}: already compact, kept original ({human_size(before)})")
        else:
            ctx.log(f"{Path(f).name}: {human_size(before)} → {human_size(after)} (−{100 - after * 100 // before}%)")
        results.append(out)
        ctx.progress(i + 1, len(files))
    return results


def rotate(files, out_dir, ctx: Ctx, angle=90, pages=""):
    results = []
    for i, f in enumerate(files):
        ctx.check()
        doc = _open(f)
        for p in parse_pages(pages, doc.page_count):
            pg = doc[p]
            pg.set_rotation((pg.rotation + int(angle)) % 360)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_rotated", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def delete_pages(files, out_dir, ctx: Ctx, pages=""):
    results = []
    for i, f in enumerate(files):
        if not pages.strip():
            raise ValueError("Enter the pages to delete, e.g. 2, 5-7")
        doc = _open(f)
        drop = sorted(set(parse_pages(pages, doc.page_count)))
        if len(drop) >= doc.page_count:
            raise ValueError("That would delete every page.")
        doc.delete_pages(drop)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_edited", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def reorder(files, out_dir, ctx: Ctx, order=""):
    results = []
    for i, f in enumerate(files):
        doc = _open(f)
        if (order or "").strip().lower() == "reverse":
            seq = list(range(doc.page_count - 1, -1, -1))
        else:
            seq = parse_pages(order, doc.page_count)
        doc.select(seq)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_reordered", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def organize(path, out_path, plan):
    src = _open(path)
    out = pymupdf.open()
    for idx, extra_rot in plan:
        out.insert_pdf(src, from_page=idx, to_page=idx)
        pg = out[-1]
        pg.set_rotation((pg.rotation + extra_rot) % 360)
    src.close()
    return _save(out, out_path)


def render_thumb(path, index, width=150):
    with pymupdf.open(path) as doc:
        page = doc[index]
        zoom = width / max(page.rect.width, 1)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")


def _image_bytes(path):
    data = Path(path).read_bytes()
    try:
        with pymupdf.open(stream=data) as d:
            r = d[0].rect
            return data, r.width, r.height
    except Exception:
        from PIL import Image

        im = Image.open(io.BytesIO(data))
        im = im.convert("RGBA") if im.mode in ("P", "LA") else im
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue(), im.width, im.height


def images_to_pdf(files, out_dir, ctx: Ctx, page_size="Fit image", orientation="Auto", margin=0, combine=True, name="images"):
    def build(doc, f):
        data, w, h = _image_bytes(f)
        if page_size in PAGE_SIZES:
            pw, ph = PAGE_SIZES[page_size]
            landscape = orientation == "Landscape" or (orientation == "Auto" and w > h)
            if landscape:
                pw, ph = ph, pw
        else:
            pw, ph = w * 0.75 + 2 * margin, h * 0.75 + 2 * margin
        page = doc.new_page(width=pw, height=ph)
        rect = pymupdf.Rect(margin, margin, pw - margin, ph - margin)
        page.insert_image(rect, stream=data, keep_proportion=True)

    results = []
    if combine:
        doc = pymupdf.open()
        for i, f in enumerate(files):
            ctx.check()
            build(doc, f)
            ctx.progress(i + 1, len(files))
        results.append(_save(doc, unique_path(out_dir, name or "images", ".pdf")))
    else:
        for i, f in enumerate(files):
            ctx.check()
            doc = pymupdf.open()
            build(doc, f)
            results.append(_save(doc, unique_path(out_dir, stem(f), ".pdf")))
            ctx.progress(i + 1, len(files))
    return results


def pdf_to_images(files, out_dir, ctx: Ctx, dpi=150, fmt="png", pages="", quality=90):
    results = []
    for f in files:
        doc = _open(f)
        sel = parse_pages(pages, doc.page_count)
        for k, p in enumerate(sel):
            ctx.check()
            pix = doc[p].get_pixmap(dpi=int(dpi), alpha=False)
            out = unique_path(out_dir, f"{stem(f)}_p{p + 1:03d}", "jpg" if fmt == "jpg" else "png")
            if fmt == "jpg":
                pix.save(out, jpg_quality=int(quality))
            else:
                pix.save(out)
            results.append(out)
            ctx.progress(k + 1, len(sel))
        doc.close()
    return results


def watermark(files, out_dir, ctx: Ctx, text="CONFIDENTIAL", size=60, opacity=0.15, angle=45, color="#d32f2f", pages=""):
    if not text.strip():
        raise ValueError("Enter watermark text")
    results = []
    rgb = _rgb(color)
    for i, f in enumerate(files):
        doc = _open(f)
        for p in parse_pages(pages, doc.page_count):
            ctx.check()
            page = doc[p]
            r = page.rect
            fs = float(size)
            w = pymupdf.get_text_length(text, fontname="helv", fontsize=fs)
            center = pymupdf.Point(r.x0 + r.width / 2, r.y0 + r.height / 2)
            start = pymupdf.Point(center.x - w / 2, center.y + fs / 3)
            page.insert_text(start, text, fontsize=fs, fontname="helv", color=rgb, fill_opacity=float(opacity), stroke_opacity=float(opacity), morph=(center, pymupdf.Matrix(-float(angle))), overlay=True)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_watermarked", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def page_numbers(files, out_dir, ctx: Ctx, position="Bottom center", template="{n}", start=1, size=10, skip_first=False, color="#333333"):
    results = []
    rgb = _rgb(color)
    for i, f in enumerate(files):
        doc = _open(f)
        total = doc.page_count
        for p in range(total):
            ctx.check()
            if skip_first and p == 0:
                continue
            page = doc[p]
            r = page.rect
            n = p + int(start) - (1 if skip_first else 0)
            label = template.replace("{n}", str(n)).replace("{total}", str(total - (1 if skip_first else 0) + int(start) - 1))
            w = pymupdf.get_text_length(label, fontname="helv", fontsize=float(size))
            m = 28
            vert, horiz = position.lower().split()
            y = r.y0 + m if vert == "top" else r.y1 - m + float(size) / 2
            x = {"left": r.x0 + m, "right": r.x1 - m - w}.get(horiz, r.x0 + (r.width - w) / 2)
            page.insert_text(pymupdf.Point(x, y), label, fontsize=float(size), fontname="helv", color=rgb, overlay=True)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_numbered", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def protect(files, out_dir, ctx: Ctx, password="", owner_password="", allow_print=True, allow_copy=True, allow_edit=False):
    import pikepdf

    if len(password) < 1:
        raise ValueError("Enter a password")
    results = []
    perms = pikepdf.Permissions(
        print_lowres=allow_print, print_highres=allow_print, extract=allow_copy, accessibility=True,
        modify_annotation=allow_edit, modify_assembly=allow_edit, modify_form=allow_edit, modify_other=allow_edit,
    )
    for i, f in enumerate(files):
        ctx.check()
        with pikepdf.open(f) as pdf:
            out = unique_path(out_dir, f"{stem(f)}_protected", ".pdf")
            pdf.save(out, encryption=pikepdf.Encryption(user=password, owner=owner_password or password, R=6, allow=perms))
        results.append(out)
        ctx.progress(i + 1, len(files))
    return results


def unlock(files, out_dir, ctx: Ctx, password=""):
    import pikepdf

    results = []
    for i, f in enumerate(files):
        ctx.check()
        try:
            pdf = pikepdf.open(f, password=password)
        except pikepdf.PasswordError:
            raise ValueError(f"Wrong password for {Path(f).name}")
        with pdf:
            out = unique_path(out_dir, f"{stem(f)}_unlocked", ".pdf")
            pdf.save(out)
        results.append(out)
        ctx.progress(i + 1, len(files))
    return results


def to_text(files, out_dir, ctx: Ctx, layout=False):
    results = []
    for i, f in enumerate(files):
        doc = _open(f)
        chunks = []
        for p, page in enumerate(doc):
            ctx.check()
            txt = page.get_text("text", sort=bool(layout))
            chunks.append(f"--- Page {p + 1} ---\n{txt.strip()}\n")
        doc.close()
        out = unique_path(out_dir, stem(f), ".txt")
        Path(out).write_text("\n".join(chunks), encoding="utf-8")
        results.append(out)
        ctx.progress(i + 1, len(files))
    return results


def metadata(files, out_dir, ctx: Ctx, mode="Remove all", title="", author="", subject="", keywords=""):
    results = []
    for i, f in enumerate(files):
        doc = _open(f)
        if mode == "Remove all":
            doc.set_metadata({})
            doc.del_xml_metadata()
        else:
            md = dict(doc.metadata or {})
            for k, v in (("title", title), ("author", author), ("subject", subject), ("keywords", keywords)):
                if v.strip():
                    md[k] = v.strip()
            doc.set_metadata(md)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_meta", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def repair(files, out_dir, ctx: Ctx):
    results = []
    for i, f in enumerate(files):
        ctx.check()
        doc = pymupdf.open(f)
        results.append(_save(doc, unique_path(out_dir, f"{stem(f)}_repaired", ".pdf")))
        ctx.progress(i + 1, len(files))
    return results


def find_soffice():
    dirs = [r"C:\Program Files\LibreOffice\program", r"C:\Program Files (x86)\LibreOffice\program", "/Applications/LibreOffice.app/Contents/MacOS"]
    return find_executable(["soffice", "libreoffice"], dirs)


def office_to_pdf(files, out_dir, ctx: Ctx):
    exe = find_soffice()
    if not exe:
        raise ValueError("LibreOffice isn't installed. Install it from libreoffice.org to convert Office files.")
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    results = []
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryDirectory() as profile, tempfile.TemporaryDirectory() as tmp_out:
        for i, f in enumerate(files):
            ctx.check()
            cmd = [exe, f"-env:UserInstallation={Path(profile).as_uri()}", "--headless", "--convert-to", "pdf", "--outdir", tmp_out, f]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, creationflags=flags)
            produced = Path(tmp_out) / (Path(f).stem + ".pdf")
            if not produced.exists():
                raise ValueError(f"LibreOffice couldn't convert {Path(f).name}: {r.stderr.strip()[:300]}")
            out = unique_path(out_dir, stem(f), ".pdf")
            shutil.move(str(produced), out)
            results.append(out)
            ctx.progress(i + 1, len(files))
    return results
