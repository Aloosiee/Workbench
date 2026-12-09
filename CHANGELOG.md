# Changelog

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
