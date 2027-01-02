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
        install_text "请在系统镜像中准备依赖，重启后使用 --config-only。" "Prepare dependencies in the system image, reboot and use --config-only." >&2
        return 1
    fi
    install_text '将使用 Fedora COPR 仓库 duxlabs/dux-repo、duxlabs/dms 和 yalter/niri。' \
        'Fedora COPR repositories: duxlabs/dux-repo, duxlabs/dms and yalter/niri.'
    if ! dnf copr --help >/dev/null 2>&1; then
        system_dnf install 'dnf-command(copr)'
    fi
    local repo available
    for repo in duxlabs/dux-repo duxlabs/dms yalter/niri; do
        system_dnf copr enable "$repo"
    done
    desktop_deps dms python3 iproute ca-certificates /usr/bin/curl
    if grep -Eq '^LANG="?zh_' /etc/locale.conf 2>/dev/null; then
        desktop_packages+=(glibc-langpack-zh)
    fi
    desktop_tools+=(brise fcitx5-gtk fcitx5-qt fcitx5-configtool google-noto-sans-cjk-fonts google-noto-color-emoji-fonts)
    available=$(dnf -q repoquery --queryformat '%{name}\n' "${desktop_tools[@]}")
    install_available "$available"
}
