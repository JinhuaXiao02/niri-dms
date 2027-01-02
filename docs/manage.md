# Installation and maintenance

[简体中文](manage.zh-CN.md) · [Home](../README.md)

Run `./install.sh` from the NiriFlow checkout as your regular user. The menu reads local information without fetching updates, installing packages or changing the desktop. Press **0** to go back or exit. Linux TTYs use English automatically. Use `./install.sh --lang en` or `./install.sh --lang zh` to override the menu language.

## First run

**1 Recommended installation** previews Kitty, Inter, JetBrains Mono, Fish, Starship Capsule and Fastfetch on each terminal. Existing login managers and firewall settings stay in place. New remote access is off. **2 Custom installation** offers individual choices, selected features or configuration-only deployment. **3 Check environment** shows the local setup. KDE and GNOME can coexist. Full deployment replaces managed settings and can change shared fonts and terminal preferences.

## Existing installations

| Menu | Actions |
| --- | --- |
| 1 Check updates and repair | Inspect locally, review repairs, then separately preview updates from main. No uploads. |
| 2 Manage features | Desktop, terminal, search and input, remote desktop and plugins. VMware integration appears in VMware guests only. |
| 3 Backup and recovery | Create snapshots and choose available restore points for settings, repairs, updates, RDP or uninstall. |
| 4 Advanced maintenance | Separate system upgrades, diagnostics, template checks, redeployment, migration and removal. Arch and CachyOS upgrade the entire system. |

## Interrupted installation and repair

After interruption run `./install.sh` again and choose **1 Continue installation**. Completed stages are skipped. A pending desktop deployment will back up and replace managed settings. The failed stage may still require working repositories, networking or build tools. Restart setup if interrupted before Python was available.

```bash
./install.sh --integrity     # offline, read-only report
./install.sh --repair        # review and resume or repair
./install.sh --undo-repair   # undo the latest file repair
```

Keep `install.json`, `managed.json` and `repair-files/` under `~/.local/state/niriflow/` private. They can contain personal settings. Repair uses local copies, Git links and verified caches first. Only missing packages are requested. The package manager may resolve extra dependencies. Edited settings are preserved. Missing links and broken cursors can be repaired individually. Later edits block undo. File undo leaves packages, repositories and firewall rules intact.

Older and configuration-only installations check known components only. Review ambiguous files, dependencies and remote services manually under Manage features. Standalone modules do not rewrite the package list from full installation. For older menus, save edits and run `git pull --ff-only` on main first.

DMS Update shows the same checks. Review fixes in the terminal and select **Check again** afterwards. Sign out before repairing desktop entries. System updates, backups and advanced reports expand separately.

## Removal and recovery

Sign out of Niri and DMS before changing or removing the desktop. Switching to another TTY alone leaves the graphical session running. Stop remote desktop and socket activation before removing remote overrides. Do not uninstall from the RDP session you are using.

```bash
./install.sh --status
./install.sh --uninstall --dry-run
./install.sh --uninstall
./install.sh --undo-uninstall
```

The last command restores the most recent pre-uninstall snapshot. Run it only if you want to undo removal. Both removal and undo accept `--dry-run` or, for deliberate unattended use, `--yes`. Use the original checkout after removal because the managed launcher may have been removed.

The installer records per-path fingerprints in `~/.local/state/niriflow/managed.json`. Keep the backups under `~/.local/state/niriflow/backups/`. Removal restores unchanged managed files from their first recorded copies, strips managed terminal blocks, and merges shared preferences where possible. It keeps uncertain or modified files, or stops on conflict. Legacy installations use recognizable project markers and verifiable snapshots. Missing original versions cannot be reconstructed. Later changes to affected files block undo.

The scope is the current user. System packages, application binaries such as Kitty, repositories, the login manager, firewall rules, credentials, documents, search roots, indexes and configuration backups stay in place. Review remaining application autostart choices independently. Removing the desktop integration does not revert a distribution upgrade.

## Automation

`./install.sh --full` goes directly to the previous full installer. Use it explicitly for unattended full installations. Existing flags such as `--config-only`, `--plugins-only` and `--check` remain available. `./niriflow menu`, `status`, `repair`, `uninstall` and `undo-uninstall` call the corresponding installer modes.
