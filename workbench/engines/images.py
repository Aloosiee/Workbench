from __future__ import annotations

from pathlib import Path

import wb_core

from .common import Cancelled, Ctx, human_size

IMAGE_EXTS = [".jpg", ".jpeg", ".jfif", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico"]

RATIOS = {"1:1": (1, 1), "4:3": (4, 3), "3:2": (3, 2), "16:9": (16, 9), "9:16": (9, 16), "4:5": (4, 5), "3:4": (3, 4), "2:3": (2, 3), "21:9": (21, 9)}

SOCIAL = {
    "Instagram post (1080×1080)": (1080, 1080),
    "Instagram portrait (1080×1350)": (1080, 1350),
    "Instagram / TikTok story (1080×1920)": (1080, 1920),
    "X post (1600×900)": (1600, 900),
    "X header (1500×500)": (1500, 500),
    "LinkedIn post (1200×627)": (1200, 627),
    "LinkedIn banner (1584×396)": (1584, 396),
    "YouTube thumbnail (1280×720)": (1280, 720),
    "YouTube banner (2560×1440)": (2560, 1440),
    "Open Graph image (1200×630)": (1200, 630),
    "Profile picture (400×400)": (400, 400),
}

ROTATE = {"None": 0, "90° clockwise": 90, "180°": 180, "90° counter-clockwise": 270}


def _fmt(value):
    v = (value or "").lower()
    return None if v in ("", "keep", "keep original", "same") else v


def _run(fn, files, ctx: Ctx, **kw):
    rows = fn(list(files), progress=lambda d, t: ctx.progress(d, t), **kw)
    outs, before, after, errors = [], 0, 0, 0
    for src, out, err, a, b, w, h in rows:
        if err == "cancelled":
            continue
        if err:
            errors += 1
            ctx.log(f"{Path(src).name}: {err}")
            continue
        outs.append(out)
        before += a
        after += b
    if ctx.cancelled:
        raise Cancelled()
    if outs:
        pct = (100 - after * 100 // before) if before else 0
        ctx.log(f"{len(outs)} image(s): {human_size(before)} → {human_size(after)}" + (f" (−{pct}%)" if pct > 0 else ""))
    if errors and not outs:
        raise ValueError("No images could be processed. See the log.")
    return outs


def process(files, out_dir, ctx, **kw):
    return _run(wb_core.process_images, files, ctx, out_dir=str(out_dir), **kw)


def convert(files, out_dir, ctx, format="jpg", quality=90):
    return process(files, out_dir, ctx, format=format, quality=int(quality))


def compress(files, out_dir, ctx, quality=75, format="Keep original"):
    return process(files, out_dir, ctx, format=_fmt(format), quality=int(quality), png_optimize=True, suffix="_min")


def resize(files, out_dir, ctx, mode="By percentage", percent=50, width=1920, height=1080, keep_aspect=True, allow_upscale=False, quality=90):
    if mode == "By percentage":
        return process(files, out_dir, ctx, scale=float(percent) / 100, quality=int(quality), allow_upscale=True, suffix="_resized")
    return process(files, out_dir, ctx, width=int(width) or None, height=int(height) or None, keep_aspect=bool(keep_aspect), allow_upscale=bool(allow_upscale) or not keep_aspect, quality=int(quality), suffix="_resized")


def crop(files, out_dir, ctx, mode="Aspect ratio", ratio="1:1", x=0, y=0, width=1000, height=1000, quality=92):
    if mode == "Aspect ratio":
        return process(files, out_dir, ctx, crop_ratio=RATIOS[ratio], quality=int(quality), suffix="_crop")
    return process(files, out_dir, ctx, crop=(int(x), int(y), int(width), int(height)), quality=int(quality), suffix="_crop")


def rotate(files, out_dir, ctx, rotate="90° clockwise", flip_h=False, flip_v=False, quality=95):
    return process(files, out_dir, ctx, rotate=ROTATE[rotate], flip_h=bool(flip_h), flip_v=bool(flip_v), quality=int(quality), suffix="_rotated")


def social(files, out_dir, ctx, preset="Instagram post (1080×1080)", format="jpg", quality=90):
    w, h = SOCIAL[preset]
    from math import gcd

    g = gcd(w, h)
    return process(files, out_dir, ctx, crop_ratio=(w // g, h // g), width=w, height=h, keep_aspect=False, allow_upscale=True, format=_fmt(format), quality=int(quality), suffix=f"_{w}x{h}")


def batch(files, out_dir, ctx, format="webp", quality=80, max_width=1920, max_height=1920):
    return process(files, out_dir, ctx, format=_fmt(format), quality=int(quality), width=int(max_width) or None, height=int(max_height) or None, keep_aspect=True, allow_upscale=False, png_optimize=True)


def strip(files, out_dir, ctx, keep_orientation=True):
    return _run(wb_core.strip_metadata, files, ctx, out_dir=str(out_dir), keep_orientation=bool(keep_orientation))
