#!/usr/bin/env bash
# shellcheck disable=SC2032  # The mock systemctl never runs via sudo.
# No package manager, network or user bus. Exercise the real deployment decisions.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
source ./packages.sh
source ./lamco.sh
source ./modules/rdp/lamco-disconnect.sh
umask 077
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME="$sandbox/home" XDG_CACHE_HOME="$sandbox/cache"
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
    [[ $1 == "$lamco_release/lamco-rdp-server-1.4.6.tar.xz" && ${#3} == 64 && $fail != hash ]]
}
lamco_tool() {
    [[ ${#2} == 64 ]]
    case "$1" in
        build-lamco-disconnect.sh)
            # shellcheck disable=SC2016  # Expanded by the simulated build script.
            echo 'mkdir "$XDG_CACHE_HOME/dms-lamco.test"' >"$1" ;;
        use-lamco-disconnect.sh)
            cat >"$1" <<'SH'
set -eu
test -d "$1"
base=$HOME/.local/lib/dms-lamco-1.4.6
drop=$HOME/.config/systemd/user/app-io.lamco.rdp-server.service.d/80-dms-disconnect.conf
mkdir -p "$base" "$(dirname "$drop")" "$HOME/.local/bin"
printf '%s\n' '#!/bin/bash' '# Desktop disconnect: Deactivate All queued' 'echo lamco-rdp-server 1.4.6' >"$base/lamco-rdp-server"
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
