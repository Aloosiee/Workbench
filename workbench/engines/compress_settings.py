from __future__ import annotations

from copy import deepcopy

MAX_SAMPLES = 15

DEFAULTS = {
    "color": {"downsample": "bicubic", "ppi": 150, "above": 225, "compression": "jpeg", "quality": 70},
    "gray": {"downsample": "bicubic", "ppi": 150, "above": 225, "compression": "jpeg", "quality": 70},
    "mono": {"downsample": "off", "ppi": 300, "above": 450, "compression": "keep"},
    "text_layers": True,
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
    if name.startswith("Screen"):
        for k in ("color", "gray"):
            s[k]["compression"] = "auto"
        s["mono"].update(downsample="bicubic", ppi=200, above=220, compression="g4")
    return s


LADDER = [
    (None, 90, None, "jpeg"), (None, 84, None, "jpeg"), (None, 78, None, "jpeg"), (None, 72, None, "jpeg"),
    (None, 66, None, "jpeg"), (250, 66, None, "jpeg"), (220, 64, None, "jpeg"), (200, 62, None, "jpeg"),
    (180, 60, None, "jpeg"), (160, 58, None, "jpeg"), (145, 55, None, "jpeg"), (130, 52, None, "auto"),
    (115, 48, None, "auto"), (100, 45, None, "auto"), (86, 40, None, "auto"), (72, 35, None, "auto"),
    (60, 30, 240, "auto"), (50, 26, 200, "auto"), (40, 22, 170, "auto"), (36, 20, 150, "auto"),
]
LEVELS = [round(i / (len(LADDER) - 1), 4) for i in range(len(LADDER))]


def _step(t):
    return LADDER[int(round(min(max(t, 0.0), 1.0) * (len(LADDER) - 1)))]


def level_params(t):
    ppi, q, _, _ = _step(t)
    return ppi, (int(ppi * 1.1) if ppi else None), q


def level_settings(t):
    ppi, q, mono_ppi, enc = _step(t)
    s = deepcopy(DEFAULTS)
    for k in ("color", "gray"):
        if ppi is None:
            s[k].update(downsample="off", compression=enc, quality=q)
        else:
            s[k].update(downsample="bicubic", ppi=ppi, above=int(ppi * 1.1), compression=enc, quality=q)
    if mono_ppi:
        s["mono"].update(downsample="bicubic", ppi=mono_ppi, above=int(mono_ppi * 1.1), compression="g4")
    return s


def describe(t):
    ppi, q, mono_ppi, _ = _step(t)
    res = "full resolution" if ppi is None else f"up to {ppi} ppi"
    text = f"images at {res}, quality {q}"
    if mono_ppi:
        text += f", black-and-white text at {mono_ppi} ppi"
    return text
