#!/usr/bin/env bash
# shellcheck disable=SC2032  # sudo itself only records the requested packages.
# No real packages, DNF repositories, or desktop session.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
source ./modules/terminals/select.sh
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME="$sandbox"
log=$HOME/packages
sudo() { echo "$*" >>"$log"; }
pacman() { :; }
dnf() {
    case "$*" in
        'copr --help') return 0 ;;
        '-q repoquery '*) printf '%s\n' "${@:5}" ;;
        *) exit 1 ;;
    esac
}
apt-cache() { :; }
dpkg() { [[ $* == "--compare-versions 26.04 ge 26.04" ]]; }
for choice in kitty ghostty both; do
    select_terminals '' "$choice" ''
    source ./distros/packages.sh
    case "$choice" in
        both) want='kitty ghostty' ;;
        *) want=$choice ;;
    esac
    for ID in fedora arch cachyos ubuntu; do
        VERSION_ID=26.04
        : > "$log"
        install_terminal_packages
        install_packages install >/dev/null
        test "$(grep -cw "$want" "$log")" = 2
        case "$choice" in
            kitty) if grep -qw ghostty "$log"; then exit 1; fi ;;
            ghostty) if grep -qw kitty "$log"; then exit 1; fi ;;
        esac
    done
done
mkdir -p "$HOME/.local/state/niri-dms"
echo both:ghostty >"$HOME/.local/state/niri-dms/terminal-selection"
select_terminals --check '' ''
test "$NIRI_DMS_TERMINALS:$NIRI_DMS_DEFAULT" = both:ghostty
# Exercise the actual menu in a pseudo-terminal, including retry and Enter.
python3 - <<'PY'
import os, pty, subprocess
for answer, expected in [('1','kitty:kitty'), ('2','ghostty:ghostty'), ('3','both:kitty'),
                         ('4','both:ghostty'), ('','both:ghostty'), ('x\n2','ghostty:ghostty')]:
    master, slave = pty.openpty()
    try:
        os.write(master, (answer+'\n').encode())
        run = subprocess.run(['bash', '-ec', 'source ./modules/terminals/select.sh; select_terminals "" "" ""; echo "$NIRI_DMS_TERMINALS:$NIRI_DMS_DEFAULT"'],
                             stdin=slave, capture_output=True, text=True, check=True, timeout=5)
        assert run.stdout.splitlines()[-1] == expected, run
    finally:
        os.close(master)
        os.close(slave)
PY
echo 'Terminal selection PASS'

# Check installer menus in both console and graphical terminal environments.
python3 -B tests/test_console.py
