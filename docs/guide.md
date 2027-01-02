# Installation, languages and recovery

[Home](../README.md) · [中文安装说明](install.md) · [中文维护指南](maintenance.md)

## Before installing

The project tests Niri and DMS as pairs. See the [version matrix](../compatibility/versions.json). Support varies by distribution and package availability. Use a regular account. Full installation changes managed configuration files and may add distribution repositories. Choose the configuration-only option if you have already prepared the packages. Existing display layout and device-specific settings are kept where supported. Save your work and review the backup location printed by the installer.

The installer downloads third-party assets such as Bibata on demand and verifies their checksums. Use `./niriflow deps` to inspect the cache or `./niriflow deps --fetch bibata` to prefetch the cursor theme.

## Language selection

- The installer checks LC_ALL, LC_MESSAGES, LANGUAGE and LANG. Chinese locales use Simplified Chinese. Other languages fall back to English. A Linux virtual console uses English automatically.
- Set `NIRIFLOW_INSTALL_LANG=en` or `zh` for a single command, or put `--lang en`, `--lang zh` or `--lang auto` first after `./install.sh`. This changes installer messages only. Niri’s managed shortcut titles are generated for the desktop locale at configuration time.
- The four plugin panels follow DMS. After changing the language, reopen standalone Search or Emoji. App names follow the selected language while Chinese names, pinyin, unit and currency aliases remain searchable. Plugin list names remain stable in English.
- English source strings are the fallback. Python messages use [core/zh.json](../core/zh.json). Shortcut titles use [core/shortcuts.zh.json](../core/shortcuts.zh.json). The shell uses paired messages before Python is available. Do not translate commands, shortcuts, stored preferences or plugin IDs.

## Choose components

| Command | What changes |
| --- | --- |
| `./niriflow terminal` | Choose Kitty, Ghostty or both. Set the default for Niri and DMS. |
| `./niriflow fonts` | Choose a font profile. Inter and JetBrains Mono are the defaults. |
| `./niriflow shell` | Select Bash, Fish or Zsh for the managed terminals, without changing your login shell. |
| `./niriflow shell --prompt-style capsule` | Select a Starship style. Other options are powerline and line. |
| `./niriflow shell --prompt-effects auto` | Choose auto, full or off. Large icons are independent of animations. |
| `./niriflow fastfetch install` | Select when system information appears. LAN addresses are hidden by default. |
| `./niriflow fcitx5` | Fill in missing candidate panel and Rime defaults. Keep personal profiles. |
| `./niriflow search install` | Install Search dependencies and shortcuts. Choose index locations in DMS. |
| `./niriflow appearance install` | Sync desktop appearance and cursor with DMS. |
| `./niriflow xwayland` | Install adaptive X11 title bars. Add --rollback to revert. |
| `./install.sh --vmware-only` | Configure supported VMware guests. |

For a new Rime profile, Ctrl+Shift+Space switches input methods. Existing bindings take precedence. Use the [search guide](https://github.com/JinhuaXiao02/niriflow-plugins/tree/main/flowSearch) for file actions, emoji and conversion examples.

## Remote sessions

Run `./niriflow rdp` while disconnected. Configure credentials in Lamco and review trusted sources with `./install.sh --rdp-firewall`. The firewall helper is additive. Broader existing rules are not narrowed. You can keep the current rules or add an IP, network, LAN, Tailscale or all sources. Allowing all sources exposes the port to anyone able to reach it.

Stock Niri stays installed. Select `./niriflow rdp --rdp-backend dpms` for the optional Niri 26.12 privacy patch. Builds require development tools and several GB of disk space. Sign in again, preview the effect on the physical displays, then turn on privacy in Remote Desktop. A physical Ctrl+Alt+Esc releases local input and requests a disconnect. Auto-lock is a separate option. Do not enter credentials into a stale or black remote view.

Return to stock with `./niriflow rdp --rdp-backend niri`. To restore the previous managed remote configuration, disconnect all clients and run `./niriflow rdp --rollback` from a TTY after signing out. Changing the compositor takes effect on the next login.

## Updating

The settings page tracks main. The CLI uses the stable channel unless you request `--channel experimental`. Check `./niriflow doctor` and `./niriflow update --candidates` before a package update. Stable mode stops on an untested Niri and DMS pair. Project checks and cloud builds do not upgrade system packages.

To undo the last project update from the settings page, choose **Undo project update** and check the target. Later conflicting edits stop the restore. For configuration snapshots, use `./niriflow restore --list`, sign out, then run `./niriflow restore BACKUP_NAME`. Keep a system snapshot if you need to roll back kernels, drivers or packages.

## Testing new Niri releases

**NiriFlow Update → Niri patch compatibility** shows the release and source commit checked for your project revision. The [upstream probe](https://github.com/JinhuaXiao02/niriflow/actions/workflows/adaptation.yml) runs on main pushes, on Wednesdays at 03:19 UTC and on manual dispatch. **Refresh results** reads the latest status. **View report** opens the workflow summary and logs.

The probe checks the release archive against the tag commit, applies the display and input patches in order and verifies the dependency archive against the release digest. It compiles offline, checks the candidate version and validates the project configuration. On success, a 30-day artifact contains the combined source patch and provenance manifest. Failures distinguish conflicts from download, build and test failures. GitHub sends notifications according to your Actions preferences.

A new candidate needs human review and hardware tests before maintainers update the installer and compatibility matrix. Check remote frames, display switching, local override and secure locking. The desktop never installs an upstream candidate automatically. Local patch tests and the pinned build workflow still test the approved versions.
