# shellcheck shell=bash
# shellcheck disable=SC2154  # lamco_service and lamco_release come from package.sh.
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
        *) echo "不支持的系统 $ID" >&2; return 1 ;;
    esac
}

lamco_rust() {
    local arch sha
    if cargo --version >/dev/null 2>&1 && rustc --version 2>/dev/null | grep -Eq '^rustc 1\.(9[5-9]|[1-9][0-9]{2,})\.'; then
        return
    fi
    # Debian/Ubuntu may ship a compiler older than Lamco's minimum version.
    arch=$(uname -m)
    case "$arch" in
        x86_64) sha=20a06e644b0d9bd2fbdbfd52d42540bdde820ea7df86e92e533c073da0cdd43c ;;
        aarch64) sha=e3853c5a252fca15252d07cb23a1bdd9377a8c6f3efa01531109281ae47f841c ;;
        *) echo '请先安装 Rust 1.95 或更高版本及 Cargo。' >&2; return 1 ;;
    esac
    echo '临时安装 Rust 1.95 编译工具链，构建完成后移除。'
    download_verified "https://static.rust-lang.org/rustup/archive/1.28.2/$arch-unknown-linux-gnu/rustup-init" rustup-init "$sha"
    chmod 700 rustup-init
    export RUSTUP_HOME="$PWD/rustup" CARGO_HOME="$PWD/cargo" RUSTUP_TOOLCHAIN=1.95.0
    RUSTUP_INIT_SKIP_PATH_CHECK=yes ./rustup-init -y --profile minimal --default-toolchain 1.95.0 --no-modify-path
    export PATH="$CARGO_HOME/bin:$PATH"
}

lamco_tool() {
    # Reuse the plugin checkout only after verifying a private copy. An independent
    # --lamco-only install can also fetch the same tool from the pinned revision.
    local name=$1 sha=$2 commit local_tool="$HOME/.config/dms/plugins/remoteDesktop/../tools/$1"
    if [[ -f $local_tool ]]; then
        cp -- "$local_tool" "$name"
        if printf '%s  %s\n' "$sha" "$name" | sha256sum --check --status -; then return; fi
    fi
    commit=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["plugins"]["remoteDesktop"]["commit"])' "$project/.config/dms/plugins.lock.json")
    [[ $commit =~ ^[0-9a-f]{40}$ ]]
    download_verified "https://raw.githubusercontent.com/JinhuaXiao02/niriflow-plugins/$commit/tools/$name" "$name" "$sha"
}

lamco_native_version() {
    /usr/bin/lamco-rdp-server --version | head -1
}

lamco_fix_files() {
    local base=$HOME/.local/lib/dms-lamco-1.4.6
    [[ -x $base/launch && -x $HOME/.local/bin/lamco-rdp-rollback && -x $base/lamco-rdp-server ]] &&
        grep -aFq 'Desktop disconnect: Deactivate All queued' "$base/lamco-rdp-server" &&
        [[ $("$base/lamco-rdp-server" --version | head -1) == 'lamco-rdp-server 1.4.6' ]]
}

lamco_verify_fix() {
    local base=$HOME/.local/lib/dms-lamco-1.4.6
    lamco_fix_files &&
        [[ $(systemctl --user show "$lamco_service" -p ExecStart --value) == *"path=$base/launch ;"* ]]
}

# Update a known installation atomically. A running daemon keeps its original
# executable until the user restarts it. Never replace the packaged binary.
lamco_replace_binary() (
    set -euo pipefail
    umask 077
    local base=$HOME/.local/lib/dms-lamco-1.4.6
    local state=${XDG_STATE_HOME:-$HOME/.local/state}/niri-dms
    local bin=$base/lamco-rdp-server tmp backup
    [[ $(lamco_native_version) == 'lamco-rdp-server 1.4.6' ]]
    lamco_fix_files
    [[ ! -L $bin && ! -L $base && -O $bin && -O $base ]]
    tmp=$(mktemp "$base/.capture.XXXXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    install -m700 "$1" "$tmp"
    grep -aFq 'Desktop disconnect: Deactivate All queued' "$tmp"
    grep -aFq 'DMS capture: fresh frame sent' "$tmp"
    grep -aFq 'DMS capture: released idle stream' "$tmp"
    [[ $("$tmp" --version | head -1) == 'lamco-rdp-server 1.4.6' ]]
    mkdir -p "$state"
    backup=$(mktemp -d "$state/lamco-capture.XXXXXXXX")
    cp -p -- "$bin" "$backup/"
    mv -fT -- "$tmp" "$bin"
    echo "已升级 Lamco 用户程序，服务下次启动时生效。旧版备份在 $backup"
)

lamco_build_fix() (
    set -euo pipefail
    umask 077
    local project=$PWD work archive=lamco-rdp-server-1.4.6.tar.xz
    echo '构建 Lamco 主动断开、采集恢复和空闲释放修正版，需要下载源码并占用数 GB 临时空间。'
    lamco_build_deps
    mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
    work=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/niri-lamco-fix.XXXXXXXX")
    trap 'if (( $? != 0 )); then echo "构建或安装未完成，排除错误后可运行 ./install.sh --lamco-only 重试。" >&2; fi
          rm -rf -- "$work"' EXIT
    cd "$work"
    lamco_tool build-lamco-disconnect.sh cf5c6fdc89ef01b8105bb311903645115dbc66674abab6b348a301b324926ff1
    lamco_tool lamco-capture.py 9f3e0e4d8f0aad50f7971039307224f54bc11a359b2f19576c2474ccbf559e91
    lamco_tool capture_gate.rs 3bbddf5a3fd4cdedef47a683cb8c5c19bd8a6ee3336f51df1d7066f3d309e40a
    lamco_tool use-lamco-disconnect.sh f56cdf974c232df964197e3000a5518eb08bdd18151e85d5f6be5e03770cd49d
    download_verified "$lamco_release/$archive" "$archive" cfd616713a2577c44e530fee3fb76ba4663bb4585e55021efd7aebc5795c6d6c
    lamco_rust
    XDG_CACHE_HOME="$work" CARGO_TARGET_DIR=target bash build-lamco-disconnect.sh "$work/$archive"
    if [[ $1 == upgrade ]]; then
        lamco_replace_binary "$work"/dms-lamco.*/target/release/lamco-rdp-server
    else
        bash use-lamco-disconnect.sh "$work"/dms-lamco.*
    fi
)

lamco_ensure_capture() {
    local binary=$HOME/.local/lib/dms-lamco-1.4.6/lamco-rdp-server
    if grep -aFq 'DMS capture: fresh frame sent' "$binary" &&
       grep -aFq 'DMS capture: released idle stream' "$binary"; then
        echo '已确认 Lamco 主动断开、采集恢复和空闲释放修正，跳过构建。'
    else
        lamco_build_fix upgrade
    fi
}

install_lamco_fix() (
    set -euo pipefail
    umask 077
    local base=$HOME/.local/lib/dms-lamco-1.4.6
    local drop=$HOME/.config/systemd/user/$lamco_service.d/80-dms-disconnect.conf
    if [[ $(lamco_native_version) != 'lamco-rdp-server 1.4.6' ]]; then
        echo '断开修正仅适配原生 Lamco 1.4.6。已保留当前版本，未应用修正。' >&2
        exit 1
    fi
    if [[ -f $base/disabled.conf && ! -e $drop && ! -L $drop ]]; then
        if [[ ${1:-} != --lamco-only ]]; then
            echo '保留手动回退选择。要重新启用修正版，请运行 ./install.sh --lamco-only。'
            exit 0
        fi
        lamco_fix_files || { echo '回退前的修正版未通过验证，保留原版。' >&2; exit 1; }
        grep -Fxq 'ExecStart=%h/.local/lib/dms-lamco-1.4.6/launch' "$base/disabled.conf"
        lamco_ensure_capture
        mkdir -p "$(dirname "$drop")"
        mv "$base/disabled.conf" "$drop"
        if ! systemctl --user daemon-reload || ! lamco_verify_fix; then
            mv "$drop" "$base/disabled.conf"
            systemctl --user daemon-reload
            echo '切换失败，已撤销本次更改。' >&2
            exit 1
        fi
        echo '已恢复修正版，下次启动服务时生效。'
        exit 0
    fi
    if [[ -f $drop ]]; then
        if ! lamco_verify_fix; then
            echo '现有 Lamco 覆盖配置未通过验证，请检查服务和修正版文件，未覆盖。' >&2
            exit 1
        fi
        lamco_ensure_capture
        exit 0
    fi
    if [[ -e $base || -L $base || -L $drop || -e $HOME/.local/bin/lamco-rdp-rollback ]]; then
        echo '发现不完整或冲突的 Lamco 文件，请检查后重试。' >&2
        exit 1
    fi
    if [[ $(systemctl --user show "$lamco_service" -p ActiveState --value) != inactive ]]; then
        echo '请先关闭原版远程桌面，再运行 ./install.sh --lamco-only。未中断现有连接。' >&2
        exit 1
    fi
    lamco_build_fix install
    lamco_verify_fix || { echo '未确认 Lamco 修正版配置生效。' >&2; exit 1; }
    grep -aFq 'DMS capture: fresh frame sent' "$base/lamco-rdp-server"
    grep -aFq 'DMS capture: released idle stream' "$base/lamco-rdp-server"
    echo 'Lamco 主动断开、采集恢复和空闲释放修正版已配置。'
)
