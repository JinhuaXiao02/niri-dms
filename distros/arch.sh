# shellcheck shell=bash
# shellcheck disable=SC2154  # Arrays are initialized by distros/packages.sh.
install_arch() {
    terminal_deps
    search_deps
    local packages=("${common[@]}" "${media_packages[@]}" "${term_deps[@]}" "${search_packages[@]}" "${companions[@]}" dux-shell pacman-contrib python qt6-multimedia curl iproute2
        fcitx5-gtk fcitx5-qt fcitx5-configtool noto-fonts noto-fonts-cjk noto-fonts-emoji)
    pacman -Sp --print-format '%n' "${packages[@]}" >/dev/null || {
        echo '请先检查系统更新和软件源，或装好依赖后运行 --config-only。' >&2
        return 1
    }
    sudo pacman -S --needed "${packages[@]}"
}
