import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

VERSION = re.search(r'__version__ = "([^"]+)"', Path("workbench/__init__.py").read_text()).group(1)
nums = tuple(int(x) for x in VERSION.split(".")) + (0,) * (4 - len(VERSION.split(".")))
Path("build").mkdir(exist_ok=True)
Path("build/version_info.txt").write_text(Path("version_info.txt.in").read_text().replace("@NUMS@", repr(nums)).replace("@VERSION@", VERSION))

hidden = collect_submodules("workbench") + ["wb_core", "pikepdf", "pymupdf", "imageio_ffmpeg"]
datas = [("workbench/ui/assets", "workbench/ui/assets")] + collect_data_files("imageio_ffmpeg")
binaries = collect_dynamic_libs("imageio_ffmpeg")

excludes = [
    "tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf",
    "matplotlib", "numpy", "pymupdf4llm", "pymupdf_layout", "pymupdf.layout", "onnxruntime", "pandas", "scipy",
]

a = Analysis(
    ["run_workbench.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=excludes,
    noarchive=False,
)

def _keep(entry):
    path = entry[0].replace("\\", "/")
    return "/layout/" not in path and not path.startswith(("numpy", "onnxruntime"))


a.datas = [d for d in a.datas if _keep(d)]
a.binaries = [b for b in a.binaries if _keep(b)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Workbench",
    icon="workbench/ui/assets/icon.ico",
    version="build/version_info.txt",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Workbench")
