# Changelog

## 0.2.0 (2026-12-05)

- In-app updates. The new Updates page in the sidebar checks this repository's GitHub releases, shows what changed, and installs a new version with one click: it downloads the installer, checks its size and SHA-256 against GitHub's published digest, installs over the current copy and reopens Workbench.
- Workbench checks for updates at startup, at most every six hours. When a new version exists, the sidebar shows "Update available". You can turn the startup check off on the Updates page.
- After an update, the sidebar shows the version you moved to.
- The installer remembers whether you wanted a desktop shortcut, so updates don't add one back after you delete it.
- Releases are built on a Windows machine by GitHub Actions: tests, packaging, a self-test of the packaged app, then the installer. A push to main that carries a new version publishes the release.

## 0.1.0 (2026-12-05)

- First release: 41 local tools for PDF, images, media, QR codes, security and color, with a Rust core for image processing, metadata stripping, hashing, QR codes and secure random generation.
- Windows installer with Start menu and desktop shortcuts and an uninstaller.
