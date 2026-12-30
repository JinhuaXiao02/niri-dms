#!/usr/bin/env bash
# Called from the user service generated from vmware-user.desktop.
set -eu
dir=$(dirname -- "$0")
desktop=${XDG_CURRENT_DESKTOP:-}
if [[ ${desktop,,} == niri && -n ${WAYLAND_DISPLAY:-} ]] &&
   [[ $(systemd-detect-virt 2>/dev/null) == vmware ]] &&
   [[ $(vmware-toolbox-cmd -v) == 13.1.10.* ]] && [[ -f $dir/plugins/libdndcp.so ]]; then
    # vmusr 13.1.10 expects a size-prefixed environment via --envFd. With
    # no privileged wrapper the environment is already present. Zero length
    # means no extra variables. No root, uinput or vmblock descriptor needed.
    export LC_ALL=C.UTF-8
    exec /usr/bin/vmtoolsd -n vmusr --plugin-path "$dir/plugins" --envFd 3 3</dev/zero
fi
exec /usr/bin/vmware-user-suid-wrapper
