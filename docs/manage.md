# Installation and maintenance

[简体中文](manage.zh-CN.md) · [Home](../README.md)

Run `./install.sh` from the NiriFlow checkout as your regular user. The menu reads local information without fetching updates, installing packages or changing the desktop. Press **0** to go back or exit. Linux TTYs use English automatically. Use `./install.sh --lang en` or `./install.sh --lang zh` to override the menu language.

| Menu | When to use it |
| --- | --- |
| 1. Update or migrate | Review a fast-forward to main, check system packages separately, migrate old plugin paths or check upstream releases. Project updates use the same review, backup and rollback mechanism as the DMS settings page. |
| 2. Install or redeploy | For a fresh system choose full installation. Existing KDE and GNOME installations and login managers stay installed. Configuration-only deployment also replaces managed preferences. Choose validation to check templates first. |
| 3. Install a module | Select a terminal, fonts, shell, Fastfetch, search, input method, appearance, XWayland, remote desktop, firewall or VMware integration. |
| 4. Plugins only | Keep your current Niri layout and install the four pinned plugins. Configure their dependencies separately. |
| 5. Diagnostics and repair | Check compatibility, verify package candidates, repair plugin links or restore missing desktop entry files. Custom files are not overwritten by the missing-file repair. |
| 6. Backup and recovery | Save or list configuration snapshots, restore by name, undo a project update, roll back RDP or undo an uninstall. |
| 7. Uninstall | Review the exact user paths and confirm removal. The project checkout remains available for recovery. |

If your older checkout has no menu, save local edits and run `git pull --ff-only` on main once. If you already have NiriFlow, use **1 → 1** to update the project. For system packages use **1 → 2**. Arch and CachyOS perform a whole-system upgrade. Only select redeployment when you want to replace managed desktop settings. Fonts, appearance and terminal settings may be shared with other desktops.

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
