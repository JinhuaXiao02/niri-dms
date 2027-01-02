#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/../.."
# shellcheck source=core/console.sh
. ./core/console.sh
[[ -n ${NIRIFLOW_INSTALL_LANG:-} ]] || install_language
(( EUID != 0 )) || { install_text "请使用桌面账户运行。" "Run from your desktop account." >&2; exit 1; }
module=$PWD/modules/xwayland
case "${1:-}" in
    --rollback) exec python3 -IB "$module/manage.py" rollback ;;
    --auto|'') ;;
    *) exit 2 ;;
esac
if [[ ${1:-} == --auto && -f $HOME/.local/lib/niriflow/xwayland/disabled ]]; then
    install_text "已保留 XWayland 回退选择。" "Keeping the XWayland rollback."
    exit 0
fi
. ./distros/packages.sh
stock=/usr/bin/xwayland-satellite
expected=$(resource_version xwayland-satellite)
if [[ ! -x $stock ]] || ! actual=$("$stock" -version) || [[ ${actual#v} != "$expected" ]]; then
    install_text "XWayland 动态标题栏需要系统 xwayland-satellite $expected，保留原设置。" "Adaptive XWayland title bars require xwayland-satellite $expected. Settings unchanged." >&2
    [[ ${1:-} == --auto ]] && exit 0
    exit 1
fi
if python3 -IB "$module/manage.py" cached; then
    if [[ ${1:-} == --auto ]]; then touch "$2/cached"; exit 0; fi
    exec python3 -IB "$module/manage.py" enable
fi
if [[ ${1:-} != --auto ]]; then python3 -IB "$module/manage.py" preflight; fi
. /etc/os-release
compiler=()
if ! command -v cargo >/dev/null || ! command -v rustc >/dev/null; then
    compiler=(cargo)
fi
case "$ID" in
    arch|cachyos|endeavouros)
        sudo pacman -S --needed "${compiler[@]}" gcc clang pkgconf libxcb xcb-util-cursor patch curl tar gzip ;;
    fedora)
        system_dnf install "${compiler[@]}" gcc clang clang-devel pkgconf-pkg-config libxcb-devel xcb-util-cursor-devel patch /usr/bin/curl tar gzip ;;
    ubuntu|debian)
        sudo apt-get --no-remove install "${compiler[@]}" build-essential clang libclang-dev pkg-config libxcb1-dev libxcb-render0-dev libxcb-cursor-dev patch curl tar gzip ;;
    *) install_text "不支持的发行版 $ID" "Unsupported distribution: $ID" >&2; exit 1 ;;
esac
mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
tmp=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/niriflow-build.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
"$module/build.sh" "$tmp/xwayland-satellite"
if [[ ${1:-} == --auto ]]; then
    install -m700 "$tmp/xwayland-satellite" "$2/xwayland-satellite"
else
    python3 -IB "$module/manage.py" enable "$tmp/xwayland-satellite"
fi
