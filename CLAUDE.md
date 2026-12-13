# Workbench

Windows desktop app with local file tools modeled on iLovePDF and jellykit.site: PDF, images, media, QR, security and color. Nothing is uploaded anywhere. Repo: github.com/Aloosiee/Workbench (public). Current version: see `workbench/__init__.py`.

Stack: PySide6 (Qt widgets, Fusion style plus the stylesheet in `workbench/ui/theme.py`), a Rust extension `wb_core` built with PyO3 and maturin (`core/`), PyMuPDF and pikepdf for PDFs, Pillow, and ffmpeg from `imageio-ffmpeg`.

## Current work

Interface redesign, direction C (Windows 11 style with Pinned and Recent in the side panel). The owner has answered the open questions and approved C. Read @docs/redesign.md before changing any UI: it records the decisions, what is built and what is left.

## Commands (Windows, PowerShell)

- `.\build.ps1 -Dev`: venv, Rust core, tests, then launches the app
- `.\build.ps1`: same, then `dist\Workbench\Workbench.exe`, plus the installer if NSIS is installed
- `.\build.ps1 -SkipTests`: package without tests
- Manual loop: `.venv\Scripts\activate`, `maturin develop --release -m core\Cargo.toml`, `python -m workbench`, `pytest`
- `python -m workbench --self-test`: runs real PDF, worker, Rust, QR and ffmpeg operations. In the windowed exe the report goes to `%TEMP%\workbench-report.txt`
- `python -m workbench --check-update`, `--startup-time`
- Rebuild the Rust core with maturin after any change under `core/`

Requirements: Python 3.10+, Rust (rustup, MSVC), Visual Studio Build Tools with C++. LibreOffice is only needed for Office to PDF.

## Releasing

1. Bump `__version__` in `workbench/__init__.py` and the default `VERSION` in `installer.nsi`, and add a section to `CHANGELOG.md`. `tests/test_updater.py::test_versions_in_sync` fails if they disagree.
2. Commit and push to `main`. No tag is needed.
3. `.github/workflows/release.yml` runs on a Windows runner: Rust build, pytest, PyInstaller, `--self-test` on the packaged exe, NSIS installer. If no release exists for the version, it creates the `v<version>` tag and the GitHub release with `WorkbenchSetup-<version>.exe` and the changelog section as notes.
4. Installed copies find the release through the in-app updater (`workbench/updater.py`). It verifies size and the SHA-256 digest GitHub publishes, then runs the installer with `/S /relaunch /D=<install dir>`.

A failing test or self-test blocks the release. Keep it that way.

## Layout

- `workbench/registry.py`: every tool. Generic tools declare a `Spec` (accepted files, options, engine function path). Custom pages declare `page=`.
- `workbench/engines/`: Qt-free logic. An engine function is `fn(files, out_dir, ctx, **options) -> list[str]`. `test_ui.py` checks that option keys match its parameters. `preview.py` renders the live result shown in tool pages' preview pane.
- `workbench/ui/`: theme, shared widgets (`FileList`, `OptionsForm`, `RunBox`, `Results`, `ToolFrame`), the generic `ToolPage`, `PreviewPane`, the Updates page.
- `workbench/tools/`: custom pages: Compress PDF, Organize PDF, EXIF viewer, QR, password/hash/redact, color.
- `workbench/jobs.py` and `workbench/worker.py`: background jobs. Targets starting with `workbench.engines.pdf:` or `workbench.engines.pdf_compress:` run in a spawned worker process.
- `workbench/engines/pdf_compress.py` and `compress_settings.py`: the compression engine and its 20-step quality ladder.
- `core/src/`: Rust: parallel image pipeline, metadata stripping without re-encoding, hashing, QR, secure random.
- `workbench.spec` (PyInstaller, one-folder build), `installer.nsi` (per-user install), `build.ps1`.

## Things that broke before

- PyMuPDF holds the GIL during long calls, so a thread is not enough to keep the window responsive. PDF work goes through the worker process. Anything started with multiprocessing needs an `if __name__ == "__main__":` guard and `multiprocessing.freeze_support()`, which `run_workbench.py` and `workbench/__main__.py` already have. Test scripts need the guard too.
- Pillow's `save()` stores options on the image object. Never encode the same `Image` from two threads; `_encode` copies it first.
- Pillow's reduced-resolution JPEG 2000 decode (`im.reduce`) fails on many real files. `_pil_decode` falls back to a full decode. Don't remove that.
- `page.get_image_info()` decodes every image. Use `get_bboxlog()` for image positions, which is about 100 times faster on scanned books.
- Qt number widgets follow the Windows locale, and French locales reject "2.5". The Compress PDF size box uses a regex validator that accepts dot or comma.
- A JPEG 2000 re-encode is often larger than the original. Images are only replaced when the new data is at least 3% smaller, and the size estimate accounts for that.
- PyMuPDF 2.x pulls in numpy and an ONNX layout add-on that the app never uses. `workbench.spec` excludes them.
- The stock Windows NSIS has only x86 stubs. `installer.nsi` uses amd64 when available and x86 otherwise.
- Temporary output files end in `.wbpart` and are removed when a job is cancelled.

## Conventions

- No inline code comments. Names and structure carry the meaning.
- Keep engines Qt-free and testable. Every user-facing change gets a test. UI tests drive widgets with QtTest (see `tests/test_compress_page.py`).
- Verify before claiming. Measure performance, render pages to check visual changes, and say plainly what was not tested on Windows.
- Interview the owner before building new features: ask questions and ask for an example of the intended result.
- Write UI text, docs and commit messages plainly: no filler, no puffery, no reflexive groups of three.
