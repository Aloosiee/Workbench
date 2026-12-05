from __future__ import annotations

import re

PATTERNS = {
    "Emails": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "Phone numbers": re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"),
    "Card numbers": re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
    "IP addresses": re.compile(r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)"),
    "URLs": re.compile(r"https?://[^\s<>\"']+|www\.[^\s<>\"']+"),
    "Postal codes (CA)": re.compile(r"\b[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ -]?\d[ABCEGHJ-NPRSTV-Z]\d\b", re.I),
}


LABELS = {"Emails": "EMAIL", "Phone numbers": "PHONE", "Card numbers": "CARD", "IP addresses": "IP", "URLs": "URL", "Postal codes (CA)": "POSTAL CODE", "Custom": "REDACTED"}


def luhn(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def redact(text, kinds, terms=(), style="block"):
    spans = []
    for k in kinds:
        pat = PATTERNS.get(k)
        if not pat:
            continue
        for m in pat.finditer(text):
            if k == "Card numbers":
                digits = re.sub(r"\D", "", m.group())
                if not (13 <= len(digits) <= 19 and luhn(digits)):
                    continue
            spans.append((m.start(), m.end(), k))
    for t in terms:
        t = t.strip()
        if t:
            for m in re.finditer(re.escape(t), text, re.I):
                spans.append((m.start(), m.end(), "Custom"))
    spans.sort()
    merged = []
    for s, e, k in spans:
        if merged and s < merged[-1][1]:
            ps, pe, pk = merged[-1]
            merged[-1] = (ps, max(pe, e), pk)
        else:
            merged.append((s, e, k))
    out, pos, counts = [], 0, {}
    for s, e, k in merged:
        out.append(text[pos:s])
        counts[k] = counts.get(k, 0) + 1
        out.append("█" * (e - s) if style == "block" else f"[{LABELS.get(k, 'REDACTED')}]")
        pos = e
    out.append(text[pos:])
    return "".join(out), counts
