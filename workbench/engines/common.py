from __future__ import annotations

import os
import re
from pathlib import Path


class Cancelled(Exception):
    pass


class Ctx:
    def __init__(self, on_progress=None, on_log=None, cancel_flag=None):
        self._on_progress = on_progress
        self._on_log = on_log
        self._flag = cancel_flag
        self._cancelled = False

    @property
    def cancelled(self):
        return self._cancelled or bool(self._flag and self._flag())

    @cancelled.setter
    def cancelled(self, value):
        self._cancelled = bool(value)

    def progress(self, done, total):
        if self._on_progress:
            self._on_progress(int(done), int(total))
        return not self.cancelled

    def log(self, msg):
        if self._on_log:
            self._on_log(str(msg))

    def check(self):
        if self.cancelled:
            raise Cancelled()


def unique_path(out_dir, stem, ext):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = ext if ext.startswith(".") else "." + ext
    p = out_dir / f"{stem}{ext}"
    n = 1
    while p.exists():
        p = out_dir / f"{stem} ({n}){ext}"
        n += 1
    return str(p)


def unique_dir(out_dir, name):
    base = Path(out_dir)
    p = base / name
    n = 1
    while p.exists():
        p = base / f"{name} ({n})"
        n += 1
    p.mkdir(parents=True)
    return p


def stem(path):
    return Path(path).stem


def parse_pages(spec, count):
    spec = (spec or "").strip().lower()
    if not spec or spec == "all":
        return list(range(count))
    if spec == "odd":
        return list(range(0, count, 2))
    if spec == "even":
        return list(range(1, count, 2))
    out = []
    for part in re.split(r"[,\s]+", spec):
        if not part:
            continue
        m = re.fullmatch(r"(\d*|end|last)\s*-\s*(\d*|end|last)", part)
        if m:
            a = _num(m.group(1), 1, count)
            b = _num(m.group(2), count, count)
            step = 1 if b >= a else -1
            out.extend(range(a - 1, b - 1 + step, step))
            continue
        if part in ("end", "last"):
            out.append(count - 1)
            continue
        if not part.isdigit():
            raise ValueError(f"Can't read page range '{part}'")
        out.append(int(part) - 1)
    bad = [i + 1 for i in out if i < 0 or i >= count]
    if bad:
        raise ValueError(f"Page {bad[0]} is out of range (document has {count} pages)")
    return out


def _num(tok, default, count):
    if tok == "":
        return default
    if tok in ("end", "last"):
        return count
    return int(tok)


def human_size(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def find_executable(names, extra_dirs=()):
    import shutil

    for name in names:
        p = shutil.which(name)
        if p:
            return p
    for d in extra_dirs:
        for name in names:
            for cand in (name, name + ".exe"):
                p = os.path.join(d, cand)
                if os.path.isfile(p):
                    return p
    return None
