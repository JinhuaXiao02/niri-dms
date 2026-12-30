# shellcheck shell=bash
# Sourced only by the full installer. Keep the RDP server independent of DMS.
lamco_service=app-io.lamco.rdp-server.service
lamco_socket=app-io.lamco.rdp-server.socket
lamco_release=https://github.com/lamco-admin/lamco-rdp-server/releases/download/v1.4.6

lamco_download() {
    local url=$1 path=$2 sha=$3
    curl -q -fsSL --retry 2 --connect-timeout 20 --proto '=https' --proto-redir '=https' \
        -o "$path" "$url"
    printf '%s  %s\n' "$sha" "$path" | sha256sum --check --strict -
}

lamco_binary() {
    # GitHub v1.4.6 SHA256SUMS. Never use an RPM for a different Fedora release.
    local arch file sha
    if [[ $ID == fedora ]]; then
        arch=$(rpm --eval '%{_arch}')
        file="lamco-rdp-server-1.4.6-7.fc${VERSION_ID}.${arch}.rpm"
    else
        arch=$(dpkg --print-architecture)
        file="lamco-rdp-server_1.4.6-1_${arch}.deb"
    fi
    case "$file" in
        *_amd64.deb) sha=5fcf58db6fb0bd3d4716ef38b9fa369382351c2f3512d4da46f273aee5c70d28 ;;
        *_arm64.deb) sha=d0ae05ca54afda686236ea2ef130d23fb2e69cc6196ccd34090d094cb763f75c ;;
        *.fc44.x86_64.rpm) sha=5e193f8fbded0dc0e4dcf18d79311eadbac5b3d1222364a70b70656173fd1011 ;;
        *.fc44.aarch64.rpm) sha=f5725681d4cf45a72c2545992cbb1a2f92c6a90990706980d014904f1184c490 ;;
        *.fc45.x86_64.rpm) sha=93039c2afdd06e06d7c6799b6bc2f42599087520001af45b3958bb3b945e6103 ;;
        *.fc45.aarch64.rpm) sha=98e1d55d9201f84c4e94f24ce81111bb6bafc3c56896225c0805def1d7a66d1a ;;
        *) echo "没有匹配 $ID $VERSION_ID $arch 的 Lamco 安装包，请检查软件源。" >&2; return 1 ;;
    esac
    lamco_download "$lamco_release/$file" "$file" "$sha"
    # Allow apt's _apt user to read the verified public package.
    chmod 0711 .
    chmod 0644 "$file"
    if [[ $ID == fedora ]]; then
        system_dnf install "$PWD/$file"
    else
        sudo apt-get --no-remove install "$PWD/$file"
    fi
}

lamco_arch() {
    # Prefer a package from an already configured repository. On stock Arch,
    # build the pinned AUR recipe as the invoking user, without requiring yay.
    if pacman -Sp --print-format '%n' 'lamco-rdp-server>=1.4.6' >/dev/null 2>&1; then
        sudo pacman -S --needed lamco-rdp-server
        return
    fi
    local aur=https://aur.archlinux.org/cgit/aur.git/plain
    local rev=7bb2e09d2c0933aa6c871c2c7230e0a4f4ac4425
    local query="h=lamco-rdp-server&id=$rev"
    echo '将以普通用户从 AUR 编译 Lamco 1.4.6，首次构建需要较多时间和磁盘空间。'
    lamco_download "$aur/PKGBUILD?$query" PKGBUILD \
        d4399a9504490e25a4eb2a147767c4626b4d48edaea87c0473d2510c271fbe5f
    lamco_download "$aur/lamco-rdp-server.install?$query" lamco-rdp-server.install \
        149da4dcf2bbc3f22734a0e152165da60605a8fceea0918c1a1924f7e3b89639
    sudo pacman -S --needed base-devel
    (umask 022; makepkg --syncdeps --install --needed)
}

lamco_install_package() (
    local temp base=/tmp
    set -e
    case "$ID" in
        arch|cachyos|endeavouros)
            base=${XDG_CACHE_HOME:-"$HOME/.cache"}
            mkdir -p "$base" ;;
        fedora)
            if ! command -v curl >/dev/null; then system_dnf install /usr/bin/curl; fi
            if dnf -q repoquery --available --queryformat '%{name}\n' 'lamco-rdp-server >= 1.4.6' | grep -Fx lamco-rdp-server >/dev/null; then
                system_dnf install lamco-rdp-server
                return
            fi ;;
        ubuntu|debian) ;;
        *) echo "不支持的系统 $ID" >&2; return 1 ;;
    esac
    temp=$(mktemp -d "$base/niri-lamco.XXXXXXXX")
    trap 'rm -rf -- "$temp"' EXIT
    cd "$temp" || exit 1
    case "$ID" in
        arch|cachyos|endeavouros) lamco_arch ;;
        *) lamco_binary ;;
    esac
)

lamco_default_off() {
    local unit state
    # DEB enables the user service globally. A per-user disable alone cannot
    # undo this. Do not mask either unit: DMS must be able to enable it later.
    sudo systemctl --global disable "$lamco_socket" "$lamco_service"
    systemctl --user daemon-reload
    systemctl --user disable --now "$lamco_socket" "$lamco_service"
    for unit in "$lamco_socket" "$lamco_service"; do
        state=$(systemctl --user show "$unit" -p LoadState -p ActiveState -p UnitFileState)
        if ! grep -Fxq 'LoadState=loaded' <<<"$state" ||
           ! grep -Fxq 'ActiveState=inactive' <<<"$state" ||
           ! grep -Fxq 'UnitFileState=disabled' <<<"$state"; then
            printf '未确认 %s 已关闭，安装中止。\n%s\n' "$unit" "$state" >&2
            return 1
        fi
    done
}

install_lamco() {
    local state_dir=${XDG_STATE_HOME:-"$HOME/.local/state"}/niri-dms
    local pending="$state_dir/lamco-first-install"
    if command -v lamco-rdp-server >/dev/null && [[ ! -f $pending ]]; then
        echo '已安装 Lamco，保留现有运行和自启状态。'
        return
    fi
    systemctl --user show -p Version --value >/dev/null || {
        echo '无法连接用户 systemd，请在本机登录会话中安装。' >&2
        return 1
    }
    # Retry the default-off check if a previous installation was interrupted.
    mkdir -p "$state_dir"
    if ! command -v lamco-rdp-server >/dev/null; then
        echo '安装 Lamco RDP Server。首次安装会取消软件包的全局用户自启，并关闭当前用户的服务与按需监听。'
        # A failed download must not cause a future manual install to be disabled.
        (
            touch "$pending"
            trap 'if ! command -v lamco-rdp-server >/dev/null; then rm -f -- "$pending"; fi' EXIT
            lamco_install_package
        )
    fi
    lamco_default_off
    command -v lamco-rdp-server >/dev/null || {
        echo '未找到 lamco-rdp-server 可执行文件。' >&2
        return 1
    }
    rm -- "$pending"
    echo '已确认 Lamco 服务、按需监听和登录自启均关闭。可在 DMS 远程桌面设置中开启。'
}
