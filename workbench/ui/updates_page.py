from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QMessageBox, QProgressBar, QTextBrowser, QVBoxLayout

from .. import __version__, updater
from ..jobs import Job, call, submit
from ..specs import Tool
from .widgets import SETTINGS, ToolFrame, button, human_size, label, panel, repolish, section

TOOL = Tool("updates", "Updates", "App", "Check GitHub for a newer version and install it.")


def _download(rel, ctx):
    return [str(updater.download(rel, progress=ctx.progress, cancelled=lambda: ctx.cancelled))]


class UpdatesPage(ToolFrame):
    available = Signal(object)

    def __init__(self, busy_check=lambda: False):
        super().__init__(TOOL)
        self.busy_check = busy_check
        self.release = None
        self.job = None

        box = panel()
        v = QVBoxLayout(box)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)
        v.addWidget(section("Version"))
        self.current = label(f"Installed: {__version__}")
        self.current.setStyleSheet("font-size: 15px; font-weight: 600;")
        v.addWidget(self.current)
        self.status = label("", "muted", wrap=True)
        v.addWidget(self.status)
        row = QHBoxLayout()
        self.check_btn = button("Check for updates")
        self.install_btn = button("Download and install", primary=True)
        self.page_btn = button("Release page", flat=True)
        self.check_btn.clicked.connect(self.check)
        self.install_btn.clicked.connect(self.install)
        self.page_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.release.page if self.release else updater.RELEASES_PAGE)))
        row.addWidget(self.check_btn)
        row.addWidget(self.install_btn)
        row.addStretch()
        row.addWidget(self.page_btn)
        v.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        v.addWidget(self.bar)
        self.auto = QCheckBox("Check for updates when Workbench starts (at most every 6 hours)")
        self.auto.setChecked(SETTINGS.value("auto_update_check", True, type=bool))
        self.auto.toggled.connect(lambda on: SETTINGS.setValue("auto_update_check", on))
        v.addSpacing(4)
        v.addWidget(self.auto)
        v.addWidget(label(f"Updates come from the releases of github.com/{updater.REPO}. Before running a downloaded installer, Workbench checks its size and SHA-256 against what GitHub publishes. The check sends nothing about you or your files.", "help", wrap=True))
        self.body.addWidget(box)

        self.notes_title = section("What's new")
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(True)
        self.notes_title.hide()
        self.notes.hide()
        self.body.addWidget(self.notes_title)
        self.body.addWidget(self.notes, 1)
        self.body.addStretch(0)
        self._idle()

    def say(self, text, role="muted"):
        self.status.setText(text)
        self.status.setProperty("role", role)
        repolish(self.status)

    def _idle(self):
        blocked = updater.self_update_blocker()
        self.install_btn.setVisible(self.release is not None and blocked is None)
        self.check_btn.setEnabled(True)
        if self.release is not None and blocked:
            self.say(f"Version {self.release.version} is available. {blocked}", "muted")

    def show_release(self, rel):
        self.release = rel
        if rel is None:
            self.notes.hide()
            self.notes_title.hide()
        else:
            size = f" ({human_size(rel.size)})" if rel.size else ""
            self.say(f"Version {rel.version} is available{size}.", "ok")
            self.notes_title.setText(f"WHAT'S NEW IN {rel.version}")
            self.notes.setMarkdown(rel.notes or "No release notes.")
            self.notes_title.show()
            self.notes.show()
        self._idle()

    def check(self):
        if self.job:
            return
        self.check_btn.setEnabled(False)
        self.say("Checking GitHub…")
        call(updater.check, on_done=self._checked, on_error=self._check_failed)

    def _checked(self, rel):
        SETTINGS.setValue("last_update_check", time.time())
        if rel is None:
            self.show_release(None)
            self.say(f"You have the latest version ({__version__}).", "ok")
        else:
            self.show_release(rel)
            self.available.emit(rel)

    def _check_failed(self, msg):
        self.check_btn.setEnabled(True)
        self.say(msg, "error")

    def install(self):
        rel = self.release
        if rel is None or self.job:
            return
        blocked = updater.self_update_blocker()
        if blocked:
            self.say(blocked, "error")
            return
        msg = f"Workbench will download version {rel.version}, close, install it in {updater.install_dir()} and reopen."
        if self.busy_check():
            msg += "\n\nA tool is still working. Closing Workbench will stop it."
        if QMessageBox.question(self, "Install update", msg + "\n\nContinue?") != QMessageBox.Yes:
            return
        self.check_btn.setEnabled(False)
        self.install_btn.setText("Cancel")
        self.install_btn.clicked.disconnect()
        self.install_btn.clicked.connect(self._cancel)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.say(f"Downloading {rel.version}…")
        self.job = Job(_download, rel)
        s = self.job.signals
        s.progress.connect(self._progress)
        s.finished.connect(self._downloaded)
        s.failed.connect(self._download_failed)
        s.cancelled.connect(lambda: self._download_failed("Download cancelled."))
        submit(self.job)

    def _progress(self, done, total):
        if total:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(done * 1000 / total))
            self.say(f"Downloading {self.release.version}…  {human_size(done)} of {human_size(total)}")

    def _cancel(self):
        if self.job:
            self.job.cancel()

    def _reset_install_btn(self):
        self.install_btn.setText("Download and install")
        self.install_btn.clicked.disconnect()
        self.install_btn.clicked.connect(self.install)

    def _download_failed(self, msg):
        self.job = None
        self.bar.hide()
        self._reset_install_btn()
        self._idle()
        self.say(msg + " Your current version is unchanged.", "error")

    def _downloaded(self, outs, secs):
        self.job = None
        installer = outs[0]
        self.say("Verified. Installing and restarting…", "ok")
        try:
            SETTINGS.setValue("updated_from", __version__)
            SETTINGS.sync()
            updater.launch_installer(installer)
        except updater.UpdateError as e:
            SETTINGS.remove("updated_from")
            self._download_failed(str(e))
            return
        QTimer.singleShot(400, QApplication.instance().quit)
