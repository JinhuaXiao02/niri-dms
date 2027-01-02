# Changelog

English · [简体中文](CHANGELOG.zh-CN.md)

## Installation integrity and recovery

Menus now follow the state of the installation. Added offline checks, installer checkpoints, selective repair and guarded file recovery. The DMS updater 1.4.0 groups compatibility and patch results under Advanced.

## Installation and maintenance

Added a bilingual environment-aware menu, separate project and system updates, module selection, repair and reversible per-user removal.

## Niri patch compatibility

The update panel now reports whether the Niri privacy and local input patches apply to the latest stable release. A separate CI workflow compiles and validates a source-only candidate. Hardware review remains mandatory for promotion.

## Unreleased

### Languages

- English and Simplified Chinese are available in the installer, desktop shortcut descriptions and the four DMS plugins. The installer follows locale settings and keeps an English fallback on Linux TTYs. Use `./install.sh --lang en` or `zh` to override the menu.
- Localized search results retain Chinese and pinyin aliases. Existing plugin IDs, personal settings and keyboard actions are preserved.

### Updates and remote desktop

- Added a DMS update page with version checks, local and hosted patch builds, project recovery and an option to switch back to stock Niri.
- Added the optional Niri 26.12 display privacy patch, physical input protection, local emergency release and idle capture recovery after switching displays. Existing Biri installations retain their selection.
- Added authenticated client detection, automatic locking, cursor selection, backup checks, and server rollback for Lamco. Retained distribution Niri, credentials and existing firewall choices.

### Desktop and search

- Added the emoji picker, configurable search width and row count, seven categories, pinyin, clipboard and settings integration, hidden file names, path completion, document snippets and currency conversion.
- Added independent Fcitx5 defaults, DMS candidate colors and keypad Enter support for Rime. Added first-login language handling, VMware graphics checks and independent RPM signature verification.
- Added font profiles, consistent icon mappings, three Starship styles, optional terminal effects and Fastfetch startup preferences. Kitty and Ghostty can use a different interactive shell without changing the login shell.
- Reuse existing playerctl, avoid downgrading Niri on CachyOS and fetch Bibata through the shared verified cache. Simplified defaults while retaining shortcuts.

## 1.0.0

First stable release under the NiriFlow name. Introduced modular installation, configuration snapshots, release channels and desktop compatibility checks. The project and plugin collection have independent versions. Templates exclude host-specific display and GPU settings. See [third-party notices](NOTICE.md).
