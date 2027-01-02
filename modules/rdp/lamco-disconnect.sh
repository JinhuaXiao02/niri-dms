# shellcheck shell=bash
# shellcheck disable=SC2154  # lamco_service and lamco_version come from package.sh.
# Run as the desktop user. Keep the package's PAM files, GUI and system units.
lamco_build_deps() {
    case "$ID" in
        arch|cachyos|endeavouros)
            sudo pacman -S --needed base-devel clang cmake nasm pkgconf xz curl python \
                dbus libpipewire libxkbcommon pam libva mesa wayland fuse3 openssl ;;
        fedora)
            system_dnf install gcc gcc-c++ make cmake clang clang-devel nasm pkgconf-pkg-config \
                tar xz /usr/bin/curl python3 pipewire-devel libxkbcommon-devel pam-devel \
                libva-devel mesa-libgbm-devel wayland-devel dbus-devel fuse3-devel openssl-devel ;;
        ubuntu|debian)
            sudo apt-get --no-remove install build-essential clang libclang-dev cmake nasm pkgconf \
                xz-utils curl python3 libpipewire-0.3-dev libspa-0.2-dev libxkbcommon-dev libpam0g-dev \
                libva-dev libgbm-dev libwayland-dev libdbus-1-dev libfuse3-dev libssl-dev ;;
        *) install_text "不支持的系统 $ID" "Unsupported system: $ID" >&2; return 1 ;;
    esac
}

lamco_rust() {
    local arch
    if cargo --version >/dev/null 2>&1 && rustc --version 2>/dev/null | grep -Eq '^rustc 1\.(9[5-9]|[1-9][0-9]{2,})\.'; then
        return
    fi
    # Debian/Ubuntu may ship a compiler older than Lamco's minimum version.
    arch=$(uname -m)
    install_text "临时安装 Rust 1.95 编译工具链，构建完成后移除。" "Installing Rust 1.95 temporarily for this build."
    download_verified "rustup-$arch" rustup-init
    chmod 700 rustup-init
    export RUSTUP_HOME="$PWD/rustup" CARGO_HOME="$PWD/cargo" RUSTUP_TOOLCHAIN=1.95.0
    RUSTUP_INIT_SKIP_PATH_CHECK=yes ./rustup-init -y --profile minimal --default-toolchain 1.95.0 --no-modify-path
    export PATH="$CARGO_HOME/bin:$PATH"
}

lamco_tool() {
    download_verified "tools/$1" "$1" --local "$HOME/.config/dms/plugins/remoteDesktop/../tools/$1"
}

lamco_native_version() {
    /usr/bin/lamco-rdp-server --version | head -1
}

lamco_fix_files() {
    local base=$HOME/.local/lib/dms-lamco-$lamco_version
    [[ -x $base/launch && -x $HOME/.local/bin/lamco-rdp-rollback && -x $base/lamco-rdp-server ]] &&
        grep -aFq 'Desktop disconnect: Deactivate All queued' "$base/lamco-rdp-server" &&
        [[ $("$base/lamco-rdp-server" --version | head -1) == "lamco-rdp-server $lamco_version" ]]
}

lamco_verify_fix() {
    local base=$HOME/.local/lib/dms-lamco-$lamco_version
    lamco_fix_files &&
        [[ $(systemctl --user show "$lamco_service" -p ExecStart --value) == *"path=$base/launch ;"* ]]
}

# Update a known installation atomically. A running daemon keeps its original
# executable until the user restarts it. Never replace the packaged binary.
lamco_replace_binary() (
    set -euo pipefail
    umask 077
    local base=$HOME/.local/lib/dms-lamco-$lamco_version
    local state=${XDG_STATE_HOME:-$HOME/.local/state}/niri-dms
    local bin=$base/lamco-rdp-server tmp backup
    [[ $(lamco_native_version) == "lamco-rdp-server $lamco_version" ]]
    lamco_fix_files
    [[ ! -L $bin && ! -L $base && -O $bin && -O $base ]]
    tmp=$(mktemp "$base/.capture.XXXXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    install -m700 "$1" "$tmp"
    grep -aFq 'Desktop disconnect: Deactivate All queued' "$tmp"
    grep -aFq 'DMS capture: fresh frame sent' "$tmp"
    grep -aFq 'DMS capture: released idle stream' "$tmp"
    lamco_guard_present "$tmp"
    [[ $("$tmp" --version | head -1) == "lamco-rdp-server $lamco_version" ]]
    mkdir -p "$state"
    backup=$(mktemp -d "$state/lamco-capture.XXXXXXXX")
    cp -p -- "$bin" "$backup/"
    mv -fT -- "$tmp" "$bin"
    install_text "已升级 Lamco 用户程序，服务下次启动时生效。旧版备份在 $backup" "Lamco updated for next start. Backup: $backup"
)

lamco_build_fix() (
    set -euo pipefail
    umask 077
    local work archive=lamco-rdp-server-$lamco_version.tar.xz
    install_text '在本机编译 Lamco 修正版，需要数 GB 临时空间。' 'Building the patched Lamco server locally. Several GB of temporary storage required.'
    if [[ ${NIRIFLOW_UI_UPDATE:-0} != 1 ]]; then lamco_build_deps; fi
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    work=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/niri-lamco-fix.XXXXXXXX")
    trap 'if (( $? != 0 )); then install_text "构建或安装未完成，排除错误后可运行 ./install.sh --lamco-only 重试。" "Build or installation incomplete. Fix the error and run ./install.sh --lamco-only to retry." >&2; fi
          rm -rf -- "$work"' EXIT
    cd "$work"
    lamco_tool build-lamco-disconnect.sh
    lamco_tool lamco-capture.py
    lamco_tool lamco-cursor.py
    lamco_tool lamco-desktop.py
    lamco_tool capture_gate.rs
    lamco_tool use-lamco-disconnect.sh
    download_verified lamco-source "$archive"
    lamco_rust
    XDG_CACHE_HOME="$work" CARGO_TARGET_DIR=target bash build-lamco-disconnect.sh "$work/$archive"
    if [[ $1 == upgrade ]]; then
        lamco_replace_binary "$work"/dms-lamco.*/target/release/lamco-rdp-server
    else
        bash use-lamco-disconnect.sh "$work"/dms-lamco.*
    fi
)

lamco_guard_present() {
    grep -aFq 'NiriFlow pointer' "$1" && grep -aFq 'NiriFlowDesktop' "$1"
}

lamco_ensure_capture() {
    local binary=$HOME/.local/lib/dms-lamco-$lamco_version/lamco-rdp-server
    if [[ ${NIRIFLOW_REBUILD_LAMCO:-0} != 1 ]] && grep -aFq 'DMS capture: fresh frame sent' "$binary" &&
       grep -aFq 'DMS capture: released idle stream' "$binary" && lamco_guard_present "$binary"; then
        install_text "已确认 Lamco 主动断开、采集恢复和空闲释放修正，跳过构建。" "Existing disconnect, capture recovery and idle release patches verified. Skipping build."
    else
        lamco_build_fix upgrade
    fi
}

install_lamco_fix() (
    set -euo pipefail
    umask 077
    local base=$HOME/.local/lib/dms-lamco-$lamco_version
    local drop=$HOME/.config/systemd/user/$lamco_service.d/80-dms-disconnect.conf
    if [[ $(lamco_native_version) != "lamco-rdp-server $lamco_version" ]]; then
        install_text "断开修正仅适配原生 Lamco $lamco_version。已保留当前版本，未应用修正。" "Only Lamco $lamco_version is supported. Current version unchanged." >&2
        exit 1
    fi
    if [[ -f $base/disabled.conf && ! -e $drop && ! -L $drop ]]; then
        if [[ ${1:-} != --lamco-only ]]; then
            install_text "保留手动回退选择。要重新启用修正版，请运行 ./install.sh --lamco-only。" "Keeping your rollback. Run ./install.sh --lamco-only to re-enable."
            exit 0
        fi
        lamco_fix_files || { install_text "回退前的修正版未通过验证，保留原版。" "Patched server failed verification. Kept the original." >&2; exit 1; }
        grep -Fxq "ExecStart=%h/.local/lib/dms-lamco-$lamco_version/launch" "$base/disabled.conf"
        lamco_ensure_capture
        mkdir -p "$(dirname "$drop")"
        mv "$base/disabled.conf" "$drop"
        if ! systemctl --user daemon-reload || ! lamco_verify_fix; then
            mv "$drop" "$base/disabled.conf"
            systemctl --user daemon-reload
            install_text "切换失败，已撤销本次更改。" "Switch failed. Reverted changes." >&2
            exit 1
        fi
        install_text "已恢复修正版，下次启动服务时生效。" "Patch restored. Takes effect next time the service starts."
        exit 0
    fi
    if [[ -f $drop ]]; then
        if ! lamco_verify_fix; then
            install_text "现有 Lamco 覆盖配置未通过验证，请检查服务和修正版文件，未覆盖。" "Lamco override failed verification. Check the service and binary. Existing files preserved." >&2
            exit 1
        fi
        lamco_ensure_capture
        exit 0
    fi
    if [[ -e $base || -L $base || -L $drop || -e $HOME/.local/bin/lamco-rdp-rollback ]]; then
        install_text "发现不完整或冲突的 Lamco 文件，请检查后重试。" "Incomplete or conflicting Lamco files. Check before retrying." >&2
        exit 1
    fi
    if [[ $(systemctl --user show "$lamco_service" -p ActiveState --value) != inactive ]]; then
        install_text "请先关闭原版远程桌面，再运行 ./install.sh --lamco-only。未中断现有连接。" "Stop the original remote desktop first, then run ./install.sh --lamco-only. No session was disconnected." >&2
        exit 1
    fi
    lamco_build_fix install
    lamco_verify_fix || { install_text "未确认 Lamco 修正版配置生效。" "Cannot verify the active Lamco patch." >&2; exit 1; }
    grep -aFq 'DMS capture: fresh frame sent' "$base/lamco-rdp-server"
    grep -aFq 'DMS capture: released idle stream' "$base/lamco-rdp-server"
    lamco_guard_present "$base/lamco-rdp-server"
    install_text "Lamco 主动断开、采集恢复、鼠标适配和桌面会话检测已配置。" "Lamco disconnect, capture recovery, cursor handling and session detection configured."
)
