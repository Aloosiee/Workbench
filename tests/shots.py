import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from workbench.app import Window, apply_theme
from workbench.ui.widgets import SETTINGS

out = sys.argv[1]
targets = sys.argv[2:] or ["home"]
SETTINGS.setValue("theme", os.environ.get("WB_THEME", "light"))
app = QApplication([])
apply_theme(app)
w = Window()
w.resize(1180, 760)
w.show()


def snap(i=0):
    if i >= len(targets):
        app.quit()
        return
    t = targets[i]
    name, _, files = t.partition("=")
    if name == "home":
        w.go_home()
    else:
        w.open_tool(name)
        page = w.pages.currentWidget()
        if files and hasattr(page, "files"):
            page.files.add(files.split(","))
        if files and hasattr(page, "load"):
            page.load(files.split(",")[0])
    QTimer.singleShot(1500, lambda: (w.grab().save(f"{out}/{name}.png"), snap(i + 1)))


QTimer.singleShot(300, snap)
app.exec()
