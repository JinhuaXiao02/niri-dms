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
            install_text "已有不同的源配置，请先检查 $list" "Repository settings differ. Check $list" >&2
            exit 1
        fi
        curl -fsSL --proto '=https' --proto-redir '=https' "$url/Release.key" -o "$temp/$repo.asc"
        fingerprint=$(gpg --batch --show-keys --with-colons "$temp/$repo.asc" |
            awk -F: '$1=="pub"{pub=1} $1=="fpr" && pub {print $10; pub=0}')
        if [[ $fingerprint != 0AB84258D6548122BBE6231F4691CFF5A73F311C ]]; then
            install_text "OBS 公钥指纹有变，停止安装。请核实 $url/Release.key" "OBS key fingerprint changed. Stopped. Verify $url/Release.key" >&2
            exit 1
        fi
        gpg --batch --dearmor -o "$temp/$repo.gpg" "$temp/$repo.asc"
        sudo install -m 0644 "$temp/$repo.gpg" "$key"
        printf '%s\n' "$line" | sudo tee "$list" >/dev/null
    done
)

install_apt() {
    if [[ $ID == ubuntu ]] && dpkg --compare-versions "${VERSION_ID:-0}" ge 26.04; then
        install_text "将添加 Dux Labs 的 dux-repo 和 dms 两个 PPA。" "Adding the Dux Labs dux-repo and dms PPAs."
        sudo apt-get update
        sudo apt-get install software-properties-common
        sudo add-apt-repository --no-update ppa:duxlabs/dux-repo
        sudo add-apt-repository --no-update ppa:duxlabs/dms
    elif [[ $ID == debian && ${VERSION_CODENAME:-} == trixie ]]; then
        install_text "将添加 Dux Labs 的 Debian 13 OBS 仓库 dux-repo 和 dms。" "Adding the Dux Labs dux-repo and dms repositories for Debian 13."
        sudo apt-get update
        sudo apt-get install ca-certificates curl gnupg
        debian_repos
    else
        install_text "自动安装面向 Ubuntu 26.04+ 或 Debian 13。已有依赖可用 --config-only。" "Automatic installation supports Ubuntu 26.04+ and Debian 13. Use --config-only if dependencies are installed." >&2
        return 1
    fi
    sudo apt-get update
    desktop_deps dms python3 iproute2 curl ca-certificates
    desktop_tools+=(fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 fcitx5-frontend-qt6 fcitx5-config-qt
        fonts-noto-cjk fonts-noto-color-emoji)
    local candidates
    candidates=$(LC_ALL=C apt-cache policy "${desktop_tools[@]}" | awk '/^[^ ]+:$/{p=$1; sub(/:$/,"",p)} $1=="Candidate:" && $2!="(none)"{print p}')
    install_available "$candidates"
}
