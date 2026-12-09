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
from PIL import Image

from .common import Ctx, human_size, stem, unique_path
from .compress_settings import DEFAULTS, LADDER, LEVELS, MAX_SAMPLES, PRESETS, describe, level_params, level_settings, preset

Image.MAX_IMAGE_PIXELS = None

RESAMPLE = {"bicubic": Image.BICUBIC, "average": Image.BOX, "subsample": Image.NEAREST}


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
    inner = cs.strip("[] ")
    parts = inner.split()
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
    if head in ("/CalGray",):
        return 1
    if head in ("/CalRGB", "/Lab"):
        return 3
    return None


def _key(doc, xref, k):
    t, v = doc.xref_get_key(xref, k)
    return v if t != "null" else None


def _match_rects(items, rects):
    out = {}
    rects = sorted(rects, key=lambda r: -(r[2] - r[0]) * (r[3] - r[1]))
    if len(items) == 1:
        if rects:
            out[items[0][0]] = rects[0]
        return out
    free = list(rects)
    for xref, w, h in sorted(items, key=lambda i: -i[1] * i[2]):
        if not free:
            break
        a = w / h if h else 1
        best = min(free, key=lambda r: min(abs(math.log(max(a, 1e-6) / max((r[2] - r[0]) / max(r[3] - r[1], 1e-6), 1e-6))),
                                           abs(math.log(max(1 / a, 1e-6) / max((r[2] - r[0]) / max(r[3] - r[1], 1e-6), 1e-6)))))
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

    smask_targets = set()
    images = []
    for x in range(1, doc.xref_length()):
        try:
            if _key(doc, x, "Subtype") != "/Image":
                continue
        except Exception:
            continue
        sm = _key(doc, x, "SMask")
        if sm and sm.endswith(" R"):
            smask_targets.add(int(sm.split()[0]))
        images.append(x)

    out = []
    for x in images:
        try:
            w = int(_key(doc, x, "Width") or 0)
            h = int(_key(doc, x, "Height") or 0)
            bpc = int(_key(doc, x, "BitsPerComponent") or 8)
            lt, lv = doc.xref_get_key(x, "Length")
            stored = int(lv) if lt == "int" else len(doc.xref_stream_raw(x) or b"")
        except Exception:
            continue
        is_mask = (_key(doc, x, "ImageMask") or "") == "true"
        color_key = (_key(doc, x, "Mask") or "").startswith("[")
        n = _components(doc, _key(doc, x, "ColorSpace"))
        if is_mask or (bpc == 1 and n == 1):
            kind = "mono"
        elif n == 1:
            kind = "gray"
        elif n in (3, 4):
            kind = "color"
        else:
            kind = "other"
        skip = x in smask_targets or color_key or kind == "other" or w * h < 64 * 64 or (is_mask and kind == "mono")
        out.append({"xref": x, "w": w, "h": h, "kind": kind, "bytes": stored, "ppi": ppi.get(x), "skip": skip, "mask": is_mask})
    return out


def _target_scale(img, opts):
    if opts.get("downsample", "off") == "off" or not img["ppi"]:
        return 1.0
    if img["ppi"] > opts["above"]:
        return max(min(opts["ppi"] / img["ppi"], 1.0), 0.01)
    return 1.0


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


def _encode(im, kind, opts, scale):
    if scale < 0.999:
        size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
        im = im.resize(size, RESAMPLE.get(opts.get("downsample"), Image.BICUBIC))
    else:
        im = im.copy()
    if kind == "mono":
        im = im.point(lambda v: 255 if v >= 128 else 0).convert("1")
        raw = im.tobytes()
        return zlib.compress(raw, 9), "/FlateDecode", im.size, "/DeviceGray", 1
    cs = "/DeviceGray" if im.mode == "L" else "/DeviceRGB"
    if opts.get("compression") == "zip":
        return zlib.compress(im.tobytes(), 9), "/FlateDecode", im.size, cs, 8
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=int(opts.get("quality", 70)), optimize=True)
    return buf.getvalue(), "/DCTDecode", im.size, cs, 8


def _write(doc, xref, data, filt, size, cs, bpc, was_mask):
    doc.update_stream(xref, data, compress=False)
    doc.xref_set_key(xref, "Filter", filt)
    doc.xref_set_key(xref, "Width", str(size[0]))
    doc.xref_set_key(xref, "Height", str(size[1]))
    doc.xref_set_key(xref, "BitsPerComponent", str(bpc))
    doc.xref_set_key(xref, "DecodeParms", "null")
    doc.xref_set_key(xref, "Decode", "[1 0]" if (was_mask and bpc == 1) else "null")
    if not was_mask:
        doc.xref_set_key(xref, "ColorSpace", cs)


def _opts_for(settings, kind):
    o = dict(settings[kind])
    if kind != "mono" and settings.get("grayscale") and o.get("compression") == "keep":
        o["compression"] = "jpeg"
    return o


def _plan(img, settings):
    if img["skip"]:
        return None
    kind = img["kind"]
    opts = _opts_for(settings, kind)
    scale = _target_scale(img, opts)
    to_gray = kind == "color" and settings.get("grayscale")
    if opts.get("compression") == "keep" and scale >= 0.999 and not to_gray:
        return None
    if kind == "mono" and img["mask"]:
        return None
    return opts, scale, to_gray


def process_images(doc, images, settings, ctx: Ctx = None, base=0.0, share=1.0):
    jobs = [(img, _plan(img, settings)) for img in images]
    jobs = [(img, p) for img, p in jobs if p]
    saved = 0
    if not jobs:
        return 0, 0
    workers = max(1, min(os.cpu_count() or 2, 8))
    changed = 0
    with ThreadPoolExecutor(workers) as pool:
        pending = []

        def drain(limit):
            nonlocal saved, changed
            while len(pending) > limit:
                img, fut = pending.pop(0)
                try:
                    data, filt, size, cs, bpc = fut.result()
                except Exception:
                    continue
                if len(data) < img["bytes"] * 0.97:
                    _write(doc, img["xref"], data, filt, size, cs, bpc, img["mask"])
                    saved += img["bytes"] - len(data)
                    changed += 1

        for i, (img, (opts, scale, to_gray)) in enumerate(jobs):
            if ctx:
                ctx.check()
            try:
                im = _decode(doc, img["xref"], img["kind"], to_gray)
            except Exception:
                continue
            kind = "gray" if (to_gray and img["kind"] == "color") else img["kind"]
            pending.append((img, pool.submit(_encode, im, kind, opts, scale)))
            drain(workers * 2)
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


TILE = 512
TILE_SPOTS = [(x, y) for y in (0.04, 0.5, 0.96) for x in (0.04, 0.5, 0.96)]
_overheads = {}


def _overhead(kind, opts):
    key = (kind, opts.get("compression"), opts.get("quality"))
    if key not in _overheads:
        mode = "L" if kind == "gray" else "RGB"
        _overheads[key] = len(_encode(Image.new(mode, (8, 8), 255 if mode == "L" else (255, 255, 255)), kind, opts, 1.0)[0])
    return _overheads[key]


def _estimate(im, kind, opts, scale):
    w, h = im.size
    out_px = w * h * scale * scale
    if w * h <= 3_000_000:
        return len(_encode(im, kind, opts, scale)[0]), out_px
    src = min(max(16, int(math.ceil(TILE / scale))), w, h)
    over = _overhead(kind, opts)
    total_b = total_px = 0
    for fx, fy in TILE_SPOTS:
        x0, y0 = int(fx * (w - src)), int(fy * (h - src))
        tile = im.crop((x0, y0, x0 + src, y0 + src))
        total_b += max(len(_encode(tile, kind, opts, scale)[0]) - over, 0)
        total_px += (src * scale) ** 2
    return total_b / total_px * out_px + over, out_px


def analyze(files, out_dir, ctx: Ctx):
    path = files[0]
    doc = _open(path)
    try:
        size = os.path.getsize(path)
        images = scan(doc, ctx, 0.3)
        work = [i for i in images if not i["skip"] and i["kind"] in ("color", "gray")]
        image_bytes = sum(i["bytes"] for i in images)
        curves = {}
        if work:
            ranked = sorted(work, key=lambda i: i["bytes"])
            step = max(1, len(ranked) // MAX_SAMPLES)
            samples = ranked[::step][-MAX_SAMPLES:]
            if ranked[-1] not in samples:
                samples[-1] = ranked[-1]
            acc = {}
            with ThreadPoolExecutor(max(1, min(os.cpu_count() or 2, 8))) as pool:
                for si, img in enumerate(samples):
                    ctx.check()
                    try:
                        im = _decode(doc, img["xref"], img["kind"], False)
                    except Exception:
                        continue
                    futs = []
                    for t in LEVELS:
                        st = level_settings(t)[img["kind"]]
                        scale = _target_scale(img, st)
                        futs.append((t, pool.submit(_estimate, im, img["kind"], st, scale)))
                    for t, f in futs:
                        b, out_px = f.result()
                        a = acc.setdefault(img["kind"], {}).setdefault(t, [0, 0.0])
                        a[0] += b
                        a[1] += out_px
                    ctx.progress(300 + int(700 * (si + 1) / len(samples)), 1000)
            for kind, by_t in acc.items():
                curves[kind] = {t: (by_t[t][0] / by_t[t][1] if by_t[t][1] else 0.0) for t in LEVELS if t in by_t}
        ctx.progress(1000, 1000)
        a = {"path": path, "size": size, "pages": doc.page_count, "images": images, "image_bytes": image_bytes, "curves": curves}
        a["curve"] = curve(a)
        a["compressible"] = sum(i["bytes"] for i in work)
        return a
    finally:
        doc.close()


def _bpp(curves, kind, t):
    c = curves.get(kind)
    factor = 1.0
    if not c:
        other = "gray" if kind == "color" else "color"
        c = curves.get(other)
        factor = 2.2 if kind == "color" else 1 / 2.2
    if not c:
        return None
    t = min(c, key=lambda x: abs(x - t))
    return c[t] * factor


def predict(analysis, t):
    total = analysis["size"]
    st = level_settings(t)
    for img in analysis["images"]:
        if img["skip"] or img["kind"] not in ("color", "gray"):
            continue
        bpp = _bpp(analysis["curves"], img["kind"], t)
        if bpp is None:
            continue
        scale = _target_scale(img, st[img["kind"]])
        new = img["w"] * img["h"] * scale * scale * bpp
        if new < img["bytes"] * 0.97:
            total -= img["bytes"] - new
    return max(int(total), 1)


def curve(analysis):
    pts, best = [], None
    for t in LEVELS:
        p = predict(analysis, t)
        best = p if best is None else min(best, p)
        pts.append((t, best))
    return pts


def solve(analysis, target):
    pts = curve(analysis)
    for t, size in pts:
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
            a = analysis if (analysis and analysis.get("path") == path and n == 1) else None
            if a is None:
                ctx.log(f"{Path(path).name}: analyzing images…")
                sub = Ctx(on_progress=lambda d, t: ctx.progress(int((base + share * 0.25 * d / max(t, 1)) * 1000), 1000), on_log=ctx.log, cancel_flag=lambda: ctx.cancelled)
                a = analyze([path], out_dir, sub)
                b2, s2 = base + share * 0.25, share * 0.75
            else:
                b2, s2 = base, share
            t = solve(a, target)
            floor = curve(a)[-1][1]
            if target < floor:
                ctx.log(f"{Path(path).name}: the smallest this file can get is about {human_size(floor)}, so aiming for that")
            ctx.log(f"{Path(path).name}: using {describe(t)}")
            size = compress_file(path, out, level_settings(t), ctx, b2, s2 * (0.6 if t < 1 else 1), a["images"])
            if size > target * 1.03 and t < 1.0:
                predicted = predict(a, t)
                t2 = solve(a, target * predicted / max(size, 1))
                t2 = min(1.0, max(t2, min((x for x in LEVELS if x > t), default=1.0)))
                ctx.log(f"{Path(path).name}: came out at {human_size(size)}, trying once more with {describe(t2)}")
                size = compress_file(path, out, level_settings(t2), ctx, b2 + s2 * 0.6, s2 * 0.4, a["images"])
            if size >= before:
                _copy_original(path, out, ctx, before)
            else:
                hit = "on target" if size <= target * 1.03 else f"target was {human_size(target)}"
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
