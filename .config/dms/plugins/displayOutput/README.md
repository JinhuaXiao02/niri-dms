# Display Output

A Dux Shell / DankMaterialShell (DMS) bar widget for managing displays on **niri** and **Hyprland**: quick layouts, drag-to-arrange, mirroring, resolution, refresh rate, scale, rotation and brightness, with every change kept in the DMS display profiles.

> **Credit & Acknowledgement:**
> The feature set follows [felri's Display Manager](https://github.com/felri/display-manager-plugin-niri-dank-linux) (niri only). The plugin started as a fork of [Lucyfire's Display Settings](https://github.com/Lucyfire/dms-plugins/tree/master/displaySettings).

![Display Output popout](screenshot.png)

## Features

- **Quick layouts** (like Win+P): *Built-in only*, *Extend*, *Mirror*, *External only*. *Extend* puts every monitor back where it was in your last normal setup.
- **Drag-to-arrange**: drag a monitor; on release it snaps to the nearest free edge of another one. **Identify** shows a big number and the monitor name on every screen.
- **Per-monitor controls**: power, resolution and refresh rate, scale, rotation/flip, mirror source, brightness (laptop backlight, or DDC/CI on external monitors) and contrast (DDC/CI).
- **Save changes dialog**: arranging, changing resolution/refresh rate and rotating ask *Save changes?* on every screen. **Save** (Enter) keeps the change, **Revert** (Esc) or the 15 s countdown undoes it. Other changes are saved right away.
- **One place for display configuration**: changes are saved into the DMS display profiles (`~/.config/dms/monitors.json`) and the DMS outputs file, the same as DMS Settings → Displays. DMS applies them at login and whenever that set of displays is connected again.
- **Workspaces follow their displays**: when a display turns off or starts mirroring, its workspaces move to a lit display; when it comes back, they return home and each display shows what it showed before.
- **Safe switching**: the last active display cannot be switched off, a display is turned back on if all of them end up dark, and on Hyprland monitors never overlap while a layout changes.
- **Hotplug aware**: plugging or unplugging a monitor refreshes the list, with the plugin's own notifications in the top-right corner.

## Installation

### From the Plugin Registry (Recommended)

```bash
dms plugins install displayOutput
```

Or open Settings → Plugins and install **Display Output** from the plugin browser.

### Manual

```bash
git clone https://github.com/xyzsteven/dms-displayoutput.git ~/.config/dms/plugins/displayOutput
```

### Load it

1. Open Settings → Plugins
2. Click **Scan for Plugins**
3. Toggle **Display Output** on
4. Add the **Display Output** widget to a bar (Settings → Bar)
5. Restart the shell: `dms restart`

On a compositor other than niri or Hyprland the plugin refuses to activate and says why (`startupCheck`).

## Usage

Click the bar pill (it shows `active/connected` when more than one display is connected). The popout has the quick layouts, the arrangement canvas and one card per monitor:

| Control | niri | Hyprland |
| --- | --- | --- |
| Power toggle | `niri msg output <name> on/off` | `hl.monitor({ disabled = … })` |
| Resolution / refresh rate | `niri msg output <name> mode WxH@R` | `hl.monitor({ mode = "WxH@R" })` |
| Scale `-` / `+` (0.5 – 3.0) | `niri msg output <name> scale S` | `hl.monitor({ scale = S })` |
| Rotation / flip | `niri msg output <name> transform …` | `hl.monitor({ transform = N })` |
| Mirror | `wl-mirror` fullscreen on the target | `hl.monitor({ mirror = "<source>" })` |
| Brightness (laptop panel) | DMS backlight | DMS backlight |
| Brightness / contrast (external) | `ddcutil setvcp 10/12` | `ddcutil setvcp 10/12` |

The header buttons refresh the list, open this plugin's settings (⚙) and close the popout. Everything is done from the popout; the plugin has no IPC commands.

## Configuration

Plugin settings (Settings → Plugins → Display Output, or ⚙ in the popout):

- **Auto-fallback**: turn a display back on when none are active (laptop panel first).
- **Keep workspaces with their displays**: the workspace evacuate/restore described above.
- **Brightness & DDC/CI controls**: brightness for the laptop panel, plus brightness and contrast for external monitors.

In DMS Settings → Displays, set **Name format** to **Model** (recommended): profiles then follow each monitor (make, model, serial) on any port, so swapping in another external monitor never reuses a layout made for a different one. A set of displays DMS has never seen starts with a default profile, which any saved change then updates.

Sizes, timings, card rows and all UI text are in `js/Config.js` (set `Config.ui.showPresets` / `showArrangement` to `false` for a cards-only popout).

## How it works

- **Profiles**: every change ends up in the DMS profile for the connected set of displays and in `~/.config/hypr/dms/outputs.lua` / `~/.config/niri/dms/outputs.kdl`. With a display off, the profile for the remaining displays is stored too, so a monitor that drops its hot-plug line in standby does not bring an old layout back. While a change runs, DMS's automatic profile selection is held so it cannot apply a profile halfway through.
- **Hyprland**: rules are sent with `hyprctl eval`, one per output, keyed `desc:Make Model Serial` like the DMS outputs file. Hyprland does not register a monitor that overlaps another ("Your monitor layout is set up incorrectly"), so rules are ordered to only move outputs into free space. New outputs are lit before others go off, and the kernel's DRM connector state is checked so a monitor that stays dark gets its rule again. Scales that do not give whole logical pixels (e.g. 1.75 on 1080p) are skipped.
- **niri**: niri has no built-in mirroring, so the plugin runs `wl-mirror` fullscreen on the target output and stops it when the target or source turns off. A monitor that reappears while its DMS profile keeps it off is turned off again.
- **Change guard**: for a few seconds after each change, a change undone by a DMS profile or config reload is applied again.
- **DDC/CI**: monitors are matched to their I²C bus through `ddcutil detect` (by DRM connector name); slider values are read from the monitor itself.

## Requirements

- Dux Shell / DankMaterialShell >= 2.1 (widget colors follow Settings → Bar → Appearance → Widget colors on 2.2+)
- niri, or Hyprland 0.57+ with the Lua config (`hyprctl eval`)
- `udevadm` (systemd) for hotplug detection
- Optional: `wl-mirror` for mirroring on niri
- Optional: `ddcutil` for external monitor brightness/contrast. Your user needs access to `/dev/i2c-*`:

  ```bash
  sudo pacman -S ddcutil
  sudo usermod -aG i2c $USER
  ```

## Compatibility

- **Compositors**: niri, Hyprland
- **Distros**: Universal - works on any Linux distribution

## Development

```
DisplayOutputWidget.qml    bar pill and popout (no logic)
DisplayOutputService.qml   singleton: state, runs backend steps, events, DDC, wl-mirror, DMS profiles
DisplayOutputSettings.qml  settings page
StartupCheck.qml           activation gate (niri or Hyprland only)
js/Config.js               tunables and all UI text
js/HyprlandBackend.js      parse `hyprctl monitors`, plan ordered `hyprctl eval` rules
js/NiriBackend.js          parse `niri msg outputs`, plan `niri msg output` calls
js/Layout.js               whole-setup specs: presets, revert snapshots, drag snapping
js/Workspaces.js           workspace snapshot / evacuate / restore per compositor
js/Modes.js, js/Ddc.js     mode helpers, ddcutil commands and parsing
ui/                        popout parts: cards and rows, preset bar, arrangement,
                           Save changes dialog, Identify overlay, notifications
```

Backends are pure functions that return steps (`{ exec: argv }`, `{ waitLit }`, `{ mirrorStart }`, `{ mirrorStop }`); the service runs them in order, so a backend can be tested without a running compositor. To support another compositor, add `js/<Name>Backend.js` with the same functions and select it in `DisplayOutputService.backend()`. To add a card row, write a component in `ui/` and register it in `rowTable` in `ui/MonitorCard.qml` and in `Config.ui.cardRows`.

Reload the plugin after a change without restarting the shell:

```bash
dms ipc call plugins reload displayOutput
dms ipc call plugins status displayOutput
```

## Contributing

This project grew out of tinkering with my own daily setup, not a formal development cycle. If you find bugs, have ideas or want to make it better, feel free to open an issue, send a pull request, or fork it. I review things at a relaxed pace.

## Credits

- [felri](https://github.com/felri) — the [Display Manager](https://github.com/felri/display-manager-plugin-niri-dank-linux) plugin this feature set follows.
- [Lucyfire](https://github.com/Lucyfire) — the original [Display Settings](https://github.com/Lucyfire/dms-plugins/tree/master/displaySettings) plugin.
- [Claude Code](https://claude.com/claude-code) by Anthropic — pair-programmed the rewrite: niri/Hyprland backends, DMS profile integration, testing and fixes.

## License

MIT License - See LICENSE file for details
