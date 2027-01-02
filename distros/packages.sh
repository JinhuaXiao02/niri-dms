# shellcheck shell=bash
. ./core/console.sh
# Sourced by install.sh. Leave dependency and conflict decisions to the package manager.
case "${NIRI_DMS_TERMINALS:-kitty}" in
    kitty) terminal_packages=(kitty) ;;
    ghostty) terminal_packages=(ghostty) ;;
    both) terminal_packages=(kitty ghostty) ;;
    *) install_text "终端参数无效" "Invalid terminal choice" >&2; return 2 ;;
esac

search_deps() {
    case "$ID" in
        arch|cachyos|endeavouros) search_packages=(icu poppler antiword python-gobject gtk4 gtk4-layer-shell) ;;
        fedora) search_packages=(icu poppler-utils antiword python3-gobject gtk4 gtk4-layer-shell) ;;
        ubuntu|debian) search_packages=(icu-devtools poppler-utils antiword python3-gi gir1.2-gtk-4.0 gir1.2-gtk4layershell-1.0) ;;
        *) install_text "不支持的发行版 $ID" "Unsupported distribution: $ID" >&2; return 1 ;;
    esac
    search_packages+=(wtype)
}

install_selected() {
    if [[ ${nf_record_packages:-0} == 1 ]]; then
        python3 -IB core/progress.py packages "$@"
    fi
    case "$ID" in
        arch|cachyos|endeavouros) sudo pacman -S --needed "$@" ;;
        fedora) system_dnf install "$@" ;;
        ubuntu|debian) sudo apt-get --no-remove install "$@" ;;
        *) install_text "不支持的系统 $ID" "Unsupported system: $ID" >&2; return 1 ;;
    esac
}

install_search_packages() {
    search_deps
    local emoji_font=
    if ! fc-list ':family=Noto Color Emoji' -f '%{family}\n' 2>/dev/null | grep -F 'Noto Color Emoji' >/dev/null; then
        case "$ID" in
            arch|cachyos|endeavouros) emoji_font=noto-fonts-emoji ;;
            fedora) emoji_font=google-noto-color-emoji-fonts ;;
            ubuntu|debian) emoji_font=fonts-noto-color-emoji ;;
        esac
    fi
    if [[ -z $emoji_font ]] && command -v uconv >/dev/null && command -v pdftotext >/dev/null &&
       command -v antiword >/dev/null && command -v wl-copy >/dev/null && command -v wtype >/dev/null &&
       python3 -IB -c 'import gi; gi.require_version("Gtk4LayerShell","1.0"); gi.require_version("Gtk","4.0"); from gi.repository import Gtk4LayerShell, Gtk' 2>/dev/null; then return; fi
    if [[ -n $emoji_font ]]; then search_packages+=("$emoji_font"); fi
    install_selected "${search_packages[@]}" wl-clipboard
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
    install_selected "${term_deps[@]}"
}

# Keep the shared desktop list separate from the optional Fedora/APT tools.
desktop_deps() {
    terminal_deps
    search_deps
    desktop_packages=(niri "$@" "${term_deps[@]}" "${search_packages[@]}"
        wl-clipboard fcitx5 wireplumber xdg-desktop-portal-gtk xdg-desktop-portal-gnome)
    case "$ID" in
        arch|cachyos|endeavouros) desktop_packages+=(python-xlib) ;;
        fedora|ubuntu|debian) desktop_packages+=(python3-xlib) ;;
    esac
    desktop_tools=(nautilus cliphist brightnessctl "${media_packages[@]}"
        fcitx5-rime ddcutil xwayland-satellite matugen)
}

install_available() {
    local available=$1 pkg
    local packages=("${desktop_packages[@]}")
    for pkg in "${desktop_tools[@]}"; do
        if grep -Fxq "$pkg" <<<"$available"; then
            packages+=("$pkg")
        else
            install_text "可选包不可用，跳过 $pkg" \
                "Skipping unavailable optional package: $pkg"
        fi
    done
    install_selected "${packages[@]}"
}

. ./core/resources.sh
. ./distros/arch.sh
. ./distros/fedora.sh
. ./distros/debian.sh

# All package managers share the same selection, including optional-package queries.
media_packages=()
select_playerctl() {
    local choice=${1:-} answer path
    media_packages=()
    if path=$(type -P playerctl) && [[ -f $path && -x $path ]]; then
        install_text '已检测到 playerctl，直接复用。' \
            "Using existing playerctl."
        return 0
    fi
    if [[ -z $choice && -t 0 ]]; then
        install_text '未检测到 playerctl。跳过会保留快捷键绑定，但播放/暂停、停止、上一首和下一首将不可用。' \
            "Media keys need playerctl. Skipping keeps the bindings but disables playback control."
        while true; do
            read -r -p "$(install_text '安装 playerctl？[Y/n] ' \
                "Install playerctl? [Y/n] ")" answer || return 2
            case "${answer,,}" in
                y|yes|'') choice=install; break ;;
                n|no) choice=skip; break ;;
                *) install_text '请输入 y 或 n。' \
                    "Enter y or n." >&2 ;;
            esac
        done
    fi
    if [[ $choice == skip ]]; then
        install_text '已跳过 playerctl。媒体键需要安装它才能使用。' \
            "Skipped playerctl. Media keys will not work until it is installed."
    else
        media_packages=(playerctl)
    fi
}

install_packages() {
    select_playerctl "${1:-}"
    if [[ ${nf_full_install:-0} == 1 ]]; then
        select_rdp_backend
        local media=${playerctl_choice:-install}
        if [[ ${#media_packages[@]} == 0 ]] && ! type -P playerctl >/dev/null; then media=skip; fi
        if ! command -v python3 >/dev/null; then
            # Minimal systems bootstrap Python in the first package transaction.
            nf_record_packages=0
        else
            NF_BACKEND=${rdp_backend:-keep} NF_MEDIA=$media python3 -IB core/progress.py begin
        fi
    fi
    case "$ID" in
        arch|cachyos|endeavouros) install_arch ;;
        fedora) install_fedora ;;
        ubuntu|debian) install_apt ;;
        *) install_text "未配置 $ID 自动安装。装好依赖后请使用 --config-only。" "No automatic installer for $ID. Install dependencies, then use --config-only." >&2; return 1 ;;
    esac
    if [[ ${nf_full_install:-0} == 1 && ${nf_record_packages:-0} == 0 ]]; then
        NF_BACKEND=${rdp_backend:-keep} NF_MEDIA=$media python3 -IB core/progress.py begin
        nf_record_packages=1
        python3 -IB core/progress.py packages "${desktop_packages[@]}"
    fi
}
