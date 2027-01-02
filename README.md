# NiriFlow

English · [简体中文](README.zh-CN.md)

A desktop configuration and maintenance toolkit for [Niri](https://github.com/niri-wm/niri) and [Dux Modular Shell](https://github.com/duxlabs-dev/dux-shell). Set up Kitty or Ghostty, search local files, manage displays and control remote sessions from DMS.

NiriFlow is an independent community project. It is unaffiliated with the upstream projects and [ivemake/niriflow](https://github.com/ivemake/niriflow). Original code is [GPL-3.0-or-later](LICENSE). Review [third-party licenses](NOTICE.md), including Lamco’s separate terms, before installing.

## Install

Save your work and sign out of Niri and DMS. From another desktop or a Linux TTY, run these commands **as your regular user**:

```bash
git clone --depth 1 https://github.com/JinhuaXiao02/niriflow.git
cd niriflow
./install.sh
```

**Installation and maintenance** · Choose recommended or custom setup on a new machine. On existing desktops choose **1** to check updates and repair, or resume an interrupted installation. Use `./install.sh --integrity` for a local check and `./install.sh --full` for scripted installation. [Setup, repair and recovery guide](docs/manage.md).

The full installer can add repositories, install packages, compile components, and back up and replace managed files. It keeps your existing login manager. If none is present, it sets up DMS Greeter. On a first installation, remote access is off and firewall rules are unchanged by default. Enable 3D acceleration before installing in VMware.

**Languages.** The installer follows your locale. Linux text consoles default to English to avoid missing glyphs. Override the menu for one run with `./install.sh --lang en` or `./install.sh --lang zh`. Use `./install.sh --help` to inspect options. The menu does not change the desktop language.

Already have dependencies? Use `./install.sh --config-only`. For a preflight check, run `./install.sh --check`. See [installation and languages](docs/guide.md) for scope and recovery.

## First login

Select Niri at the login screen. The [four DMS plugins](https://github.com/JinhuaXiao02/niriflow-plugins) use English labels or Simplified Chinese according to your DMS language. Their names in the plugin list stay in English.

| Shortcut | Action |
| --- | --- |
| **Ctrl+Alt+T** | Open your chosen terminal |
| **Ctrl+Space** | Open NiriFlow Search. Use the gear to choose folders. No folders are indexed by default. |
| **Super+D** | Open the DMS launcher |
| **Ctrl+.** | Pick emoji by English or Chinese keywords. Enter inserts and Ctrl+D toggles favorites. |
| **Ctrl+Shift+Space** | Switch between Rime and the keyboard on a newly configured Fcitx5 profile |
| **Super+Shift+/** | Show desktop shortcuts |
| **Ctrl+Alt+Esc** | Disconnect the current remote client while keeping the listener available |

Search supports pinyin, document text, currency conversion and clipboard lookups. Use **Ctrl+1–7** to switch categories and **Ctrl+Shift+V** to search the DMS clipboard explicitly.

## Remote desktop

Stock Niri is the default. The optional Niri 26.12 patch can power off local displays and pause physical input during remote capture. Enable privacy for each login and verify the physical screens before relying on it. Read the [remote desktop guide](https://github.com/JinhuaXiao02/niriflow-plugins/tree/main/remoteDesktop) for prerequisites, reconnect behavior and recovery.

## Updates and recovery

Open **DMS Settings → Plugins → NiriFlow Update** to review compatibility, run patch checks and update the project, plugins and installed remote components. System packages require separate confirmation. On Arch-based distributions a system update upgrades the whole system.

| Command | Purpose |
| --- | --- |
| `./niriflow doctor` | Check the desktop, plugins and tested version pair |
| `./niriflow deps --upstream` | Compare upstream releases with project baselines |
| `./niriflow update --candidates` | Preview package versions |
| `./niriflow update` | Back up settings and upgrade system packages |
| `./niriflow upgrade` | Fast-forward project code to a stable tag |
| `./install.sh --plugins-only` | Sync the four pinned plugins without resetting desktop preferences |
| `./niriflow restore --list` | List configuration backups |
| `./niriflow sync` | Preview portable changes locally |

Configuration backups cannot downgrade packages. See [the guide](docs/guide.md) for terminal, font, shell, appearance, input and remote desktop commands.

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [中文版文档](docs/install.md)
