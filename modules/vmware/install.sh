#!/usr/bin/env bash
# VMware Workstation guest integration. No host configuration, no service on bare metal.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
case "${1:-}" in
    --check|--remove|'') (( $# <= 1 )) || exit 2 ;;
    *) echo '用法: modules/vmware/install.sh [--check | --remove]' >&2; exit 2 ;;
esac
if ! command -v systemd-detect-virt >/dev/null || [[ $(systemd-detect-virt 2>/dev/null || :) != vmware ]]; then
    echo '未检测到 VMware 虚拟机，跳过。'
    exit 0
fi
(( EUID != 0 )) || { echo '请使用普通用户运行。' >&2; exit 1; }
. /etc/os-release
unit='app-vmware\x2duser@autostart.service'
block='run-vmblock\x2dfuse.mount'
config="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit.d"
override="$config/70-niri-dms-vmware.conf"
root="$HOME/.local/lib/niri-dms/vmware"
plugin="$root/plugins/libdndcp.so"
# shellcheck source=core/resources.sh
. ../../core/resources.sh
expected=$(resource_version vmware-toolbox-cmd)
service=vmtoolsd.service
if [[ $ID == ubuntu || $ID == debian ]]; then service=open-vm-tools.service; fi

status() {
    local rc=0
    vmware-toolbox-cmd -v || return 1
    for name in "$service" "$block"; do
        if [[ $name == "$block" ]] && ! systemctl cat "$block" >/dev/null 2>&1; then continue; fi
        if systemctl is-active --quiet "$name"; then echo "$name active"; else echo "$name inactive"; rc=1; fi
    done
    if ! systemctl --user is-active --quiet "$unit"; then
        echo '当前用户的 VMware 桌面代理未运行，请在图形会话中检查。'
        rc=1
    fi
    if [[ -f $override ]]; then
        if [[ -f $plugin && $(vmware-toolbox-cmd -v) == "$expected".* ]] &&
            systemctl --user status "$unit" --no-pager --full | grep -F -- "--plugin-path $root/plugins" >/dev/null; then
            echo 'Niri Wayland 剪贴板代理运行中。'
        else
            echo '当前会话未使用本模块的 Wayland 插件。'
            rc=1
        fi
    else
        echo '使用发行版桌面代理，未安装本模块的原生剪贴板插件。'
    fi
    if mountpoint -q /mnt/hgfs; then echo '共享目录已挂载到 /mnt/hgfs。'; else echo '未挂载共享目录，请先在宿主机配置共享。'; fi
    return "$rc"
}

refresh() {
    if systemctl --user show-environment >/dev/null 2>&1; then
        systemctl --user daemon-reload
        if systemctl --user cat "$unit" >/dev/null 2>&1 &&
           systemctl --user is-active --quiet graphical-session.target &&
           systemctl --user show-environment | grep -ix 'XDG_CURRENT_DESKTOP=niri' >/dev/null; then
            systemctl --user restart "$unit"
        else
            echo '下次进入 Niri 时自动启动。'
        fi
    else
        echo '未连接到用户 systemd，下次登录时生效。'
    fi
}

case "${1:-}" in
    --check) status; exit ;;
    --remove)
        if [[ ! -f $override ]]; then echo '没有本模块的用户服务配置。'; exit 0; fi
        grep -Fxq '# Managed by niri-dms/vmware' "$override" || exit 1
        unlink "$override"
        refresh
        for path in "$root/start.sh" "$plugin" "$root/plugins/libdesktopEvents.so" "$root/build-id"; do
            if [[ -f $path || -L $path ]]; then unlink "$path"; fi
        done
        echo '已移除用户级适配，保留发行版软件包和共享设置。'
        exit ;;
esac

umask 022
case "$ID" in
    fedora)
        sudo dnf install open-vm-tools open-vm-tools-desktop fuse3 wl-clipboard xwayland-satellite /usr/bin/curl
        # Fedora 45's unit uses Type=fuse. mount.fuse3 does not handle that name.
        if ! command -v mount.fuse >/dev/null && grep -qx 'Type=fuse' "/usr/lib/systemd/system/$block"; then
            sudo dnf install fuse
        fi ;;
    arch|cachyos|endeavouros)
        sudo pacman -S --needed open-vm-tools gtkmm-4.0 fuse3 wl-clipboard xwayland-satellite ;;
    ubuntu|debian)
        sudo apt-get --no-remove install open-vm-tools open-vm-tools-desktop fuse3 wl-clipboard ;;
    *) echo "未支持 $ID 的 VMware 软件包，跳过。"; exit 0 ;;
esac
sudo systemctl daemon-reload
sudo systemctl enable --now "$service"
if systemctl cat "$block" >/dev/null 2>&1; then sudo systemctl enable --now "$block"; fi

# Match the exact tested user-agent ABI. Other distributions keep their vendor agent.
if [[ $ID != fedora || $(uname -m) != x86_64 || $(vmware-toolbox-cmd -v) != "$expected".* ]]; then
    echo "已启用发行版 VMware Tools。原生 Wayland 剪贴板适配只针对 Fedora x86_64 的 $expected。"
    refresh
    exit 0
fi
if [[ -e $override ]] && ! grep -Fxq '# Managed by niri-dms/vmware' "$override"; then
    echo "已有其他配置，停止写入 $override" >&2
    exit 1
fi
if [[ -L $override || -L $root || -L $root/plugins ]]; then
    echo '检测到自定义符号链接，请先检查用户目录。' >&2
    exit 1
fi
test -f /etc/xdg/autostart/vmware-user.desktop
test -f /usr/lib64/open-vm-tools/plugins/vmusr/libdesktopEvents.so
build_id="$(sha256sum build.sh | cut -d' ' -f1):$(python3 -IB "$resource_cli" --fingerprint vmware-toolbox-cmd ovt-wayland)"
if [[ ! -s $plugin || ! -f $root/build-id || $(cat "$root/build-id") != "$build_id" ]]; then
    echo '首次构建 Wayland 剪贴板插件，需要编译依赖。只在当前用户目录安装插件。'
    sudo dnf install --setopt=install_weak_deps=False gcc-c++ make autoconf automake libtool \
        pkgconf-pkg-config gtkmm4.0-devel libXtst-devel libXinerama-devel libXi-devel libXrandr-devel \
        libXext-devel libXrender-devel libX11-devel libtirpc-devel openssl-devel libdrm-devel \
        wayland-devel wayland-protocols-devel libuuid-devel systemd-devel rpcgen patch diffutils file gettext-devel
    umask 077
    mkdir -p "$root/plugins"
    tmp=$(mktemp -d "$root/build.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    ./build.sh "$tmp/libdndcp.so"
    mv -fT "$tmp/libdndcp.so" "$plugin"
    printf '%s\n' "$build_id" > "$root/build-id"
fi
umask 077
mkdir -p "$config"
ln -sfn /usr/lib64/open-vm-tools/plugins/vmusr/libdesktopEvents.so "$root/plugins/libdesktopEvents.so"
install -m 0755 start.sh "$root/start.sh"
cat > "$override" <<'UNIT'
# Managed by niri-dms/vmware
[Service]
ExecStart=
ExecStart="%h/.local/lib/niri-dms/vmware/start.sh"
Restart=on-failure
RestartSec=5
UNIT
refresh
if systemctl --user is-active --quiet graphical-session.target &&
   systemctl --user show-environment | grep -ix 'XDG_CURRENT_DESKTOP=niri' >/dev/null; then
    sleep 1
    status
fi
echo '已部署 VMware 适配。请在虚拟机设置中打开复制粘贴和自动适应客户机。'
