# shellcheck shell=bash
# Sourced by install.sh. Leave dependency and conflict decisions to the package manager.
case "${NIRI_DMS_TERMINALS:-kitty}" in
    kitty) terminal_packages=(kitty) ;;
    ghostty) terminal_packages=(ghostty) ;;
    both) terminal_packages=(kitty ghostty) ;;
    *) echo '终端参数无效' >&2; return 2 ;;
esac

install_terminal_packages() {
    case "$ID" in
        arch|cachyos|endeavouros) sudo pacman -S --needed "${terminal_packages[@]}" adwaita-fonts ;;
        fedora) system_dnf install "${terminal_packages[@]}" adwaita-mono-fonts glibc-langpack-en ;;
        ubuntu|debian) sudo apt-get --no-remove install "${terminal_packages[@]}" ;;
        *) echo "不支持的系统 $ID" >&2; return 1 ;;
    esac
}

common=(niri "${terminal_packages[@]}" nautilus wl-clipboard cliphist wtype brightnessctl playerctl wireplumber
        xdg-desktop-portal-gtk xdg-desktop-portal-gnome fcitx5 fcitx5-rime ddcutil)
companions=(xwayland-satellite matugen)

download_verified() {
    local url=$1 path=$2 sha=$3
    curl -q -fsSL --retry 2 --connect-timeout 20 --proto '=https' --proto-redir '=https' \
        -o "$path" "$url"
    printf '%s  %s\n' "$sha" "$path" | sha256sum --check --strict -
}

install_arch() {
    local packages=("${common[@]}" "${companions[@]}" dux-shell python qt6-multimedia curl iproute2
        fcitx5-gtk fcitx5-qt fcitx5-configtool noto-fonts noto-fonts-cjk noto-fonts-emoji adwaita-fonts)
    pacman -Sp --print-format '%n' "${packages[@]}" >/dev/null || {
        echo '请先检查系统更新和软件源，或装好依赖后运行 --config-only。' >&2
        return 1
    }
    sudo pacman -S --needed "${packages[@]}"
}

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
    local packages=(niri dms python3 "${terminal_packages[@]}" wl-clipboard fcitx5 wireplumber
        xdg-desktop-portal-gtk xdg-desktop-portal-gnome iproute ca-certificates adwaita-mono-fonts glibc-langpack-en)
    local available
    available=$(dnf -q repoquery --queryformat '%{name}\n' "${common[@]}" "${companions[@]}" \
        fcitx5-gtk fcitx5-qt fcitx5-configtool google-noto-sans-cjk-fonts google-noto-color-emoji-fonts)
    for pkg in nautilus cliphist wtype brightnessctl playerctl fcitx5-rime ddcutil "${companions[@]}" \
               fcitx5-gtk fcitx5-qt fcitx5-configtool google-noto-sans-cjk-fonts google-noto-color-emoji-fonts; do
        if grep -Fxq "$pkg" <<<"$available"; then packages+=("$pkg"); else echo "可选包不可用，跳过 $pkg"; fi
    done
    system_dnf install "${packages[@]}"
}

debian_repos() (
    set -e
    local repo url key list line fingerprint temp
    temp=$(mktemp -d)
    trap 'rm -rf -- "$temp"' EXIT
    sudo install -d -m 0755 /etc/apt/keyrings
    for repo in dux-repo dms; do
        url="https://download.opensuse.org/repositories/home:/duxlabs-dev:/$repo/Debian_13"
        key="/etc/apt/keyrings/home-duxlabs-dev-$repo.gpg"
        list="/etc/apt/sources.list.d/home-duxlabs-dev-$repo.list"
        line="deb [signed-by=$key] $url/ /"
        if [[ -f $list ]] && ! grep -Fxq "$line" "$list"; then
            echo "已有不同的源配置，请先检查 $list" >&2
            exit 1
        fi
        curl -fsSL --proto '=https' --proto-redir '=https' "$url/Release.key" -o "$temp/$repo.asc"
        fingerprint=$(gpg --batch --show-keys --with-colons "$temp/$repo.asc" |
            awk -F: '$1=="pub"{pub=1} $1=="fpr" && pub {print $10; pub=0}')
        if [[ $fingerprint != 0AB84258D6548122BBE6231F4691CFF5A73F311C ]]; then
            echo "OBS 公钥指纹有变，停止安装。请核实 $url/Release.key" >&2
            exit 1
        fi
        gpg --batch --dearmor -o "$temp/$repo.gpg" "$temp/$repo.asc"
        sudo install -m 0644 "$temp/$repo.gpg" "$key"
        printf '%s\n' "$line" | sudo tee "$list" >/dev/null
    done
)

install_apt() {
    if [[ $ID == ubuntu ]] && dpkg --compare-versions "${VERSION_ID:-0}" ge 26.04; then
        echo '将添加 Dux Labs 的 dux-repo 和 dms 两个 PPA。'
        sudo apt-get update
        sudo apt-get install software-properties-common
        sudo add-apt-repository --no-update ppa:duxlabs/dux-repo
        sudo add-apt-repository --no-update ppa:duxlabs/dms
    elif [[ $ID == debian && ${VERSION_CODENAME:-} == trixie ]]; then
        echo '将添加 Dux Labs 的 Debian 13 OBS 仓库 dux-repo 和 dms。'
        sudo apt-get update
        sudo apt-get install ca-certificates curl gnupg
        debian_repos
    else
        echo '自动安装面向 Ubuntu 26.04+ 或 Debian 13。已有依赖可用 --config-only。' >&2
        return 1
    fi
    sudo apt-get update
    local packages=(niri dms python3 "${terminal_packages[@]}" wl-clipboard fcitx5 wireplumber
        xdg-desktop-portal-gtk xdg-desktop-portal-gnome iproute2 curl ca-certificates)
    local pkg candidates
    local optional=(nautilus cliphist wtype brightnessctl playerctl fcitx5-rime ddcutil "${companions[@]}"
        fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 fcitx5-frontend-qt6 fcitx5-config-qt
        fonts-noto-cjk fonts-noto-color-emoji)
    candidates=$(LC_ALL=C apt-cache policy "${optional[@]}" | awk '/^[^ ]+:$/{p=$1; sub(/:$/,"",p)} $1=="Candidate:" && $2!="(none)"{print p}')
    for pkg in "${optional[@]}"; do
        if grep -Fxq "$pkg" <<<"$candidates"; then packages+=("$pkg"); else echo "可选包不可用，跳过 $pkg"; fi
    done
    sudo apt-get --no-remove install "${packages[@]}"
}

install_packages() {
    case "$ID" in
        arch|cachyos|endeavouros) install_arch ;;
        fedora) install_fedora ;;
        ubuntu|debian) install_apt ;;
        *) echo "未配置 $ID 自动安装。装好依赖后请使用 --config-only。" >&2; return 1 ;;
    esac
}
