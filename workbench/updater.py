from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__

REPO = "Aloosiee/Workbench"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
ASSET = re.compile(r"^WorkbenchSetup-[\d.]+\.exe$", re.I)
CHECK_INTERVAL = 6 * 3600


class UpdateError(Exception):
    pass


class Cancelled(UpdateError):
    pass


@dataclass
class Release:
    version: str
    notes: str
    url: str
    size: int
    sha256: str | None
    page: str


def api_url():
    return os.environ.get("WORKBENCH_UPDATE_URL") or f"https://api.github.com/repos/{REPO}/releases/latest"


def parse_version(text):
    m = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", text or "")
    if not m:
        raise UpdateError(f"Can't read version '{text}'")
    return tuple(int(p) for p in m.group(1).split("."))


def is_newer(candidate, current):
    a, b = parse_version(candidate), parse_version(current)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _open(url, accept, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": f"Workbench/{__version__}", "Accept": accept})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("No releases have been published yet.") from None
        if e.code in (403, 429):
            raise UpdateError("GitHub is rate limiting update checks. Try again in an hour.") from None
        raise UpdateError(f"GitHub answered HTTP {e.code}.") from None
    except urllib.error.URLError as e:
        raise UpdateError(f"Couldn't reach GitHub ({e.reason}). Check your internet connection.") from None
    except TimeoutError:
        raise UpdateError("GitHub didn't answer in time. Try again later.") from None


def latest():
    with _open(api_url(), "application/vnd.github+json") as r:
        try:
            data = json.loads(r.read().decode("utf-8"))
        except ValueError:
            raise UpdateError("GitHub sent a response Workbench couldn't read.") from None
    tag = data.get("tag_name") or ""
    asset = next((a for a in data.get("assets", []) if ASSET.match(a.get("name", ""))), None)
    if asset is None:
        raise UpdateError(f"Release {tag} has no Windows installer attached yet.")
    digest = asset.get("digest") or ""
    sha = digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else None
    return Release(
        version=".".join(str(p) for p in parse_version(tag)),
        notes=(data.get("body") or "").strip(),
        url=asset["browser_download_url"],
        size=int(asset.get("size") or 0),
        sha256=sha,
        page=data.get("html_url") or RELEASES_PAGE,
    )


def check(current=__version__):
    rel = latest()
    return rel if is_newer(rel.version, current) else None


def download_dir():
    d = Path(tempfile.gettempdir()) / "Workbench-update"
    d.mkdir(parents=True, exist_ok=True)
    return d


def download(rel, progress=None, cancelled=lambda: False):
    folder = download_dir()
    for old in folder.glob("WorkbenchSetup-*"):
        try:
            old.unlink()
        except OSError:
            pass
    dest = folder / f"WorkbenchSetup-{rel.version}.exe"
    part = dest.with_suffix(".part")
    h = hashlib.sha256()
    done = 0
    with _open(rel.url, "application/octet-stream", timeout=60) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or rel.size or 0)
        while True:
            if cancelled():
                f.close()
                part.unlink(missing_ok=True)
                raise Cancelled("Download cancelled.")
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if rel.size and done != rel.size:
        part.unlink(missing_ok=True)
        raise UpdateError(f"The download was incomplete ({done} of {rel.size} bytes).")
    if rel.sha256 and h.hexdigest() != rel.sha256:
        part.unlink(missing_ok=True)
        raise UpdateError("The downloaded installer failed its SHA-256 check, so it was deleted.")
    os.replace(part, dest)
    return dest


def install_dir():
    return Path(sys.executable).resolve().parent


def self_update_blocker():
    if not getattr(sys, "frozen", False):
        return "You're running Workbench from source. Update with git pull, then rebuild the Rust core with maturin."
    if sys.platform != "win32":
        return "In-app updates are only available in the Windows build."
    return None


def installer_command(installer, target):
    return f'"{installer}" /S /relaunch /D={target}'


def launch_installer(installer, target=None):
    target = Path(target or install_dir())
    cmd = installer_command(installer, target)
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(cmd if sys.platform == "win32" else [str(installer), "/S", "/relaunch", f"/D={target}"],
                         creationflags=flags, close_fds=True, cwd=str(Path(installer).parent))
    except OSError as e:
        raise UpdateError(f"Couldn't start the installer: {e}") from None
