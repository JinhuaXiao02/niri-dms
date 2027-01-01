# shellcheck shell=bash
# shellcheck disable=SC2154  # Arrays are initialized by distros/packages.sh.
install_arch() {
    desktop_deps dux-shell pacman-contrib python qt6-multimedia curl iproute2
    local packages=("${desktop_packages[@]}" "${desktop_tools[@]}"
        fcitx5-gtk fcitx5-qt fcitx5-configtool noto-fonts noto-fonts-cjk noto-fonts-emoji)
    # --needed still schedules a downgrade if a higher-priority repo lags behind.
    local current candidate
    if [[ $ID == cachyos ]] && current=$(pacman -Q niri 2>/dev/null) &&
       [[ $current == "niri "* ]] && candidate=$(pacman -Sp --print-format '%n %v' niri 2>/dev/null); then
        candidate=$(awk '$1=="niri" {print $2;exit}' <<<"$candidate")
        if [[ -n $candidate && $(vercmp "${current#niri }" "$candidate") -gt 0 ]]; then
            install_text "保留 $current，当前软件源候选版本 $candidate 较旧。" \
                "Keeping $current. The repository version ($candidate) is older."
            packages=("${packages[@]:1}")
        fi
    fi
    pacman -Sp --print-format '%n' "${packages[@]}" >/dev/null || {
        install_text '请先检查系统更新和软件源，或装好依赖后运行 --config-only。' \
            'Check system updates and repositories, or install dependencies first and use --config-only.' >&2
        return 1
    }
    install_selected "${packages[@]}"
}
