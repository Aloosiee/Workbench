import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from workbench import __version__, updater

ROOT = Path(__file__).resolve().parent.parent
PAYLOAD = b"MZ" + bytes(range(256)) * 400


class FakeGitHub:
    def __init__(self):
        self.release = None
        self.status = 200
        handler = self._handler()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/latest":
                    if fake.status != 200:
                        self.send_response(fake.status)
                        self.end_headers()
                        return
                    body = json.dumps(fake.release).encode()
                elif self.path.startswith("/asset"):
                    body = PAYLOAD
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        return H

    def publish(self, tag, digest=True, size=None, name=None):
        self.release = {
            "tag_name": tag,
            "body": "- Faster things",
            "html_url": f"{self.base}/page",
            "assets": [
                {"name": "notes.txt", "browser_download_url": f"{self.base}/nope", "size": 1},
                {
                    "name": name or f"WorkbenchSetup-{tag.lstrip('v')}.exe",
                    "browser_download_url": f"{self.base}/asset",
                    "size": len(PAYLOAD) if size is None else size,
                    "digest": ("sha256:" + hashlib.sha256(PAYLOAD).hexdigest()) if digest is True else digest,
                },
            ],
        }


@pytest.fixture
def gh(monkeypatch, tmp_path):
    g = FakeGitHub()
    monkeypatch.setenv("WORKBENCH_UPDATE_URL", g.base + "/latest")
    monkeypatch.setattr(updater, "download_dir", lambda: tmp_path)
    yield g
    g.httpd.shutdown()


def test_versions():
    assert updater.parse_version("v1.2.3") == (1, 2, 3)
    assert updater.is_newer("0.10.0", "0.9.9")
    assert updater.is_newer("v1.0.1", "1.0")
    assert not updater.is_newer("1.0", "1.0.0")
    assert not updater.is_newer("0.1.0", "0.2.0")
    with pytest.raises(updater.UpdateError):
        updater.parse_version("latest")


def test_check_and_download(gh):
    gh.publish("v9.0.0")
    rel = updater.check("0.2.0")
    assert rel.version == "9.0.0" and rel.notes == "- Faster things" and rel.sha256
    seen = []
    path = updater.download(rel, progress=lambda d, t: seen.append((d, t)))
    assert path.read_bytes() == PAYLOAD and path.name == "WorkbenchSetup-9.0.0.exe"
    assert seen[-1] == (len(PAYLOAD), len(PAYLOAD))
    assert updater.check("9.0.0") is None
    gh.publish("v0.0.1")
    assert updater.check() is None


def test_bad_digest_and_size(gh):
    gh.publish("v9.0.0", digest="sha256:" + "0" * 64)
    with pytest.raises(updater.UpdateError, match="SHA-256"):
        updater.download(updater.check("0.1.0"))
    gh.publish("v9.0.0", size=len(PAYLOAD) + 5)
    with pytest.raises(updater.UpdateError, match="incomplete"):
        updater.download(updater.check("0.1.0"))
    assert not list(updater.download_dir().glob("*.part"))


def test_missing_digest_still_downloads(gh):
    gh.publish("v9.0.0", digest=None)
    rel = updater.check("0.1.0")
    assert rel.sha256 is None
    assert updater.download(rel).exists()


def test_cancel(gh):
    gh.publish("v9.0.0")
    with pytest.raises(updater.Cancelled):
        updater.download(updater.check("0.1.0"), cancelled=lambda: True)


def test_errors(gh):
    gh.publish("v9.0.0", name="source.zip")
    with pytest.raises(updater.UpdateError, match="no Windows installer"):
        updater.check("0.1.0")
    gh.status = 404
    with pytest.raises(updater.UpdateError, match="No releases"):
        updater.check()
    gh.status = 403
    with pytest.raises(updater.UpdateError, match="rate limiting"):
        updater.check()


def test_offline(monkeypatch):
    monkeypatch.setenv("WORKBENCH_UPDATE_URL", "http://127.0.0.1:9/latest")
    with pytest.raises(updater.UpdateError, match="Couldn't reach GitHub"):
        updater.check()


def test_install_command_and_blocker():
    cmd = updater.installer_command(r"C:\Temp\WorkbenchSetup-9.0.0.exe", r"C:\Users\A B\AppData\Local\Programs\Workbench")
    assert cmd == r'"C:\Temp\WorkbenchSetup-9.0.0.exe" /S /relaunch /D=C:\Users\A B\AppData\Local\Programs\Workbench'
    assert "source" in updater.self_update_blocker()


def test_versions_in_sync():
    nsi = (ROOT / "installer.nsi").read_text()
    assert re.search(r'!define VERSION "([^"]+)"', nsi).group(1) == __version__
    from tools.release_notes import notes

    assert len(notes(__version__)) > 20
    assert "In-app updates" in notes("0.2.0")


def test_updates_page(gh):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from workbench.ui.updates_page import UpdatesPage

    gh.publish("v9.0.0")
    page = UpdatesPage()
    found = []
    page.available.connect(found.append)
    loop = QEventLoop()
    page.available.connect(lambda _: loop.quit())
    QTimer.singleShot(10000, loop.quit)
    page.check()
    loop.exec()
    assert found and found[0].version == "9.0.0"
    assert "9.0.0 is available" in page.status.text()
    assert not page.install_btn.isVisibleTo(page)
    assert "source" in page.status.text() or "available" in page.status.text()
