# shellcheck shell=bash
# Empty input preserves a prior selection. Never implicitly replace system Niri.
select_rdp_backend() {
    local answer
    if [[ -z ${rdp_backend:-} && -t 0 && ${1:-} != --lamco-only ]]; then
        install_text '远程桌面 · 两项都支持自动锁屏和鼠标适配。' \
            'Remote desktop: both choices support auto-lock and client-specific cursors.'
        install_text '1. 保留当前选择（新安装使用官方 Niri）  2. 官方 Niri  3. Niri 26.12 防窥补丁（本机编译，关屏和键鼠保护，下次登录生效）' \
            '1. Keep (new: stock Niri)  2. Stock Niri  3. Patched Niri 26.12 (local build, display and input privacy, next login)'
        while true; do
            read -r -p "$(install_text '输入 1–3 [默认 1 保留当前选择] ' 'Select 1-3 [Default: 1 Keep] ')" answer || return 1
            case "$answer" in
                ''|1) rdp_backend=keep; break ;;
                2) rdp_backend=niri; break ;;
                3) rdp_backend=dpms; break ;;
            esac
        done
    fi
    rdp_backend=${rdp_backend:-keep}
}

install_rdp_stack() {
    local -a options=(--backend "$rdp_backend" --distro "$ID")
    local -a packages=()
    if [[ ${1:-} == --lamco-only ]]; then options+=(--explicit); fi
    if ! python3 -IB -c 'from gi.repository import Gio, GLib' 2>/dev/null; then
        case "$ID" in
            arch|cachyos|endeavouros) packages+=(python-gobject) ;;
            fedora) packages+=(python3-gobject) ;;
            debian|ubuntu) packages+=(python3-gi) ;;
        esac
    fi
    if [[ $rdp_backend == dpms || ( $rdp_backend == keep && -f $HOME/.config/systemd/user/niri.service.d/95-niriflow-dpms.conf ) ]]; then
        if ! python3 -B -c 'from modules.rdp.dpms.build import current;from pathlib import Path;import sys;sys.exit(not current(Path.home()/".local/lib/niriflow/rdp-privacy"))'; then
            install_text '首次编译防窥补丁需要 Rust 和数 GB 临时空间。' 'Building the Niri patch requires Rust and several GB of temporary space.'
            if [[ ${NIRIFLOW_UI_UPDATE:-0} != 1 ]]; then
                case "$ID" in
                    fedora) packages+=(cargo gcc clang clang-devel mesa-libgbm-devel libxkbcommon-devel wayland-devel libinput-devel dbus-devel systemd-devel libseat-devel pipewire-devel pango-devel cairo-gobject-devel libdisplay-info-devel) ;;
                    arch|cachyos|endeavouros)
                        packages+=(base-devel clang libinput libdisplay-info libxkbcommon wayland mesa dbus systemd seatd pipewire pango cairo)
                        if ! command -v cargo >/dev/null; then packages+=(rust); fi ;;
                    ubuntu|debian) packages+=(cargo gcc clang libclang-dev libudev-dev libgbm-dev libxkbcommon-dev libegl1-mesa-dev libwayland-dev libinput-dev libdbus-1-dev libsystemd-dev libseat-dev libpipewire-0.3-dev libpango1.0-dev libdisplay-info-dev) ;;
                esac
            fi
        fi
    fi
    if [[ $rdp_backend == biri ]]; then
        case "$ID" in
            fedora)
                if ! command -v cpio >/dev/null; then packages+=(cpio); fi
                if ! command -v rpm2cpio >/dev/null; then packages+=(/usr/bin/rpm2cpio); fi ;;
            arch|cachyos|endeavouros)
                if ! command -v bsdtar >/dev/null; then packages+=(libarchive); fi ;;
        esac
    fi
    if (( ${#packages[@]} )) && [[ ${NIRIFLOW_UI_UPDATE:-0} == 1 ]]; then
        install_text "远程模块缺少依赖，请先在终端运行 ./niriflow rdp。" "Missing remote desktop dependencies. Run ./niriflow rdp in a terminal first." >&2
        return 1
    fi
    if (( ${#packages[@]} )); then install_selected "${packages[@]}"; fi
    python3 -IB modules/rdp/integration.py "${options[@]}"
}
