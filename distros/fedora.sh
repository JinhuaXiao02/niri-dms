# shellcheck shell=bash
# shellcheck disable=SC2154  # Arrays are initialized by distros/packages.sh.
# DNF5 rewrites vendor policies and system state using the inherited umask.
# Keep those readable by repoquery without relaxing permissions on user files.
system_dnf() (
    umask 022
    sudo dnf "$@"
)

install_fedora() {
    if [[ -e /run/ostree-booted ]]; then
        echo '请在系统镜像中准备依赖，重启后使用 --config-only。' >&2
        return 1
    fi
    echo '将使用 Fedora COPR 仓库 duxlabs/dux-repo、duxlabs/dms 和 yalter/niri。'
    if ! dnf copr --help >/dev/null 2>&1; then
        system_dnf install 'dnf-command(copr)'
    fi
    local repo pkg
    for repo in duxlabs/dux-repo duxlabs/dms yalter/niri; do
        system_dnf copr enable "$repo"
    done
    terminal_deps
    search_deps
    local packages=(niri dms python3 "${term_deps[@]}" "${search_packages[@]}" wl-clipboard fcitx5 wireplumber
        xdg-desktop-portal-gtk xdg-desktop-portal-gnome iproute ca-certificates)
    local available
    available=$(dnf -q repoquery --queryformat '%{name}\n' "${common[@]}" "${media_packages[@]}" "${companions[@]}" \
        fcitx5-gtk fcitx5-qt fcitx5-configtool google-noto-sans-cjk-fonts google-noto-color-emoji-fonts)
    for pkg in nautilus cliphist wtype brightnessctl "${media_packages[@]}" fcitx5-rime ddcutil "${companions[@]}" \
               fcitx5-gtk fcitx5-qt fcitx5-configtool google-noto-sans-cjk-fonts google-noto-color-emoji-fonts; do
        if grep -Fxq "$pkg" <<<"$available"; then packages+=("$pkg"); else echo "可选包不可用，跳过 $pkg"; fi
    done
    system_dnf install "${packages[@]}"
}
