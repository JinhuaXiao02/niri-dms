# shellcheck shell=bash
# Sourced only on a full install, after the desktop has passed validation.

# Preserve even disabled, masked and custom display managers. Don't use
# dms-greeter enable/install: those commands may disable another manager and
# grant the greeter access to the user's home for theme synchronization.
existing_manager() {
    local path state units
    for path in /etc/systemd/system/display-manager.service /run/systemd/system/display-manager.service \
                /etc/X11/default-display-manager /etc/default/display-manager /etc/greetd/config.toml; do
        if [[ -e $path || -L $path ]]; then
            printf '%s\n' "$path"
            return
        fi
    done
    state=$(systemctl show -p LoadState --value display-manager.service) || return 1
    [[ -n $state ]] || return 1
    if [[ $state != not-found ]]; then
        echo "display-manager.service ($state)"
        return
    fi
    units=$(systemctl list-unit-files --type=service --no-pager --no-legend --plain) || return 1
    [[ -n $units ]] || return 1
    awk '$1 ~ /^(display-manager|gdm3?|sddm|lightdm|greetd|xdm|lxdm|ly|lemurs|slim|cosmic-greeter|plasmalogin|plasmalogin-manager|emptty|nodm|entrance)(@[^.]*)?\.service$/ { print $1; exit }' <<<"$units"
}

greeter_arch() (
    local pkg temp
    for pkg in dux-greeter dux-greeter-bin; do
        if pacman -Sp --print-format '%n' "$pkg" >/dev/null 2>&1; then
            sudo pacman -S --needed greetd "$pkg"
            return
        fi
    done
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    temp=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/niri-greeter.XXXXXXXX")
    trap 'rm -rf -- "$temp"' EXIT
    cd "$temp" || exit 1
    download_verified greeter-aur/PKGBUILD PKGBUILD
    download_verified greeter-aur/dux-greeter.install dux-greeter.install
    makepkg --syncdeps --install --needed
)

greeter_packages() (
    umask 022
    case "$ID" in
        fedora) system_dnf install greetd dux-greeter ;;
        arch|cachyos|endeavouros) greeter_arch ;;
        ubuntu|debian)
            # Don't let package scripts launch greetd on the installer's TTY.
            sudo systemctl mask --runtime greetd.service
            trap 'sudo systemctl unmask --runtime greetd.service' EXIT
            sudo apt-get --no-remove install greetd dux-greeter ;;
        *) return 1 ;;
    esac
)

configure_greeter() {
    local config=/etc/greetd/config.toml account greeter_uid
    [[ -x /usr/bin/dms-greeter && -f /usr/share/wayland-sessions/niri.desktop ]] || {
        install_text "未找到 DMS Greeter 或 Niri 会话，停止配置图形登录。" "DMS Greeter or Niri session missing. Graphical login setup stopped." >&2
        return 1
    }
    for account in greeter _greeter greetd; do
        if greeter_uid=$(id -u "$account" 2>/dev/null); then break; fi
    done
    if [[ ! $greeter_uid =~ ^[0-9]+$ ]] || (( greeter_uid == 0 || greeter_uid >= 1000 )); then
        install_text "未找到可用的 Greeter 系统账户，停止配置图形登录。" "Greeter account not found. Graphical login setup stopped." >&2
        return 1
    fi
    sudo install -d -m 0750 -o "$account" -g "$(id -gn "$account")" /var/cache/dms-greeter
    # Only the fresh package's config may be replaced. Keep its PAM defaults.
    if [[ -L $config ]]; then install_text "拒绝覆盖链接 $config" "Refusing to overwrite link $config" >&2; return 1; fi
    if [[ -f $config ]]; then sudo cp -an "$config" "$config.niri-dms.orig"; fi
    local greeter_cmd=/usr/bin/dms-greeter
    # Fedora's login shell falls back to English on the virtual console.
    # Read only LANG, without executing the contents of locale.conf as a shell.
    if [[ $ID == fedora && -r /etc/locale.conf ]]; then
        local lang
        lang=$(sed -nE 's/^LANG="?([a-zA-Z0-9_@.-]+)"?$/\1/p' /etc/locale.conf)
        if [[ $lang =~ ^(zh|ja|ko)_[a-zA-Z0-9_@.-]+$ ]]; then
            greeter_cmd="/usr/bin/env LANG=$lang $greeter_cmd"
        fi
    fi
    sudo install -m 0644 /dev/stdin "$config" <<CONF
[terminal]
vt = 1

[default_session]
user = "$account"
command = "$greeter_cmd --command niri"
CONF
    if command -v restorecon >/dev/null; then sudo restorecon "$config" /var/cache/dms-greeter; fi
    sudo systemctl enable greetd.service
    sudo systemctl set-default graphical.target
    systemctl is-enabled --quiet greetd.service
    [[ $(systemctl show -p Id --value display-manager.service) == greetd.service &&
       $(systemctl get-default) == graphical.target ]]
}

install_greeter() (
    local manager previous
    manager=$(existing_manager) || { install_text "无法确认登录管理器状态，未更改图形登录。" "Cannot verify display manager state. Graphical login unchanged." >&2; exit 1; }
    if [[ -n $manager ]]; then
        install_text "检测到 $manager，保留现有登录管理器和启动设置。" "Found $manager. Keeping the existing display manager and startup settings."
        return
    fi
    previous=$(systemctl get-default)
    umask 022
    install_text "未检测到登录管理器，将安装 DMS Greeter，重启后进入图形登录。" "No display manager detected. Installing DMS Greeter for graphical login after reboot."
    # The Fedora RPM itself may change the boot target before configuration.
    trap 'if (( $? != 0 )); then
        if [[ $(systemctl show -p Id --value display-manager.service) == greetd.service ]]; then
            sudo systemctl disable greetd.service || :
        fi
        if [[ $(systemctl get-default) != "$previous" ]]; then sudo systemctl set-default "$previous"; fi
        install_text "图形登录安装未完成，请检查 greetd 配置。" "Graphical login setup incomplete. Check greetd." >&2
    fi' EXIT
    greeter_packages
    configure_greeter
    install_text "DMS Greeter 已启用。请保存工作后重启，在登录界面选择 Niri。" "DMS Greeter enabled. Save your work, reboot and select Niri at login."
)
