# Workbench

A desktop app with the file tools from iLovePDF and jellykit, running entirely on your machine. No uploads, no accounts, works offline.

The UI is PySide6 (Qt widgets). CPU-heavy work runs in `wb_core`, a Rust extension built with PyO3: batch image processing, metadata stripping, file hashing, QR rendering and secure random generation. It processes files in parallel across all cores and releases the GIL, so the window stays responsive while a batch runs. PDF work uses PyMuPDF and pikepdf, and media work uses ffmpeg (bundled through `imageio-ffmpeg`).

The packaged app opens its window in about 0.2 s. Heavy libraries load in the background after the window appears, and each tool page loads its engine on first use.

## Tools (41)

| Category | Tools |
|---|---|
| PDF | Merge, Split, Compress, Organize (visual page grid: drag, rotate, delete, duplicate), Rotate, Delete pages, Extract pages, Reorder, Images to PDF, PDF to images, Office to PDF, Watermark, Page numbers, Protect (AES-256), Unlock, PDF to text, Metadata, Repair |
| Images | Compress, Convert (JPG/PNG/WebP/BMP/TIFF/GIF/ICO), Resize, Crop, Rotate & flip, Social media sizes, Batch processor, Remove metadata, EXIF viewer |
| Media | Trim, Compress video, Convert, Extract audio, Video to GIF, Extract frames, Volume/normalize, Fade in/out, Mute |
| QR | Generator for links, text, Wi-Fi, vCard, email, phone, SMS, location; PNG and SVG export |
| Security | Password / passphrase / secret key / UUID generator, Hash generator (MD5, SHA-1/256/384/512, BLAKE3) with verify, Text redactor |
| Color | Converter (HEX, RGB, HSL, HSV, OKLCH), shades, WCAG contrast checker |

Shortcuts: `Ctrl+K` search, `Esc` back, `Ctrl+O` add files, `Ctrl+Enter` run, `Delete` remove selected. In Organize PDF: `Ctrl+L` / `Ctrl+R` rotate, `Ctrl+S` save.

## Install

Download `WorkbenchSetup-<version>.exe` from the [releases page](https://github.com/Aloosiee/Workbench/releases) and run it. It installs for your user only (no admin prompt) into `%LOCALAPPDATA%\Programs\Workbench`, adds a Start menu shortcut and an optional desktop shortcut, and registers an uninstaller under Settings > Apps. The installer is not code-signed, so SmartScreen shows "Windows protected your PC" the first time: click "More info", then "Run anyway".

To check an install, run `Workbench.exe --self-test` from a terminal in the install folder. The report is written to `%TEMP%\workbench-report.txt`.

## Updates

Open Updates at the bottom of the sidebar and click "Check for updates". If a newer release exists, the page shows its notes, and "Download and install" does the rest:

1. Downloads the installer from the latest GitHub release into `%TEMP%\Workbench-update`.
2. Checks its size and SHA-256 against the digest GitHub publishes for the file. A mismatch deletes the download and stops.
3. Closes Workbench, runs the installer silently into the same folder, and reopens Workbench. The sidebar then shows "Updated to <version>".

Workbench also checks at startup, at most every six hours, and shows "Update available" in the sidebar when there is one. You can turn this off on the Updates page. The check is one request to GitHub's releases API and sends nothing about you or your files.

From a terminal, `Workbench.exe --check-update` prints whether a newer version exists. When running from source, update with `git pull` and rebuild the Rust core instead.

Version 0.1.0 has no Updates page, so install 0.2.0 over it once by running its installer.

## Releasing a new version

1. Bump `__version__` in `workbench/__init__.py` and the default `VERSION` in `installer.nsi`, and add a section to `CHANGELOG.md`. `tests/test_updater.py` fails if these disagree.
2. Commit and push to `main`.
3. The Release workflow (`.github/workflows/release.yml`) runs on a Windows machine on every push to `main`: it builds the Rust core, runs the tests, packages the app, runs `--self-test` on the packaged exe and builds the installer. If no release exists yet for the version in `workbench/__init__.py`, it creates the `v<version>` tag and a GitHub release with the installer attached and the changelog section as notes. Installed copies pick it up from there. Pushes that don't change the version only build and test.

## Build from source on Windows

Requirements:

- Python 3.10 or newer
- Rust, installed with [rustup](https://rustup.rs) (stable, MSVC toolchain)
- Visual Studio Build Tools with the "Desktop development with C++" workload (rustup offers to install it)
- Optional: [LibreOffice](https://www.libreoffice.org), needed only for Office to PDF

```powershell
.\build.ps1 -Dev        # venv + Rust core + tests, then launches the app
.\build.ps1             # same, then packages dist\Workbench\Workbench.exe (and the installer if NSIS is installed)
.\build.ps1 -SkipTests  # package without running tests
```

If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

The packaged app is a one-folder build rather than a single exe. A one-file exe unpacks itself to a temp folder on every launch, which adds seconds to startup. Copy the whole `dist\Workbench` folder wherever you like.

## Manual dev loop

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
maturin develop --release -m core\Cargo.toml
python -m workbench
pytest
python -m workbench --self-test
```

After changing Rust code, rerun `maturin develop --release -m core\Cargo.toml`.

## Layout

```
core/                 Rust extension (wb_core)
  src/images.rs       decode, auto-orient, crop, rotate, resize (Lanczos3), encode; oxipng for PNG, libwebp for WebP
  src/metadata.rs     EXIF/XMP/IPTC stripping for JPEG, PNG and WebP without re-encoding; EXIF and GPS reading
  src/hashing.rs      streaming multi-algorithm file hashing
  src/qr.rs           QR matrix, PNG and SVG output
  src/secrets.rs      passwords, EFF wordlist passphrases, random bytes (OS CSPRNG)
workbench/
  registry.py         every tool: name, category, accepted files, options, engine function
  engines/            Qt-free logic: pdf.py, pdf_compress.py, media.py, images.py (wraps wb_core), color.py, redact.py
  worker.py           runs PDF jobs in a child process with progress, log and cancel
  ui/                 theme, shared widgets, the generic tool page
  tools/              custom pages: Organize PDF, EXIF viewer, QR, password/hash/redact, color
  jobs.py             thread-pool jobs with progress, log and cancel
  updater.py          GitHub release check, verified download, silent in-place install
tests/                engine, UI flow and updater tests, screenshot script
tools/release_notes.py  pulls a version's section out of CHANGELOG.md for the release
.github/workflows/      Windows release build
```

To add a tool, write a function `fn(files, out_dir, ctx, **options) -> list[str]` in an engine module and add a `Tool` entry with its options to `registry.py`. The generic page builds the form, file list, progress and results from that entry. `tests/test_ui.py` checks that every option key matches a parameter of its engine function.

## Notes

- Metadata removal keeps the EXIF orientation tag by default, so photos taken sideways still display upright. It strips everything else (camera, GPS, timestamps, XMP, IPTC, comments) and leaves the image data untouched.
- Compress PDF never makes a file bigger. If the result would be larger, it keeps the original bytes and says so in the log.
- Compress PDF's target size: Workbench scans where each image is drawn on the page (to get its real resolution), encodes a sample of images at each of 16 quality and resolution steps, and predicts the file size at each step. The slider runs from the smallest predicted size to the current size, and Workbench picks the highest-quality step that fits your target. If the result still comes out over, it tries once more one step smaller.
- Scanned books often store each page as a 1-bit text mask (JBIG2 or CCITT) plus color layers (JPEG 2000). Workbench recognizes the color layer under a 1-bit mask as a text-color layer and downsamples it further, re-encodes masks as CCITT Group 4 only at the strongest steps, and never removes the invisible OCR text, so the result stays searchable.
- PDF tools run in a separate worker process, because PyMuPDF holds Python's interpreter lock during long operations and would otherwise freeze the window.
- Video compression uses x264 `veryfast` with CRF 23/28/32 for the three quality levels.
- Not included yet: AVIF output, PDF to Word, PDF signing and form filling, OCR.
- Wordlist: EFF Large Wordlist, CC BY 3.0 US, Electronic Frontier Foundation.
