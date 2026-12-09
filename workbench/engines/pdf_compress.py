from __future__ import annotations

import io
import math
import os
import shutil
import zlib
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter

from .common import Ctx, human_size, stem, unique_path
from .compress_settings import DEFAULTS, LEVELS, MAX_SAMPLES, describe, level_settings

Image.MAX_IMAGE_PIXELS = None

RESAMPLE = {"bicubic": Image.BICUBIC, "average": Image.BOX, "subsample": Image.NEAREST}
FG_FACTOR = 3
AUTO_JPX_MAX_PX = 4_000_000
TILE = 512
TILE_SPOTS = [(x, y) for y in (0.04, 0.5, 0.96) for x in (0.04, 0.5, 0.96)]


def _key(doc, xref, k):
    t, v = doc.xref_get_key(xref, k)
    return v if t != "null" else None


def _components(doc, cs):
    cs = (cs or "").strip()
    if not cs or cs == "null":
        return None
    if cs.endswith(" R") and cs.split()[0].isdigit():
        obj = doc.xref_object(int(cs.split()[0]), compressed=True)
        if obj.startswith("[") or obj.startswith("/"):
            return _components(doc, obj)
        return None
    if cs.startswith("/"):
        return {"/DeviceGray": 1, "/CalGray": 1, "/G": 1, "/DeviceRGB": 3, "/CalRGB": 3, "/RGB": 3, "/Lab": 3, "/DeviceCMYK": 4, "/CMYK": 4}.get(cs.split()[0])
    parts = cs.strip("[] ").split()
    if not parts:
        return None
    head = parts[0]
    if head == "/ICCBased" and len(parts) >= 2 and parts[1].isdigit():
        n = doc.xref_get_key(int(parts[1]), "N")
        return int(n[1]) if n[0] == "int" else None
    if head in ("/Indexed", "/I"):
        return 3
    if head in ("/Separation", "/DeviceN"):
        return -1
    if head == "/CalGray":
        return 1
    if head in ("/CalRGB", "/Lab"):
        return 3
    return None


def _match_rects(items, rects):
    out = {}
    rects = sorted(rects, key=lambda r: -(r[2] - r[0]) * (r[3] - r[1]))
    if len(items) == 1:
        if rects:
            out[items[0][0]] = rects[0]
        return out
    free = list(rects)

    def aspect_err(a, r):
        ra = max((r[2] - r[0]) / max(r[3] - r[1], 1e-6), 1e-6)
        return min(abs(math.log(max(a, 1e-6) / ra)), abs(math.log(max(1 / a, 1e-6) / ra)))

    for xref, w, h in sorted(items, key=lambda i: -i[1] * i[2]):
        if not free:
            break
        a = w / h if h else 1
        best = min(free, key=lambda r: aspect_err(a, r))
        out[xref] = best
        free.remove(best)
    return out


def scan(doc, ctx: Ctx = None, progress_share=1.0):
    ppi = {}
    n = doc.page_count
    for i, page in enumerate(doc):
        if ctx:
            ctx.check()
        try:
            items = {}
            for it in page.get_images(full=True):
                if it[0] > 0 and it[2] and it[3]:
                    items[it[0]] = (it[0], it[2], it[3])
            if items:
                rects = [r for kind, r in page.get_bboxlog() if kind in ("fill-image", "fill-imagemask") and r[2] - r[0] > 0.5 and r[3] - r[1] > 0.5]
                for x, r in _match_rects(list(items.values()), rects).items():
                    _, w, h = items[x]
                    area_in = (r[2] - r[0]) * (r[3] - r[1]) / (72 * 72)
                    p = math.sqrt(w * h / area_in) if area_in > 0 else None
                    if p:
                        ppi[x] = min(ppi.get(x, p), p)
        except Exception:
            pass
        if ctx and (i % 5 == 0 or i == n - 1):
            ctx.progress(int((i + 1) * 1000 * progress_share / n), 1000)

    xrefs = []
    smask_of = {}
    for x in range(1, doc.xref_length()):
        try:
            if _key(doc, x, "Subtype") != "/Image":
                continue
        except Exception:
            continue
        xrefs.append(x)
        sm = _key(doc, x, "SMask")
        if sm and sm.endswith(" R"):
            smask_of[int(sm.split()[0])] = x

    out = []
    for x in xrefs:
        try:
            w = int(_key(doc, x, "Width") or 0)
            h = int(_key(doc, x, "Height") or 0)
            bpc = int(_key(doc, x, "BitsPerComponent") or 8)
            lt, lv = doc.xref_get_key(x, "Length")
            stored = int(lv) if lt == "int" else len(doc.xref_stream_raw(x) or b"")
        except Exception:
            continue
        is_stencil = (_key(doc, x, "ImageMask") or "") == "true"
        color_key = (_key(doc, x, "Mask") or "").startswith("[")
        filt = (_key(doc, x, "Filter") or "").strip("[] ").split(" ")[0]
        n = _components(doc, _key(doc, x, "ColorSpace"))
        sm = _key(doc, x, "SMask")
        smask = int(sm.split()[0]) if sm and sm.endswith(" R") else None
        role = "plain"
        if x in smask_of:
            role = "mask" if bpc == 1 else "softmask"
        if is_stencil or (bpc == 1 and n in (1, None)):
            kind = "mono"
        elif n == 1:
            kind = "gray"
        elif n in (3, 4):
            kind = "color"
        else:
            kind = "other"
        skip = role == "softmask" or color_key or kind == "other" or w * h < 64 * 64 or is_stencil
        out.append({"xref": x, "w": w, "h": h, "kind": kind, "bytes": stored, "ppi": ppi.get(x) or ppi.get(smask_of.get(x)),
                    "skip": skip, "mask": is_stencil, "role": role, "smask": smask, "filter": filt, "bpc": bpc, "n": n,
                    "decode": _key(doc, x, "Decode") is not None})
    by = {i["xref"]: i for i in out}
    for i in out:
        if i["smask"] and i["smask"] in by and by[i["smask"]]["bpc"] == 1 and i["kind"] in ("color", "gray"):
            i["role"] = "fg"
    return out


def _opts_for(settings, img):
    kind = img["kind"]
    o = dict(settings[kind])
    if kind != "mono" and settings.get("grayscale") and o.get("compression") == "keep":
        o["compression"] = "jpeg"
    if img["role"] == "fg" and settings.get("text_layers", True) and o.get("downsample", "off") != "off":
        o["ppi"] = max(12, int(o["ppi"] / FG_FACTOR))
        o["above"] = max(o["ppi"] + 1, int(o["above"] / FG_FACTOR))
    return o


def _target_scale(img, opts):
    if opts.get("downsample", "off") == "off" or not img["ppi"]:
        return 1.0
    if img["ppi"] > opts["above"]:
        return max(min(opts["ppi"] / img["ppi"], 1.0), 0.005)
    return 1.0


def _plan(img, settings):
    if img["skip"]:
        return None
    opts = _opts_for(settings, img)
    scale = _target_scale(img, opts)
    to_gray = img["kind"] == "color" and settings.get("grayscale")
    if opts.get("compression") == "keep" and scale >= 0.999 and not to_gray:
        return None
    return opts, scale, to_gray


def _fast_source(doc, img):
    if img["decode"] or img["filter"] not in ("/DCTDecode", "/JPXDecode") or img["kind"] not in ("color", "gray"):
        return None
    if img["filter"] == "/DCTDecode" and img["n"] == 4:
        return None
    try:
        return doc.xref_stream_raw(img["xref"])
    except Exception:
        return None


def _pil_open(data, filt, scale, shrink):
    im = Image.open(io.BytesIO(data))
    if shrink and filt == "/JPXDecode" and scale < 0.5:
        im.reduce = max(0, min(5, int(math.floor(math.log2(1 / scale)))))
    elif shrink and filt == "/DCTDecode" and scale < 0.5:
        im.draft(im.mode, (max(1, int(im.width * scale)), max(1, int(im.height * scale))))
    im.load()
    return im


def _pil_decode(data, filt, kind, to_gray, scale):
    try:
        im = _pil_open(data, filt, scale, True)
    except Exception:
        im = _pil_open(data, filt, scale, False)
    if im.mode not in ("RGB", "L"):
        if im.mode in ("RGBA", "LA", "P", "I;16", "I;16B", "I"):
            im = im.convert("L" if im.mode in ("LA", "I;16", "I;16B", "I") else "RGB")
        else:
            raise ValueError(f"unsupported mode {im.mode}")
    if kind == "gray" or to_gray:
        im = im.convert("L")
    return im


def _decode(doc, xref, kind, to_gray):
    pix = pymupdf.Pixmap(doc, xref)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    if kind == "mono" or to_gray or (pix.colorspace and pix.colorspace.n == 1):
        if not pix.colorspace or pix.colorspace.n != 1:
            pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
        mode = "L"
    else:
        if not pix.colorspace or pix.colorspace.n != 3:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        mode = "RGB"
    return Image.frombytes(mode, (pix.width, pix.height), pix.samples)


def _jpx_db(q):
    return 22 + 0.2 * q


def _g4(im1):
    b = io.BytesIO()
    im1.save(b, "TIFF", compression="group4", tiffinfo={278: im1.height})
    b.seek(0)
    t = Image.open(b)
    data = b.getvalue()
    return b"".join(data[o:o + c] for o, c in zip(t.tag_v2[273], t.tag_v2[279]))


def _resize(im, size, opts, darken):
    if size == im.size:
        return im.copy()
    method = RESAMPLE.get(opts.get("downsample"), Image.BICUBIC)
    if darken and im.width > size[0] * 2:
        mid = (min(im.width, size[0] * 3), min(im.height, size[1] * 3))
        im = im.resize(mid, Image.BOX).filter(ImageFilter.MinFilter(3))
        method = Image.BOX
    return im.resize(size, method)


def _encode(im, kind, opts, size, darken=False):
    im = _resize(im, size, opts, darken)
    if kind == "mono":
        im1 = im.point(lambda v: 255 if v >= 128 else 0).convert("1")
        if opts.get("compression") == "g4":
            return _g4(im1), "/CCITTFaxDecode", im1.size, "/DeviceGray", 1, f"<</K -1/Columns {im1.width}/Rows {im1.height}/BlackIs1 true>>"
        return zlib.compress(im1.tobytes(), 9), "/FlateDecode", im1.size, "/DeviceGray", 1, None
    cs = "/DeviceGray" if im.mode == "L" else "/DeviceRGB"
    comp = opts.get("compression", "jpeg")
    if comp == "zip":
        return zlib.compress(im.tobytes(), 9), "/FlateDecode", im.size, cs, 8, None
    q = int(opts.get("quality", 70))
    best = None
    if comp in ("jpeg", "auto", "keep"):
        b = io.BytesIO()
        im.save(b, "JPEG", quality=q, optimize=True)
        best = (b.getvalue(), "/DCTDecode")
    if comp == "jpx" or (comp == "auto" and im.width * im.height <= AUTO_JPX_MAX_PX):
        b = io.BytesIO()
        im.save(b, "JPEG2000", quality_mode="dB", quality_layers=[_jpx_db(q)], irreversible=True, no_jp2=True)
        if best is None or len(b.getvalue()) < len(best[0]):
            best = (b.getvalue(), "/JPXDecode")
    return best[0], best[1], im.size, cs, 8, None


def _write(doc, img, data, filt, size, cs, bpc, parms):
    xref = img["xref"]
    doc.update_stream(xref, data, compress=False)
    doc.xref_set_key(xref, "Filter", filt)
    doc.xref_set_key(xref, "Width", str(size[0]))
    doc.xref_set_key(xref, "Height", str(size[1]))
    doc.xref_set_key(xref, "BitsPerComponent", str(bpc))
    doc.xref_set_key(xref, "DecodeParms", parms or "null")
    doc.xref_set_key(xref, "Decode", "null")
    doc.xref_set_key(xref, "ColorSpace", cs)
    if filt == "/JPXDecode":
        doc.xref_set_key(xref, "SMaskInData", "null")


def _out_size(img, scale):
    return max(1, round(img["w"] * scale)), max(1, round(img["h"] * scale))


def _job(src, img, opts, scale, to_gray, kind):
    im = _pil_decode(src, img["filter"], img["kind"], to_gray, scale) if isinstance(src, bytes) else src
    return _encode(im, kind, opts, _out_size(img, scale), darken=img["role"] == "fg" and scale < 0.5)


def process_images(doc, images, settings, ctx: Ctx = None, base=0.0, share=1.0):
    jobs = [(img, _plan(img, settings)) for img in images]
    jobs = [(img, p) for img, p in jobs if p]
    if not jobs:
        return 0, 0
    workers = max(1, min(os.cpu_count() or 2, 8))
    saved = changed = 0
    with ThreadPoolExecutor(workers) as pool:
        pending = []

        def drain(limit):
            nonlocal saved, changed
            while len(pending) > limit:
                img, fut = pending.pop(0)
                try:
                    data, filt, size, cs, bpc, parms = fut.result()
                except Exception:
                    continue
                if len(data) < img["bytes"] * 0.97:
                    _write(doc, img, data, filt, size, cs, bpc, parms)
                    saved += img["bytes"] - len(data)
                    changed += 1

        for i, (img, (opts, scale, to_gray)) in enumerate(jobs):
            if ctx:
                ctx.check()
            kind = "gray" if (to_gray and img["kind"] == "color") else img["kind"]
            src = _fast_source(doc, img)
            if src is None:
                try:
                    src = _decode(doc, img["xref"], img["kind"], to_gray)
                except Exception:
                    continue
            pending.append((img, pool.submit(_job, src, img, opts, scale, to_gray, kind)))
            drain(workers * 3)
            if ctx:
                ctx.progress(int((base + share * (i + 1) / len(jobs)) * 1000), 1000)
        drain(0)
    return changed, saved


def _finish(doc, settings, out_path):
    if settings.get("subset_fonts"):
        try:
            doc.subset_fonts()
        except Exception:
            pass
    scrub = {k: False for k in ("attached_files", "clean_pages", "embedded_files", "hidden_text", "javascript", "metadata", "redactions",
                                "remove_links", "reset_fields", "reset_responses", "thumbnails", "xml_metadata")}
    scrub["thumbnails"] = bool(settings.get("strip_thumbnails"))
    scrub["metadata"] = scrub["xml_metadata"] = bool(settings.get("strip_metadata"))
    scrub["embedded_files"] = scrub["attached_files"] = bool(settings.get("strip_attachments"))
    scrub["javascript"] = bool(settings.get("strip_javascript"))
    if any(scrub.values()):
        try:
            doc.scrub(**scrub)
        except Exception:
            pass
    z = bool(settings.get("compress_streams", True))
    part = out_path + ".wbpart"
    doc.save(part, garbage=3, deflate=z, deflate_images=z, deflate_fonts=z, use_objstms=1 if z else 0)
    os.replace(part, out_path)
    return os.path.getsize(out_path)


def _open(path):
    doc = pymupdf.open(path)
    if doc.needs_pass:
        doc.close()
        raise ValueError(f"{Path(path).name} is password protected. Unlock it first.")
    return doc


def compress_file(path, out_path, settings, ctx: Ctx = None, base=0.0, share=1.0, images=None):
    doc = _open(path)
    try:
        if images is None:
            images = scan(doc)
        process_images(doc, images, settings, ctx, base, share * 0.9)
        return _finish(doc, settings, out_path)
    finally:
        doc.close()


def _group(img):
    p = img["ppi"]
    return (img["kind"], img["role"], round(math.log2(p) * 2) if p else None)


def _estimate_new(im, img, opts, scale):
    kind = img["kind"]
    size = _out_size(img, scale)
    darken = img["role"] == "fg" and scale < 0.5
    w, h = im.size
    if w * h <= 3_000_000 or kind == "mono":
        return len(_encode(im, kind, opts, size, darken)[0])
    src = min(max(16, int(math.ceil(TILE / scale))), w, h)
    tile_out = (max(1, round(src * scale)), max(1, round(src * scale)))
    flat = Image.new(im.mode, (src, src), 255 if im.mode == "L" else (255, 255, 255))
    over = len(_encode(flat, kind, opts, tile_out, False)[0])
    total_b = 0
    for fx, fy in TILE_SPOTS:
        x0, y0 = int(fx * (w - src)), int(fy * (h - src))
        total_b += max(len(_encode(im.crop((x0, y0, x0 + src, y0 + src)), kind, opts, tile_out, darken)[0]) - over * 0.8, 0)
    covered = len(TILE_SPOTS) * src * src
    return total_b * (w * h) / covered + over


def analyze(files, out_dir, ctx: Ctx):
    path = files[0]
    doc = _open(path)
    try:
        size = os.path.getsize(path)
        images = scan(doc, ctx, 0.2)
        work = [i for i in images if not i["skip"]]
        groups = {}
        for i in work:
            groups.setdefault(_group(i), []).append(i)
        order = sorted(groups.items(), key=lambda kv: -sum(i["bytes"] for i in kv[1]))
        samples = []
        per = max(2, MAX_SAMPLES // max(1, len(order)))
        for key, members in order:
            ranked = sorted(members, key=lambda i: i["bytes"])
            step = max(1, len(ranked) // per)
            picks = ranked[step // 2::step][:per] or ranked[:1]
            samples += [(key, m) for m in picks]
            if len(samples) >= MAX_SAMPLES:
                break
        ratios = {}
        level_sets = [(t, level_settings(t)) for t in LEVELS]
        with ThreadPoolExecutor(max(1, min(os.cpu_count() or 2, 8))) as pool:
            for si, (key, img) in enumerate(samples):
                ctx.check()
                try:
                    im = _decode(doc, img["xref"], img["kind"], False)
                except Exception:
                    continue
                futs = []
                for t, st in level_sets:
                    plan = _plan(img, st)
                    if plan is None:
                        futs.append((t, None))
                        continue
                    opts, scale, _ = plan
                    futs.append((t, pool.submit(_estimate_new, im, img, opts, scale)))
                for t, f in futs:
                    new = img["bytes"]
                    if f is not None:
                        try:
                            est = f.result()
                            if est < img["bytes"] * 0.97:
                                new = est
                        except Exception:
                            pass
                    acc = ratios.setdefault(str(key), {}).setdefault(t, [0.0, 0.0])
                    acc[0] += new
                    acc[1] += img["bytes"]
                ctx.progress(200 + int(800 * (si + 1) / max(len(samples), 1)), 1000)
        r = {k: {t: (v[0] / v[1] if v[1] else 1.0) for t, v in by_t.items()} for k, by_t in ratios.items()}
        ctx.progress(1000, 1000)
        a = {"path": path, "size": size, "pages": doc.page_count, "images": images, "ratios": r,
             "image_bytes": sum(i["bytes"] for i in images), "compressible": sum(i["bytes"] for i in work)}
        a["curve"] = curve(a)
        return a
    finally:
        doc.close()


def _ratio(a, img, t):
    r = a["ratios"]
    key = _group(img)
    if str(key) in r:
        return r[str(key)].get(t, 1.0)
    prefix = str(key[:2])[:-1]
    close = [k for k in r if k.startswith(prefix)]
    if close:
        vals = [r[k].get(t, 1.0) for k in close]
        return sum(vals) / len(vals)
    return 1.0


def predict(analysis, t):
    total = analysis["size"]
    for img in analysis["images"]:
        if not img["skip"]:
            total -= img["bytes"] * (1 - _ratio(analysis, img, t))
    return max(int(total), 1)


def curve(analysis):
    pts, best = [], None
    for t in LEVELS:
        p = predict(analysis, t)
        best = p if best is None else min(best, p)
        pts.append((t, best))
    return pts


def solve(analysis, target):
    for t, size in curve(analysis):
        if size <= target:
            return t
    return 1.0


def _copy_original(path, out, ctx, before):
    shutil.copyfile(path, out)
    ctx.log(f"{Path(path).name}: already as small as these settings allow, kept the original ({human_size(before)})")


def compress(files, out_dir, ctx: Ctx, mode="settings", settings=None, target_mb=None, target_pct=None, analysis=None):
    results = []
    n = len(files)
    for fi, path in enumerate(files):
        ctx.check()
        before = os.path.getsize(path)
        out = unique_path(out_dir, f"{stem(path)}_compressed", ".pdf")
        base, share = fi / n, 1 / n
        if mode == "target":
            target = int(target_mb * 1024 * 1024) if target_mb else int(before * (target_pct or 50) / 100)
            a = analysis if (analysis and analysis.get("path") == path and n == 1 and "ratios" in analysis) else None
            if a is None:
                ctx.log(f"{Path(path).name}: estimating sizes…")
                sub = Ctx(on_progress=lambda d, t: ctx.progress(int((base + share * 0.2 * d / max(t, 1)) * 1000), 1000), on_log=ctx.log, cancel_flag=lambda: ctx.cancelled)
                a = analyze([path], out_dir, sub)
                b2, s2 = base + share * 0.2, share * 0.8
            else:
                b2, s2 = base, share
            pts = curve(a)
            t = solve(a, target)
            floor = pts[-1][1]
            if target < floor:
                ctx.log(f"{Path(path).name}: the smallest this file can get is about {human_size(floor)}, so aiming for that")
            ctx.log(f"{Path(path).name}: using {describe(t)}")
            size = compress_file(path, out, level_settings(t), ctx, b2, s2 * (0.6 if t < 1 else 1), a["images"])
            tries = 0
            while size > target and t < 1.0 and tries < 3:
                tries += 1
                predicted = predict(a, t)
                t2 = solve(a, target * predicted / max(size, 1))
                t2 = min(1.0, max(t2, min((x for x in LEVELS if x > t), default=1.0)))
                ctx.log(f"{Path(path).name}: came out at {human_size(size)}, trying again with {describe(t2)}")
                t = t2
                size = compress_file(path, out, level_settings(t), ctx, b2 + s2 * 0.6, s2 * 0.4, a["images"])
            if size >= before:
                _copy_original(path, out, ctx, before)
            else:
                hit = "under target" if size <= target else f"target was {human_size(target)}, this is as small as it gets"
                ctx.log(f"{Path(path).name}: {human_size(before)} → {human_size(size)} (−{100 - size * 100 // before}%, {hit})")
        else:
            s = deepcopy(DEFAULTS)
            for k, v in (settings or {}).items():
                if isinstance(v, dict):
                    s[k].update(v)
                else:
                    s[k] = v
            size = compress_file(path, out, s, ctx, base, share)
            if size >= before:
                _copy_original(path, out, ctx, before)
            else:
                ctx.log(f"{Path(path).name}: {human_size(before)} → {human_size(size)} (−{100 - size * 100 // before}%)")
        results.append(out)
        ctx.progress(int((fi + 1) / n * 1000), 1000)
    return results
