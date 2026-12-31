#!/usr/bin/env bash
# shellcheck disable=SC2032  # sudo and systemctl are both mocks.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
log=$sandbox/log
# Test the real file probes without depending on the host desktop.
sed -e "s|/etc/|$sandbox/etc/|g" -e "s|/run/|$sandbox/run/|g" \
    -e "s|/usr/|$sandbox/usr/|g" ./modules/greeter/install.sh > "$sandbox/greeter.sh"
# shellcheck disable=SC1091
source "$sandbox/greeter.sh"
source ./distros/packages.sh
umask 077
ID=fedora
mock_state=not-found
mock_units='sshd.service enabled enabled'
mkdir -p "$sandbox"/{etc/greetd,usr/bin,usr/share/wayland-sessions}
touch "$sandbox/usr/bin/dms-greeter" "$sandbox/usr/share/wayland-sessions/niri.desktop"
chmod 755 "$sandbox/usr/bin/dms-greeter"
echo multi-user.target > "$sandbox/target"
echo 'LANG="zh_CN.UTF-8"' >"$sandbox/etc/locale.conf"
id() {
    case "$1" in
        -u) echo 981 ;;
        -gn) echo greeter ;;
        *) return 1 ;;
    esac
}
systemctl() {
    case "$1 ${2-} ${3-}" in
        'show -p LoadState') [[ $mock_state != error ]] || return 1; echo "$mock_state" ;;
        'show -p Id') if [[ -f $sandbox/enabled ]]; then echo greetd.service; else echo display-manager.service; fi ;;
        'get-default  ') cat "$sandbox/target" ;;
        'list-unit-files '*) echo "$mock_units" ;;
        'is-enabled --quiet greetd.service') test -f "$sandbox/enabled" ;;
        *) return 1 ;;
    esac
}
sudo() {
    echo "$*" >> "$log"
    case "$*" in
        'dnf install greetd dux-greeter') [[ $(umask) == 0022 ]]; echo graphical.target > "$sandbox/target" ;;
        'install -m 0644 /dev/stdin '*) cat > "$sandbox/etc/greetd/config.toml" ;;
        'install -d '*|'restorecon '*) ;;
        'systemctl enable greetd.service') touch "$sandbox/enabled" ;;
        'systemctl disable greetd.service') unlink "$sandbox/enabled" ;;
        'systemctl set-default '*) echo "$3" > "$sandbox/target" ;;
        *) echo "unexpected sudo $*" >&2; return 1 ;;
    esac
}

for dm in gdm gdm3 lightdm sddm ly@ cosmic-greeter plasmalogin greetd; do
    mock_units="$dm.service disabled disabled"
    install_greeter
done
mock_units='sshd.service enabled enabled'
mock_state=loaded
install_greeter
mock_state=not-found
ln -s /nonexistent "$sandbox/etc/greetd/config.toml"
install_greeter
unlink "$sandbox/etc/greetd/config.toml"
mock_state=error
if install_greeter; then exit 1; fi
test ! -s "$log"
mock_state=not-found
# Failure after the RPM changed the boot target must restore it.
chmod 644 "$sandbox/usr/bin/dms-greeter"
set +e
(set -e; install_greeter)
rc=$?
set -e
[[ $rc != 0 && $(systemctl get-default) == multi-user.target ]]
chmod 755 "$sandbox/usr/bin/dms-greeter"
: > "$log"
install_greeter
install_greeter
[[ $(umask) == 0077 && $(systemctl get-default) == graphical.target ]]
[[ $(grep -c '^dnf install' "$log") == 1 ]]
grep -Fq 'env LANG=zh_CN.UTF-8' "$sandbox/etc/greetd/config.toml"
grep -Fq 'dms-greeter --command niri' "$sandbox/etc/greetd/config.toml"
grep -Fxq 'user = "greeter"' "$sandbox/etc/greetd/config.toml"
echo 'Greeter installer tests PASS'
