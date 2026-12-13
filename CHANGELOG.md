# Changelog

## 0.5.2 (2026-12-13)

- Fixed: on PDF, image and media tools, the settings next to the preview were cut off at the default window size, hiding the Clear button, part of the Save to box and the main button.
- Fixed: buttons such as Sort A–Z and Add files could be squeezed until their text was cut off, and the QR text box could shrink to one line.
- Fixed: Updates and Theme now line up with the other side panel entries, and table headers in Hash and EXIF viewer line up with their columns.
- In narrow windows, the QR preview moves under the Content card, Organize PDF's toolbar shows icons only (names are in the tooltips), and the Hash algorithm checkboxes wrap.
- The preview no longer shows an empty file picker before a file is added, page thumbnails have a border so white pages stay visible, and the Color page's Pick button keeps its label.
## 0.5.1 (2026-12-13)

- Fixed: 0.5.0 closed with an error ("name 'QTimer' is not defined") as soon as it started. Each release is now checked by launching the packaged app and waiting for its window. 0.5.0 can't open, so its in-app updater can't install this fix: download WorkbenchSetup-0.5.1.exe from the releases page and run it.

## 0.5.0 (2026-12-13)

- New interface in the Windows 11 style. The side panel has search, Home, Pinned, Recent and the tool categories. Home lists every tool as a plain row; hover a row and click the pin to keep it in the side panel. Recent shows tools you used lately that aren't pinned.
- The accent is the Windows default blue, and category colors are gone. Text uses Segoe UI Variable. Light, dark or follow Windows, as before.
- Tool pages show where you are ("PDF › Watermark"; click the category to go back to it) and lay settings out as cards in one column. Files can be dropped anywhere on the page.
- PDF, image and media tools have a preview pane next to the settings. It shows the result with the current settings and updates as you change them: the watermark or page number on the page, rotated pages, the pages each split file will contain, the cropped or resized image with its new size and file size, the first and last frame of a trim, stills from Extract frames, and the waveform before and after Volume or Fade. On narrow windows it moves under the file list. Office to PDF has no preview, because the PDF is made by LibreOffice.
- Compress PDF: the Target size and Advanced tabs are replaced by a Target size card and an Image settings card that expands. Picking a preset other than "From target size", or editing a setting, switches to those settings.
- QR keeps the code visible beside its settings. Organize PDF has a toolbar with icons. Single-file tools offer "Choose another" instead of Add and Clear.

## 0.4.0 (2026-12-08)

- Stronger PDF compression, especially for scanned books such as Internet Archive downloads, which store each page as a black-and-white text layer plus color layers. A 43.6 MB, 888-page textbook that used to stop at about 35 MB now reaches about 19 MB, and 25 MB with the text still sharp. The searchable OCR text is kept.
- Black-and-white images, including the text layer of scanned books, can be re-encoded as CCITT Group 4 at a lower resolution. This only happens at the strongest settings and only when the result is smaller than the original.
- The color layer that sits behind scanned text is downsampled three times further than other images. A darkening step before downsampling keeps the text as dark as before.
- JPEG 2000 output, and an automatic mode that keeps whichever of JPEG and JPEG 2000 is smaller.
- Five stronger steps at the bottom of the target size range.
- JPEG and JPEG 2000 images are decoded at reduced size where possible, in parallel.
- Size estimates now measure how much each kind of image actually shrinks, including images that end up unchanged, so they are accurate on files that are already well compressed.
- A target size is now a hard limit: if the first attempt comes out even slightly over, Workbench tries again with stronger settings.
- Advanced view: JPEG 2000 and "smallest of JPEG and JPEG 2000" for color and grayscale images, CCITT Group 4 for black-and-white images, and a switch for the scanned-book color layer.

## 0.3.1 (2026-12-08)

- Fixed: on large PDFs the target size slider stayed hidden and the Compress button stayed greyed out until Workbench had finished estimating sizes, which could take minutes. The slider, a size box and the button now work as soon as a PDF is added, and the estimate fills in when it's ready. Clicking Compress before then works too.
- The size box takes a number in MB typed directly, with either a dot or a comma as the decimal separator (the old box rejected "2.5" on French-language Windows). The slider and box stay in sync, and the line under them says what size to expect, or why a value won't work.
- The Compress button lights up whenever a PDF is added and the size is valid, and the line under it says what's missing when it isn't.
- Size estimates are about five times faster: image positions are read without decoding the images, and sample images are measured on tiles instead of whole pages. A 590 MB, 150-page scan now takes about 20 seconds on a 2-core machine instead of 90.

## 0.3.0 (2026-12-08)

- Fixed: compressing a large PDF froze the window until Windows marked Workbench as not responding. The PDF library holds Python's interpreter lock for the whole job, so PDF tools now run in a separate worker process. The window stays responsive, the timer keeps counting, and Cancel stops the job within about a second without leaving half-written files.
- Compress PDF has a target size slider. Workbench first measures how the file's images respond to compression, then shows the range it can reach and the size you'll get. You pick a size in MB, or a percentage when compressing several files at once.
- An Advanced view sets each image type separately, like Acrobat's compression settings: downsampling method and resolution for color, grayscale and monochrome images, JPEG or lossless compression, JPEG quality, and options to subset fonts, convert to grayscale and strip thumbnails, metadata, attachments and JavaScript. Presets cover screen, ebook, print and lossless, and "From target size" shows exactly what the slider chose.
- Images are only replaced when the new version is smaller, and a PDF that can't shrink is kept as it was. Text-only PDFs get lossless clean-up.
- Organize PDF saves in the worker process as well, and running tools show elapsed time.

## 0.2.0 (2026-12-05)

- In-app updates. The new Updates page in the sidebar checks this repository's GitHub releases, shows what changed, and installs a new version with one click: it downloads the installer, checks its size and SHA-256 against GitHub's published digest, installs over the current copy and reopens Workbench.
- Workbench checks for updates at startup, at most every six hours. When a new version exists, the sidebar shows "Update available". You can turn the startup check off on the Updates page.
- After an update, the sidebar shows the version you moved to.
- The installer remembers whether you wanted a desktop shortcut, so updates don't add one back after you delete it.
- Releases are built on a Windows machine by GitHub Actions: tests, packaging, a self-test of the packaged app, then the installer. A push to main that carries a new version publishes the release.

## 0.1.0 (2026-12-05)

- First release: 41 local tools for PDF, images, media, QR codes, security and color, with a Rust core for image processing, metadata stripping, hashing, QR codes and secure random generation.
- Windows installer with Start menu and desktop shortcuts and an uninstaller.
