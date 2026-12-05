from __future__ import annotations

import colorsys
import math
import re


def parse(text):
    s = text.strip().lower()
    m = re.fullmatch(r"#?([0-9a-f]{3}|[0-9a-f]{6})", s)
    if m:
        h = m.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+).*\)", s)
    if m:
        return tuple(max(0, min(255, int(g))) for g in m.groups())
    m = re.fullmatch(r"hsla?\(\s*([\d.]+)(?:deg)?[,\s]+([\d.]+)%[,\s]+([\d.]+)%.*\)", s)
    if m:
        h, sat, li = (float(g) for g in m.groups())
        r, g, b = colorsys.hls_to_rgb((h % 360) / 360, li / 100, sat / 100)
        return tuple(round(c * 255) for c in (r, g, b))
    m = re.fullmatch(r"oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+)(?:deg)?.*\)", s)
    if m:
        L = float(m.group(1)) / (100 if m.group(2) else 1)
        return oklch_to_rgb(L, float(m.group(3)), float(m.group(4)))
    raise ValueError("Use #hex, rgb(), hsl() or oklch()")


def to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def to_hsl(rgb):
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return round(h * 360), round(s * 100), round(l * 100)


def to_hsv(rgb):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return round(h * 360), round(s * 100), round(v * 100)


def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return max(0, min(255, round(c * 255)))


def to_oklch(rgb):
    r, g, b = (_lin(c) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = (math.copysign(abs(x) ** (1 / 3), x) for x in (l, m, s))
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    C = math.hypot(a, bb)
    H = math.degrees(math.atan2(bb, a)) % 360 if C > 1e-4 else 0.0
    return round(L, 4), round(C, 4), round(H, 1)


def _oklch_linear(L, C, H):
    a = C * math.cos(math.radians(H))
    b = C * math.sin(math.radians(H))
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def oklch_in_gamut(L, C, H):
    lo, hi = 0.0, C
    if all(-1e-4 <= c <= 1.0001 for c in _oklch_linear(L, C, H)):
        return oklch_to_rgb(L, C, H)
    for _ in range(24):
        mid = (lo + hi) / 2
        if all(-1e-4 <= c <= 1.0001 for c in _oklch_linear(L, mid, H)):
            lo = mid
        else:
            hi = mid
    return oklch_to_rgb(L, lo, H)


def oklch_to_rgb(L, C, H):
    a = C * math.cos(math.radians(H))
    b = C * math.sin(math.radians(H))
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return tuple(_gam(c) for c in (r, g, bl))


def luminance(rgb):
    r, g, b = (_lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg):
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def wcag(ratio):
    return {
        "AA normal": ratio >= 4.5,
        "AA large": ratio >= 3.0,
        "AAA normal": ratio >= 7.0,
        "AAA large": ratio >= 4.5,
    }


def formats(rgb):
    h, s, l = to_hsl(rgb)
    hv, sv, v = to_hsv(rgb)
    L, C, H = to_oklch(rgb)
    return {
        "HEX": to_hex(rgb),
        "RGB": "rgb({}, {}, {})".format(*rgb),
        "HSL": f"hsl({h}, {s}%, {l}%)",
        "HSV": f"hsv({hv}, {sv}%, {v}%)",
        "OKLCH": f"oklch({L * 100:.1f}% {C:.3f} {H:.1f})",
    }


def shades(rgb, n=9):
    L, C, H = to_oklch(rgb)
    steps = [0.97, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2][:n]
    return [to_hex(oklch_in_gamut(s, C, H)) for s in steps]
