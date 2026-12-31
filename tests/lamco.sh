#!/usr/bin/env bash
# shellcheck disable=SC2032  # sudo is itself a mock, not an external command.
# Run with a private PATH and no real package manager, network or systemd.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
source ./distros/packages.sh
source ./modules/rdp/package.sh
umask 077
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME="$sandbox/home" XDG_STATE_HOME="$sandbox/state" XDG_CACHE_HOME="$sandbox/cache"
mkdir "$HOME" "$sandbox/bin"
for cmd in mktemp rm mkdir touch chmod grep cat; do
    ln -s "$(command -v "$cmd")" "$sandbox/bin/$cmd"
done
export PATH="$sandbox/bin"
log="$sandbox/commands"
pending="$XDG_STATE_HOME/niri-dms/lamco-first-install"
reset_test() {
    ID=$1 VERSION_ID=$2 mock_arch=$3 repo=no fail=no
    rm -f "$pending" "$sandbox/bin/lamco-rdp-server"
    : >"$log"
}

rpm() { echo "$mock_arch"; }
rpmkeys() {
    local fingerprint=ca11f781516743d5d9a1a12f17b95b68a50cd3a7
    [[ $1 == --dbpath && $2 == "$PWD/rpm-keys" ]] || exit 1
    case "$3" in
        --import) [[ $4 == release.gpg && -s $4 && $fail != import ]] ;;
        --list)
            if [[ $fail == fingerprint ]]; then echo incorrect
            else echo "$fingerprint test key"; fi ;;
        --checksig)
            if [[ $fail == signature ]]; then return 1; fi
            if [[ $fail != unsigned ]]; then
                echo "Header OpenPGP V4 RSA/SHA512 signature, key fingerprint: $fingerprint: OK"
            fi
            echo 'Header SHA256 digest: OK' ;;
        *) exit 1 ;;
    esac
}
dpkg() { echo "$mock_arch"; }
pacman() { [[ $repo == yes ]]; }
dnf() { if [[ $repo == yes ]]; then echo lamco-rdp-server; fi; }
installed() {
    touch "$sandbox/bin/lamco-rdp-server"
    chmod 700 "$sandbox/bin/lamco-rdp-server"
}
sudo() {
    if [[ $1 == dnf && $(umask) != 0022 ]]; then exit 1; fi
    echo "sudo $*" >>"$log"
    case "$1 $2" in
        'systemctl --global') [[ $fail != global ]] ;;
        'pacman -S') if [[ $* == *lamco-rdp-server* ]]; then installed; fi ;;
        'apt-get --no-remove'|'dnf install') installed ;;
        *) echo "unexpected sudo $*" >&2; exit 1 ;;
    esac
}
makepkg() {
    echo "makepkg $*" >>"$log"
    test -s PKGBUILD && test -s lamco-rdp-server.install || exit 1
    installed
}
systemctl() {
    echo "systemctl $*" >>"$log"
    case "$*" in
        '--user show -p Version --value') [[ $fail != bus ]] ;;
        '--user show '*)
            echo LoadState=loaded
            echo ActiveState=inactive
            if [[ $fail == enabled && $3 == "$lamco_socket" ]]; then
                echo UnitFileState=enabled
            else
                echo UnitFileState=disabled
            fi ;;
        '--user daemon-reload'|'--user disable --now '*) ;;
        *) exit 1 ;;
    esac
}
curl() { return 91; }  # The downloader is mocked, but curl is present.
download_verified() {
    echo "download $1 $2" >>"$log"
    [[ $fail != hash ]] || return 1
    printf 'test package\n' > "$2"
}

check_new() {
    install_lamco
    grep -Fq -- "$1" "$log"
    grep -Fxq "sudo systemctl --global disable $lamco_socket $lamco_service" "$log"
    grep -Fxq "systemctl --user disable --now $lamco_socket $lamco_service" "$log"
    test ! -f "$pending"
    # An existing user's enabled service must survive a reinstall.
    : > "$log"
    install_lamco
    test ! -s "$log"
}

reset_test arch rolling x86_64
check_new 'makepkg --syncdeps --install --needed'
reset_test cachyos rolling x86_64
repo=yes
check_new 'sudo pacman -S --needed lamco-rdp-server'
reset_test fedora 45 x86_64
check_new 'fc45.x86_64.rpm'
reset_test fedora 44 aarch64
check_new 'fc44.aarch64.rpm'
reset_test fedora 45 x86_64
repo=yes
check_new 'sudo dnf install lamco-rdp-server'
reset_test ubuntu 26.04 amd64
check_new '_amd64.deb'
reset_test debian 13 arm64
check_new '_arm64.deb'

# Use a subshell so that errexit stays enabled inside the installer.
expect_failure() {
    local rc
    set +e
    (set -e; install_lamco)
    rc=$?
    set -e
    test "$rc" -ne 0
}
for failcase in hash bus; do
    reset_test ubuntu 26.04 amd64
    fail=$failcase
    expect_failure
    test ! -f "$pending"
    if grep -q '^sudo ' "$log"; then exit 1; fi
done
for failcase in import fingerprint signature unsigned; do
    reset_test fedora 45 x86_64
    fail=$failcase
    expect_failure
    test ! -f "$pending"
    if grep -q '^sudo ' "$log"; then exit 1; fi
done
for failcase in global enabled; do
    reset_test fedora 45 x86_64
    fail=$failcase
    expect_failure
    test -f "$pending"
    fail=no
    : > "$log"
    install_lamco
    grep -q -- '--global disable' "$log"
    if grep -q '^download ' "$log"; then exit 1; fi
    test ! -f "$pending"
done
echo 'Lamco installer tests PASS'
