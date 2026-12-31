# shellcheck shell=bash
# Sourced by install.sh. Leave dependency and conflict decisions to the package manager.
case "${NIRI_DMS_TERMINALS:-kitty}" in
    kitty) terminal_packages=(kitty) ;;
    ghostty) terminal_packages=(ghostty) ;;
    both) terminal_packages=(kitty ghostty) ;;
    *) echo '终端参数无效' >&2; return 2 ;;
esac

search_deps() {
    case "$ID" in
        arch|cachyos|endeavouros) search_packages=(icu poppler antiword python-gobject gtk4 gtk4-layer-shell) ;;
        fedora) search_packages=(icu poppler-utils antiword python3-gobject gtk4 gtk4-layer-shell) ;;
        ubuntu|debian) search_packages=(icu-devtools poppler-utils antiword python3-gi gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0) ;;
        *) echo "不支持的发行版 $ID" >&2; return 1 ;;
    esac
}

install_search_packages() {
    search_deps
    if command -v uconv >/dev/null && command -v pdftotext >/dev/null &&
       command -v antiword >/dev/null && command -v wl-copy >/dev/null &&
       python3 -IB -c 'import gi; gi.require_version("Gtk4LayerShell","1.0"); gi.require_version("Gtk","4.0"); from gi.repository import Gtk4LayerShell, Gtk' 2>/dev/null; then return; fi
    case "$ID" in
        arch|cachyos|endeavouros) sudo pacman -S --needed "${search_packages[@]}" wl-clipboard ;;
        fedora) system_dnf install "${search_packages[@]}" wl-clipboard ;;
        ubuntu|debian) sudo apt-get --no-remove install "${search_packages[@]}" wl-clipboard ;;
    esac
}

terminal_deps() {
    # Shared by a fresh desktop and terminal-only installation.
    term_deps=("${terminal_packages[@]}")
    case "$ID" in
        arch|cachyos|endeavouros) term_deps+=(adwaita-fonts) ;;
        fedora) term_deps+=(adwaita-mono-fonts glibc-langpack-en) ;;
    esac
}

install_terminal_packages() {
    terminal_deps
    case "$ID" in
        arch|cachyos|endeavouros) sudo pacman -S --needed "${term_deps[@]}" ;;
        fedora) system_dnf install "${term_deps[@]}" ;;
        ubuntu|debian) sudo apt-get --no-remove install "${term_deps[@]}" ;;
        *) echo "不支持的系统 $ID" >&2; return 1 ;;
    esac
}

common=(niri nautilus wl-clipboard cliphist wtype brightnessctl wireplumber
        xdg-desktop-portal-gtk xdg-desktop-portal-gnome fcitx5 fcitx5-rime ddcutil)
companions=(xwayland-satellite matugen)

download_verified() {
    local url=$1 path=$2 sha=$3
    curl -q -fsSL --retry 2 --connect-timeout 20 --proto '=https' --proto-redir '=https' \
        -o "$path" "$url"
    printf '%s  %s\n' "$sha" "$path" | sha256sum --check --strict -
}

. ./distros/arch.sh
. ./distros/fedora.sh
. ./distros/debian.sh

# All package managers share the same selection, including optional-package queries.
media_packages=()
select_playerctl() {
    local choice=${1:-} answer path
    media_packages=()
    if path=$(type -P playerctl) && [[ -f $path && -x $path ]]; then
        echo '已检测到 playerctl，直接复用。'
        return 0
    fi
    if [[ -z $choice && -t 0 ]]; then
        echo '未检测到 playerctl。跳过会保留快捷键绑定，但播放/暂停、停止、上一首和下一首将不可用。'
        while true; do
            read -r -p '安装 playerctl？[Y/n] ' answer || return 2
            case "${answer,,}" in
                y|yes|'') choice=install; break ;;
                n|no) choice=skip; break ;;
                *) echo '请输入 y 或 n。' >&2 ;;
            esac
        done
    fi
    if [[ $choice == skip ]]; then
        echo '已跳过 playerctl。媒体键需要安装它才能使用。'
    else
        media_packages=(playerctl)
    fi
}

install_packages() {
    select_playerctl "${1:-}"
    case "$ID" in
        arch|cachyos|endeavouros) install_arch ;;
        fedora) install_fedora ;;
        ubuntu|debian) install_apt ;;
        *) echo "未配置 $ID 自动安装。装好依赖后请使用 --config-only。" >&2; return 1 ;;
    esac
}
