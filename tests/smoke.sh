#!/usr/bin/env bash
# Use the actual binaries, but never start a desktop or install packages.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME="$sandbox/new user"
unset XDG_RUNTIME_DIR XDG_CONFIG_HOME XDG_STATE_HOME XDG_CACHE_HOME XDG_DATA_HOME NIRI_CONFIG DBUS_SESSION_BUS_ADDRESS
mkdir "$HOME"
install_config() { python3 -IB core/installer.py "$@"; }
install_config --check
test ! -e "$HOME/.config/niri/config.kdl"
install_config --config-only
niri validate
test -x "$HOME/.local/bin/niriflow-session"
grep -Fxq kitty.desktop "$HOME/.config/xdg-terminals.list"
grep -q 'spawn "kitty"' "$HOME/.config/niri/config.kdl"
grep -Fxq 'include niri-dms.conf' "$HOME/.config/kitty/kitty.conf"
kitty +runpy 'from kitty.cli import create_opts, parse_args
c = create_opts(parse_args([])[0])
if c.background_opacity != 0.85 or c.font_size != 12.0:
    raise SystemExit("Kitty style was not loaded")'
if ! command -v nautilus >/dev/null; then
    if grep -q 'org.gnome.Nautilus' "$HOME"/{.config/dms/settings.json,.local/state/dms/session.json}; then exit 1; fi
fi
test -f "$HOME/.config/dms/plugins/remoteDesktop/rdp.py"
for plugin in displayOutput remoteDesktop flowSearch; do
    test -L "$HOME/.config/dms/plugins/$plugin"
    test -f "$HOME/.config/dms/plugins/$plugin.meta"
done
python3 -B -c 'from pathlib import Path; from core import plugins as plugin_sources; print(plugin_sources.verify(Path.home()))'

grep -q 'plugin_remoteDesktop' "$HOME/.config/dms/settings.json"
grep -q '"remoteDesktop"' "$HOME/.config/dms/plugin_settings.json"
test -L "$HOME/.icons/Bibata-Modern-Ice/cursors/default"
if grep -E '(/home/geshaw|render-drm-device|HDMI-A-2|eDP-1)' "$HOME"/.config/niri/dms/outputs.kdl \
   "$HOME"/.config/dms/{settings,plugin_settings}.json "$HOME"/.local/state/dms/session.json; then exit 1; fi
if grep -E '(/home/geshaw|render-drm-device)' "$HOME"/.config/niri/config.kdl; then exit 1; fi
backup="$HOME/.local/state/niriflow/backups"
install_config --restore "$backup"/*
test ! -e "$HOME/.config/niri/config.kdl"
test ! -e "$HOME/.config/dms/plugins/remoteDesktop"
test ! -L "$HOME/.config/dms/plugins/remoteDesktop"
test ! -e "$HOME/.config/dms/plugins/displayOutput.meta"
test ! -e "$HOME/.config/xdg-terminals.list"
test ! -e "$HOME/.config/kitty/kitty.conf"
test ! -e "$HOME/.config/kitty/niri-dms.conf"
printf 'old\n' > "$HOME/.config/niri/config.kdl"
echo '{"wallpaperPath":"/new.png","launcherQueryHistory":["local"]}' > "$HOME/.local/state/dms/session.json"
echo '{"existing":{"enabled":true}}' > "$HOME/.config/dms/plugin_settings.json"
echo '{"plugins":{"existing":{"repo":"local"}}}' > "$HOME/.config/dms/plugins.lock.json"
echo 'local' > "$HOME/.config/dms/monitors.json"
echo 'private' > "$HOME/.local/state/dms/appusage.json"
mkdir -p "$HOME/.config/niri/dms"
echo 'output "DP-3" { scale 1; }' > "$HOME/.config/niri/dms/outputs.kdl"
install_config --config-only
orig=$(grep -lFx old "$backup"/*/.config/niri/config.kdl)
install_config --config-only
niri validate
grep -q 'DP-3' "$HOME/.config/niri/dms/outputs.kdl"
grep -q existing "$HOME/.config/dms/plugin_settings.json"
grep -q existing "$HOME/.config/dms/plugins.lock.json"
grep -q '/new.png' "$HOME/.local/state/dms/session.json"
grep -q 'local' "$HOME/.local/state/dms/session.json"
grep -qx 'local' "$HOME/.config/dms/monitors.json"
grep -qx 'private' "$HOME/.local/state/dms/appusage.json"
install_config --restore "${orig%/.config/niri/config.kdl}"
grep -qx old "$HOME/.config/niri/config.kdl"
if command -v ghostty >/dev/null; then
    NIRI_DMS_TERMINALS=both NIRI_DMS_DEFAULT=ghostty install_config --config-only
    ghostty +validate-config
    ghostty +show-config >"$sandbox/ghostty.out"
    grep -Fxq 'background-opacity = 0.85' "$sandbox/ghostty.out"
    grep -Fq 'niri-dms.css' "$sandbox/ghostty.out"
    grep -q 'spawn "ghostty"' "$HOME/.config/niri/config.kdl"
    install_config --restore "${orig%/.config/niri/config.kdl}"
fi
echo 'bad json' > "$HOME/.config/dms/plugin_settings.json"
if install_config --config-only; then exit 1; fi
grep -qx old "$HOME/.config/niri/config.kdl"
echo "PASS"
