# shellcheck shell=bash
# shellcheck disable=SC2154  # Arrays are initialized by distros/packages.sh.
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
    terminal_deps
    search_deps
    local packages=(niri dms python3 "${term_deps[@]}" "${search_packages[@]}" wl-clipboard fcitx5 wireplumber
        xdg-desktop-portal-gtk xdg-desktop-portal-gnome iproute2 curl ca-certificates)
    local pkg candidates
    local optional=(nautilus cliphist wtype brightnessctl "${media_packages[@]}" fcitx5-rime ddcutil "${companions[@]}"
        fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 fcitx5-frontend-qt6 fcitx5-config-qt
        fonts-noto-cjk fonts-noto-color-emoji)
    candidates=$(LC_ALL=C apt-cache policy "${optional[@]}" | awk '/^[^ ]+:$/{p=$1; sub(/:$/,"",p)} $1=="Candidate:" && $2!="(none)"{print p}')
    for pkg in "${optional[@]}"; do
        if grep -Fxq "$pkg" <<<"$candidates"; then packages+=("$pkg"); else echo "可选包不可用，跳过 $pkg"; fi
    done
    sudo apt-get --no-remove install "${packages[@]}"
}
