from __future__ import annotations

from copy import deepcopy

LEVELS = [round(i / 15, 4) for i in range(16)]
MAX_SAMPLES = 8

DEFAULTS = {
    "color": {"downsample": "bicubic", "ppi": 150, "above": 225, "compression": "jpeg", "quality": 70},
    "gray": {"downsample": "bicubic", "ppi": 150, "above": 225, "compression": "jpeg", "quality": 70},
    "mono": {"downsample": "off", "ppi": 300, "above": 450, "compression": "keep"},
    "compress_streams": True,
    "subset_fonts": True,
    "grayscale": False,
    "strip_metadata": False,
    "strip_thumbnails": True,
    "strip_attachments": False,
    "strip_javascript": False,
}

PRESETS = {
    "Screen (72 ppi, smallest)": (72, 40),
    "Ebook (150 ppi)": (150, 65),
    "Print (300 ppi)": (300, 85),
}


def preset(name):
    s = deepcopy(DEFAULTS)
    if name == "Lossless (no image changes)":
        for k in ("color", "gray"):
            s[k]["downsample"] = "off"
            s[k]["compression"] = "keep"
        return s
    ppi, q = PRESETS[name]
    for k in ("color", "gray"):
        s[k].update(ppi=ppi, above=int(ppi * 1.5), quality=q)
    return s


LADDER = [(None, 90), (None, 84), (None, 78), (None, 72), (None, 66), (250, 66), (220, 64), (200, 62),
          (180, 60), (160, 58), (145, 55), (130, 52), (115, 48), (100, 45), (86, 40), (72, 35)]


def level_params(t):
    ppi, q = LADDER[int(round(min(max(t, 0.0), 1.0) * (len(LADDER) - 1)))]
    return ppi, (int(ppi * 1.1) if ppi else None), q


def level_settings(t):
    ppi, above, q = level_params(t)
    s = deepcopy(DEFAULTS)
    for k in ("color", "gray"):
        if ppi is None:
            s[k].update(downsample="off", compression="jpeg", quality=q)
        else:
            s[k].update(downsample="bicubic", ppi=ppi, above=above, compression="jpeg", quality=q)
    return s


def describe(t):
    ppi, _, q = level_params(t)
    res = "full resolution" if ppi is None else f"up to {ppi} ppi"
    return f"images at {res}, JPEG quality {q}"
