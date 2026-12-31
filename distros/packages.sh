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

common=(niri nautilus wl-clipboard cliphist wtype brightnessctl playerctl wireplumber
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

install_packages() {
    case "$ID" in
        arch|cachyos|endeavouros) install_arch ;;
        fedora) install_fedora ;;
        ubuntu|debian) install_apt ;;
        *) echo "未配置 $ID 自动安装。装好依赖后请使用 --config-only。" >&2; return 1 ;;
    esac
}
