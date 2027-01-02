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
        install_text "Lamco 发布密钥指纹不匹配，停止安装。" "Lamco release key fingerprint mismatch. Installation stopped." >&2
        exit 1
    fi
    # A digest-only, unsigned package can also return success. Require a signed header.
    results=$(rpmkeys --dbpath "$PWD/rpm-keys" --checksig --verbose "$rpm_file") || {
        install_text "Lamco RPM 签名校验失败，停止安装。$results" "Lamco RPM signature failed. Installation stopped. $results" >&2
        exit 1
    }
    if ! grep -Eq "Header OpenPGP .*signature, key fingerprint: $key: OK$" <<<"$results"; then
        install_text "未找到由 Lamco 发布密钥签署的 RPM 头，停止安装。" "RPM header not signed by the Lamco release key. Installation stopped." >&2
        exit 1
    fi
    install_text "Lamco RPM 签名已通过独立密钥库验证。DNF 可能另行提示跳过本地包签名检查。" "Verified Lamco RPM in a private keyring. DNF may separately report a skipped local package check."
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
    install_text "将以普通用户从 AUR 编译 Lamco $lamco_version，首次构建需要较多时间和磁盘空间。" "Building Lamco $lamco_version from the AUR as a regular user. Allow time and disk space for the first build."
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
        *) install_text "不支持的系统 $ID" "Unsupported system: $ID" >&2; return 1 ;;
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
            install_text "未确认 $unit 已关闭，安装中止。" "Could not confirm $unit is stopped. Installation aborted." >&2
            printf '%s\n' "$state" >&2
            return 1
        fi
    done
}

install_lamco() {
    local state_dir=${XDG_STATE_HOME:-"$HOME/.local/state"}/niri-dms
    local pending="$state_dir/lamco-first-install"
    if command -v lamco-rdp-server >/dev/null && [[ ! -f $pending ]]; then
        install_text "已安装 Lamco，保留现有运行和自启状态。" "Lamco is installed. Keeping service state and autostart preferences."
        return
    fi
    systemctl --user show -p Version --value >/dev/null || {
        install_text "无法连接用户 systemd，请在本机登录会话中安装。" "Cannot reach user systemd. Install from a local login session." >&2
        return 1
    }
    # Retry the default-off check if a previous installation was interrupted.
    mkdir -p "$state_dir"
    if ! command -v lamco-rdp-server >/dev/null; then
        install_text "安装 Lamco RDP Server。首次安装会取消软件包的全局用户自启，并关闭当前用户的服务与按需监听。" "Installing Lamco RDP Server. First installation disables global user autostart and stops the current user service and socket."
        # A failed download must not cause a future manual install to be disabled.
        (
            touch "$pending"
            trap 'if ! command -v lamco-rdp-server >/dev/null; then rm -f -- "$pending"; fi' EXIT
            lamco_install_package
        )
    fi
    lamco_default_off
    command -v lamco-rdp-server >/dev/null || {
        install_text "未找到 lamco-rdp-server 可执行文件。" "lamco-rdp-server not found." >&2
        return 1
    }
    rm -- "$pending"
    install_text "已确认 Lamco 服务、按需监听和登录自启均关闭。可在 DMS 远程桌面设置中开启。" "Lamco service, socket and autostart confirmed off. Enable in DMS Remote Desktop settings."
}
