#!/usr/bin/env bash
# shellcheck disable=SC2032  # The mock systemctl never runs via sudo.
# No package manager, network or user bus. Exercise the real deployment decisions.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
source ./distros/packages.sh
source ./modules/rdp/package.sh
source ./modules/rdp/lamco-disconnect.sh
umask 077
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export XDG_STATE_HOME="$sandbox/state" HOME="$sandbox/home" XDG_CACHE_HOME="$sandbox/cache"
target=$HOME/.local/lib/dms-lamco-1.4.6
conf=$HOME/.config/systemd/user/$lamco_service.d/80-dms-disconnect.conf
native=1.4.6 state=inactive effective=yes fail=no
lamco_native_version() { echo "lamco-rdp-server $native"; }
systemctl() {
    case "$*" in
        "--user show $lamco_service -p ActiveState --value") echo "$state" ;;
        "--user show $lamco_service -p ExecStart --value")
            if [[ $effective == yes && -f $conf ]]; then echo "{ path=$target/launch ; }"; fi ;;
        '--user daemon-reload') echo reload >>"$sandbox/events" ;;
        *) echo "Unexpected service operation: $*" >&2; exit 1 ;;
    esac
}
lamco_build_deps() { echo deps >>"$sandbox/events"; }
lamco_rust() { :; }
download_verified() {
    [[ $1 == lamco-source && $2 == lamco-rdp-server-1.4.6.tar.xz && $fail != hash ]]
}
lamco_tool() {
    case "$1" in
        lamco-capture.py|lamco-cursor.py|lamco-desktop.py|capture_gate.rs) : ;;
        build-lamco-disconnect.sh)
            cat >"$1" <<'SH'
set -eu
bin=$XDG_CACHE_HOME/dms-lamco.test/target/release/lamco-rdp-server
mkdir -p "$(dirname "$bin")"
printf '%s\n' '#!/bin/bash' '# NiriFlow pointer' '# NiriFlowDesktop' '# Desktop disconnect: Deactivate All queued' '# DMS capture: fresh frame sent' '# DMS capture: released idle stream' 'echo lamco-rdp-server 1.4.6' >"$bin"
SH
            ;;
        use-lamco-disconnect.sh)
            cat >"$1" <<'SH'
set -eu
test -d "$1"
base=$HOME/.local/lib/dms-lamco-1.4.6
drop=$HOME/.config/systemd/user/app-io.lamco.rdp-server.service.d/80-dms-disconnect.conf
mkdir -p "$base" "$(dirname "$drop")" "$HOME/.local/bin"
cp "$1/target/release/lamco-rdp-server" "$base/"
touch "$base/launch" "$HOME/.local/bin/lamco-rdp-rollback"
chmod 700 "$base/"* "$HOME/.local/bin/lamco-rdp-rollback"
echo 'ExecStart=%h/.local/lib/dms-lamco-1.4.6/launch' >"$drop"
SH
            ;;
        *) exit 1 ;;
    esac
}
reject() {
    local rc
    set +e
    install_lamco_fix "$@"
    rc=$?
    set -e
    test "$rc" -ne 0
}
native=1.5.0
reject
native=1.4.6 state=active
reject
test ! -f "$sandbox/events"
state=inactive fail=hash
reject
test ! -e "$conf"
test -z "$(ls -A "$XDG_CACHE_HOME")"
fail=no
install_lamco_fix
test -f "$conf"
test -z "$(ls -A "$XDG_CACHE_HOME")"
: > "$sandbox/events"
state=active
install_lamco_fix
effective=no
reject
test ! -s "$sandbox/events"
# Upgrade the former disconnect-only build, without restarting or losing rollback.
effective=yes
sed -i '/DMS capture/d' "$target/lamco-rdp-server"
cp "$target/lamco-rdp-server" "$sandbox/previous"
fail='hash'
reject
cmp "$sandbox/previous" "$target/lamco-rdp-server"
fail=no
install_lamco_fix
cmp "$sandbox/previous" "${XDG_STATE_HOME:-$HOME/.local/state}"/niri-dms/lamco-capture.*/lamco-rdp-server
grep -q 'DMS capture' "$target/lamco-rdp-server"
install_lamco_fix
test "$(cat "$sandbox/events")" = $'deps\ndeps'
# An earlier hotplug build keeps a cast open even after the client leaves.
: > "$sandbox/events"
sed -i '/released idle stream/d' "$target/lamco-rdp-server"
install_lamco_fix
grep -q 'released idle stream' "$target/lamco-rdp-server"
install_lamco_fix
test "$(cat "$sandbox/events")" = deps
: > "$sandbox/events"
sed -i '/NiriFlowDesktop/d' "$target/lamco-rdp-server"
install_lamco_fix
grep -q NiriFlowDesktop "$target/lamco-rdp-server"
install_lamco_fix
test "$(cat "$sandbox/events")" = deps
: > "$sandbox/events"
effective=no
mv "$conf" "$target/disabled.conf"
install_lamco_fix
test ! -f "$conf"
reject --lamco-only
test -f "$target/disabled.conf"
effective=yes
install_lamco_fix --lamco-only
test -f "$conf"
test "$(cat "$sandbox/events")" = $'reload\nreload\nreload'
sed -i '/Deactivate All/d' "$target/lamco-rdp-server"
reject
echo 'Lamco disconnect installer tests PASS'
