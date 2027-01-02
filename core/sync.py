"""Export a reviewed subset of live preferences to the current git checkout."""
import argparse
import difflib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.i18n import tr
from core import shortcuts
from core import backup as install
from core.installer import check_home

NIRI = ".config/niri/config.kdl"
DMS = ".config/dms/settings.json"
PALETTE = ".local/state/dms/dms-colors.json"
PLUGINS = ".config/dms/plugin_settings.json"
FRAGMENTS = ("alttab", "animations", "binds", "colors", "cursor", "input", "layout", "windowrules")
# New DMS fields are private by default. Only these sections travel between machines.
PREFERENCES = """
currentThemeName currentThemeCategory matugenSpec matugenSurfaceTint iconThemeDark iconFolderRecolor
cursorSettings fontFamily terminalOpacity terminalPalette darkSurfaceStyle popupTransparency
niriLayoutRadiusOverride foregroundLayerTransparency blurLayerOutlineOpacity blurForegroundLayers
m3ElevationEnabled barElevationEnabled popoutElevationEnabled barConfigs controlCenterEditLayout
controlCenterWidgets controlCenterColumns controlCenterRows screenCornersEnabled screenCornerRadius
screenCornersOverFullscreen settingsWindowLayout floatingWindowSyncGlobal motionDuration springBounce
motionEffect compositorAnimationPreset switchStateIcons frameEnabled keybindsModifierStyle
widgetColorMode widgetBackgroundColor launcherStyle notificationPopupPosition
osdAlwaysShowValue osdPosition audioShowStreamDevices useSystemSoundTheme keyboardNumlock
focusFollowsMouse mouseNaturalScroll mouseAccelProfile mouseMiddleEmulation touchpadNaturalScroll
touchpadAccelProfile clockFormat showSeconds showWeekNumber clockDateFormat lockDateFormat
screenshotAnnotate screenshotHud niriLayoutGapsOverride niriLayoutBorderSize dashTabs
audioVisualizerEnabled scrollTitleEnabled reduceMotion
""".split()
BLOCKED = re.compile(
    r"(?i)-----BEGIN [^-]*PRIVATE KEY|github_pat_|gh[pousr]_[a-z0-9]{20,}|sk-[a-z0-9_-]{16,}"
    r"|(?:password|passwd|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key|"
    r"latitude|longitude|ssid|serialnumber|email|username|location|history|customcommand)\b"
    r"|bearer\s|[a-z]+://|/home/|/root/|/run/user/|/tmp/|/mnt/|/media/|\.ssh/|\.env\b"
    r"|(?:\d{1,3}\.){3}\d{1,3}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|[0-9a-f]{32,}"
    r"|mac[-_ ]?(os|tahoe)|white[-_ ]?sur|big[-_ ]?sur|apple[-_ ]?cursors|niri-session-look"
)


def protect(name, old, new):
    # Also check new comments and free-form commands. Don't print rejected values.
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith("+ ") and (BLOCKED.search(line) or any(ord(c) < 32 and c != "\t" for c in line)):
            raise ValueError(tr("Possible private data, host path or excluded theme in {0}. Sync stopped.").format(name))


def load_text(root, name):
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError(tr("Missing file or invalid path. Cannot sync {0}").format(name))
    return path.read_text(encoding="utf-8")


def portable_niri(text):
    text = shortcuts.localize(text, "en")
    text = text.replace('spawn-sh-at-startup "exec ~/.local/bin/niri-dms-start"',
                        'spawn-sh-at-startup "exec ~/.local/bin/niriflow-session"')
    # Keep the machine's terminal selection out of the shared template.
    text = text.replace('TERMINAL "ghostty"', 'TERMINAL "kitty"')
    text = text.replace('Ctrl+Alt+T hotkey-overlay-title="Open a Terminal: Ghostty" { spawn "ghostty"; }',
                        'Ctrl+Alt+T hotkey-overlay-title="Open a Terminal: Kitty" { spawn "kitty"; }')
    # Ignore transformations made by the installer on a new machine.
    text = re.sub(r'(?m)^ *render-drm-device .*\n', '', text)
    # Older installs enabled this timing diagnostic on every GPU.
    text = re.sub(r'(?m)^[ \t]*emulate-zero-presentation-time[ \t]*\n', '', text)
    text = re.sub(r'(?m)^spawn-at-startup "/home/[^/]+/\.local/bin/dms-open-cheatsheet"$',
                  'spawn-sh-at-startup "exec ~/.local/bin/dms-open-cheatsheet"', text)
    return text.replace('spawn-at-startup "dms" "run"',
                        'spawn-sh-at-startup "exec ~/.local/bin/niriflow-session"')


def matches_old_template(live, template):
    """Compare old example-heavy installs without exporting their sample blocks."""
    if not live.startswith("// This config is in the KDL format"):
        return False

    def directives(text):
        text = re.sub(r"(?ms)^/-(?:output|window-rule) [^\n]*?\{.*?^\}", "", text)
        lines = [s.strip() for s in text.splitlines() if s.strip() and not s.strip().startswith("//")]
        # The standalone XWayland installer appended the include at the end.
        include = 'include optional=true "niriflow-xwayland.kdl"'
        if lines and lines[-1] == include:
            lines.insert(0, lines.pop())
        return "\n".join(lines).replace(" {\n}", " {}")

    old = directives(live)
    # Early installations had one identical opacity/blur rule per terminal.
    shared = 'opacity 1.0\nbackground-effect { blur true; }'
    ghostty = r'match app-id=r#"^com\.mitchellh\.ghostty$"#'
    old = old.replace(f'{shared}\n}}\nwindow-rule {{\n{ghostty}', ghostty)
    return old == directives(template)


def portable_docks(docks, defaults):
    # Live pin slots include personal app IDs and folders. Only publish the
    # repository's slots, immediately before the running-apps widget.
    pins = {dock["id"]: [x for x in dock.get("order", []) if x.startswith("pin:")]
            for dock in defaults}
    for dock in docks:
        widgets = {item["id"]: item["widgetId"] for item in dock.get("widgets", [])}
        order = [x for x in dock.get("order", []) if not x.startswith("pin:") and x in widgets]
        index = next((i for i, x in enumerate(order) if widgets[x] == "appsDock"), len(order))
        order[index:index] = pins.get(dock["id"], [])
        dock["order"] = order
    return docks


def palette_matches(template, value):
    # The state directory also contains private session data. Only allow the
    # existing palette slots, hex colours and the light/dark mode selector.
    if isinstance(template, dict):
        return (isinstance(value, dict) and template.keys() == value.keys()
                and all(palette_matches(template[key], value[key]) for key in template))
    if template in ("light", "dark"):
        return value in ("light", "dark")
    return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value))


def changes(home, repo):
    result = {}
    names = [NIRI, DMS, PLUGINS] + [f".config/niri/dms/{x}.kdl" for x in FRAGMENTS]
    if (repo / PALETTE).is_file() and (home / PALETTE).is_file():
        names.append(PALETTE)
    for name in names:
        old = load_text(repo, name)
        if name not in (NIRI, DMS) and not (home / name).exists():
            continue
        new = load_text(home, name)
        if name == PALETTE:
            baseline, palette = json.loads(old), json.loads(new)
            if not palette_matches(baseline, palette):
                raise ValueError(tr("Unknown DMS palette fields or invalid colors. Sync stopped."))
            if baseline == palette:
                continue
        elif name in (DMS, PLUGINS):
            base, values = json.loads(old), json.loads(new)
            if not isinstance(values, dict):
                raise ValueError(tr("{0} must contain a JSON object").format(name))
            if name == DMS:
                # Export card positions, never free-form options from plugins.
                if "dashCards" in values:
                    cards = values["dashCards"]
                    if not isinstance(cards, list) or not all(
                        isinstance(card, dict) and isinstance(card.get("id"), str)
                        and re.fullmatch(r"[a-zA-Z0-9_.-]+", card["id"])
                        and all(k in ("w", "h", "col", "row") and type(v) is int
                                for k, v in card.items() if k != "id")
                        for card in cards
                    ):
                        raise ValueError(tr("Dashboard tiles contain data outside the layout. Sync stopped."))
                    base["dashCards"] = cards
                else:
                    base.pop("dashCards", None)
                if values.get("dashOptions") == {}:
                    base["dashOptions"] = {}
                if "dockConfigs" in values:
                    base["dockConfigs"] = portable_docks(values["dockConfigs"], base.get("dockConfigs", []))
                for key in PREFERENCES:
                    if key == "fontFamily":
                        selection = home / install.fonts.STATE / "selection"
                        if selection.is_file() and not selection.is_symlink():
                            profile = selection.read_text().partition(" ")[0]
                            if values.get(key) == install.fonts.PROFILES.get(profile, ("",))[0]:
                                continue
                    if key in values:
                        base[key] = values[key]
                    else:
                        base.pop(key, None)  # DMS omits settings reset to their defaults.
            else:
                for plugin, keys in (("displayOutput", ("enabled", "autoFallback", "restoreWorkspaces", "showDdc")),
                                     ("remoteDesktop", ("enabled",)),
                                     ("flowUpdate", ("enabled",))):
                    for key in keys:
                        val = values.get(plugin, {}).get(key)
                        if type(val) is bool:
                            base[plugin][key] = val
            if base == json.loads(old):
                continue
            new = json.dumps(base, ensure_ascii=False, indent=2)
        elif name == ".config/niri/dms/binds.kdl":
            new = shortcuts.localize(new, "en")
        elif name == NIRI:
            new = portable_niri(new)
            previous = portable_niri(old)
            clipboard = 'spawn-sh-at-startup "wl-paste --watch cliphist store"'
            if clipboard not in new:
                previous = previous.replace(clipboard, "")
            if new == previous or matches_old_template(new, previous):
                continue
        if old != new:
            protect(name, old, new)
            result[name] = (old, new)
    return result


def git(*args):
    return subprocess.check_output(["git", *args], cwd=install.ROOT, text=True).strip()


def clean_main():
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError(tr("Sync requires a clean main branch. Local changes preserved."))
    return git("rev-parse", "HEAD")


def publish(delta):
    head = clean_main()
    git("fetch", "origin", "main")
    if git("rev-parse", "FETCH_HEAD") != head:
        raise ValueError(tr("Local revision differs from origin/main. Check your branch first."))
    print(tr("These changes will be public on origin/main. Review commands, app names and all text."))
    if input(tr("Type PUSH to publish, or anything else to cancel > ")) != "PUSH":
        print(tr("Cancelled."))
        return
    if clean_main() != head:
        raise ValueError(tr("Repository changed after preview. Stopped."))
    for name, (old, new) in delta.items():
        if load_text(install.ROOT, name) != old:
            raise ValueError(tr("{0} changed after preview").format(name))
        (install.ROOT / name).write_text(new, encoding="utf-8")
    git("commit", "--only", "-m", "Sync reviewed niri and DMS preferences", "--", *delta)
    git("push", "origin", "HEAD:refs/heads/main")
    print(tr("Pushed {0}").format(git('rev-parse', '--short', 'HEAD')))


def main():
    parser = argparse.ArgumentParser(prog="./sync.sh", description=tr("Preview only by default. No changes or uploads."))
    parser.add_argument("--push", action="store_true", help=tr("Preview and confirm before publishing to origin/main"))
    args = parser.parse_args()
    check_home()
    delta = changes(install.HOME, install.ROOT)
    if not delta:
        print(tr("No shareable configuration changes."))
        return
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        install.copy(install.ROOT / ".config/niri", stage / ".config/niri")
        for name, (old, new) in delta.items():
            if name.endswith(".kdl"):
                (stage / name).write_text(new, encoding="utf-8")
        subprocess.run(["niri", "validate", "-c", str(stage / NIRI)], check=True)
    for name, (old, new) in delta.items():
        print("\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), tr("repo/") + name,
                                             tr("local/") + name, lineterm="")))
    if args.push:
        publish(delta)
    else:
        print(tr("Preview only. Review changes, then run ./sync.sh --push to confirm."))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, AttributeError, EOFError, subprocess.CalledProcessError) as error:
        sys.exit(tr("Sync failed: {0}").format(error))
