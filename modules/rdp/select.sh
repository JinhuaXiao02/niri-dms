# shellcheck shell=bash
# Empty input preserves a prior selection. Never implicitly replace system Niri.
select_rdp_backend() {
    local answer
    if [[ -z ${rdp_backend:-} && -t 0 && ${1:-} != --lamco-only ]]; then
        install_text '远程桌面 · 两项都支持自动锁屏和鼠标适配。' \
            'Remote desktop: both choices support auto-lock and client-specific cursors.'
        install_text '1. 保留当前选择（新安装使用官方 Niri）  2. 官方 Niri  3. Biri 纯黑防窥（独立合成器，下次登录生效）' \
            '1. Keep (new: stock Niri)  2. Stock Niri  3. Biri privacy (separate compositor, next login)'
        while true; do
            read -r -p '[1/2/3, Enter=1] ' answer || return 1
            case "$answer" in
                ''|1) rdp_backend=keep; break ;;
                2) rdp_backend=niri; break ;;
                3) rdp_backend=biri; break ;;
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
        echo '远程模块缺少依赖，请先在终端运行 ./niriflow rdp。' >&2
        return 1
    fi
    if (( ${#packages[@]} )); then install_selected "${packages[@]}"; fi
    python3 -IB modules/rdp/integration.py "${options[@]}"
}
