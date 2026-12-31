# shellcheck shell=bash
# shellcheck disable=SC2154  # Arrays are initialized by distros/packages.sh.
install_arch() {
    desktop_deps dux-shell pacman-contrib python qt6-multimedia curl iproute2
    local packages=("${desktop_packages[@]}" "${desktop_tools[@]}"
        fcitx5-gtk fcitx5-qt fcitx5-configtool noto-fonts noto-fonts-cjk noto-fonts-emoji)
    pacman -Sp --print-format '%n' "${packages[@]}" >/dev/null || {
        echo '请先检查系统更新和软件源，或装好依赖后运行 --config-only。' >&2
        return 1
    }
    install_selected "${packages[@]}"
}
