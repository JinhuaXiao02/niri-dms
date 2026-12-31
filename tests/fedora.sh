#!/usr/bin/env bash
# shellcheck disable=SC2032  # Both sudo and dnf are shell mocks.
# Simulate DNF5 writing policy files as root and reading them as a user.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
source ./distros/packages.sh
umask 077
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT

sudo() {
    case "$*" in
        'dnf copr enable '*) : > "$sandbox/${4//\//:}.conf" ;;
        'dnf install niri dms '*) : > "$sandbox/packages.toml" ;;
        *) return 1 ;;
    esac
}
dnf() {
    if [[ $* == 'copr --help' ]]; then return 0; fi
    [[ $* == '-q repoquery '* ]] || return 1
    local name
    for name in duxlabs:dux-repo duxlabs:dms yalter:niri; do
        [[ $(stat -c %a "$sandbox/$name.conf") == 644 ]] || return 1
    done
    printf '%s\n' "${common[@]}" "${companions[@]}"
}

ID=fedora install_fedora
[[ $(stat -c %a "$sandbox/packages.toml") == 644 && $(umask) == 0077 ]]
echo 'Fedora DNF permissions PASS'
