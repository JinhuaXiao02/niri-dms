# shellcheck shell=bash
# Shared by full installation and --lamco-only. Keep the RDP server independent of DMS.
lamco_service=app-io.lamco.rdp-server.service
lamco_socket=app-io.lamco.rdp-server.socket
lamco_version=$(resource_version lamco-rdp-server)

# Check local Fedora RPMs before sudo. Do not change the host's RPM trust store.
lamco_verify_rpm() (
    set -euo pipefail
    local rpm_file=$1 key=ca11f781516743d5d9a1a12f17b95b68a50cd3a7 keys results
    export LC_ALL=C
    mkdir -m700 "$PWD/rpm-keys"
    download_verified lamco-key release.gpg
    rpmkeys --dbpath "$PWD/rpm-keys" --import release.gpg
    keys=$(rpmkeys --dbpath "$PWD/rpm-keys" --list)
    if [[ ${keys%% *} != "$key" || $keys == *$'\n'* ]]; then
        echo 'Lamco 发布密钥指纹不匹配，停止安装。' >&2
        exit 1
    fi
    # A digest-only, unsigned package can also return success. Require a signed header.
    results=$(rpmkeys --dbpath "$PWD/rpm-keys" --checksig --verbose "$rpm_file") || {
        echo "Lamco RPM 签名校验失败，停止安装。$results" >&2
        exit 1
    }
    if ! grep -Eq "Header OpenPGP .*signature, key fingerprint: $key: OK$" <<<"$results"; then
        echo '未找到由 Lamco 发布密钥签署的 RPM 头，停止安装。' >&2
        exit 1
    fi
    echo 'Lamco RPM 签名已通过独立密钥库验证。DNF 可能另行提示跳过本地包签名检查。'
)

lamco_binary() {
    local file target
    if [[ $ID == fedora ]]; then
        target="fc${VERSION_ID}.$(rpm --eval '%{_arch}')"
        file="lamco-rdp-server-$lamco_version-7.$target.rpm"
    else
        target=$(dpkg --print-architecture)
        file="lamco-rdp-server_${lamco_version}-1_${target}.deb"
    fi
    download_verified "lamco-$target" "$file"
    if [[ $ID == fedora ]]; then lamco_verify_rpm "$file"; fi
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
    if pacman -Sp --print-format '%n' "lamco-rdp-server=$lamco_version" >/dev/null 2>&1; then
        sudo pacman -S --needed "lamco-rdp-server=$lamco_version"
        return
    fi
    echo "将以普通用户从 AUR 编译 Lamco $lamco_version，首次构建需要较多时间和磁盘空间。"
    download_verified lamco-aur/PKGBUILD PKGBUILD
    download_verified lamco-aur/lamco-rdp-server.install lamco-rdp-server.install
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
            if dnf -q repoquery --available --queryformat '%{name}\n' "lamco-rdp-server-$lamco_version" | grep -Fx lamco-rdp-server >/dev/null; then
                system_dnf install "lamco-rdp-server-$lamco_version"
                return
            fi ;;
        ubuntu|debian)
            if ! command -v curl >/dev/null; then sudo apt-get --no-remove install curl ca-certificates; fi ;;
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
