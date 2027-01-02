# shellcheck shell=bash
# Build only the matching Wayland decoration module, never replace system files.

kitty_build_deps() {
    case "$ID" in
        fedora) system_dnf install gcc patch pkgconf-pkg-config wayland-devel wayland-protocols-devel libxkbcommon-devel dbus-devel python3 tar xz /usr/bin/curl ;;
        arch|cachyos|endeavouros) sudo pacman -S --needed gcc patch pkgconf wayland wayland-protocols libxkbcommon dbus python tar xz curl ;;
        ubuntu|debian) sudo apt-get --no-remove install gcc libc6-dev patch pkg-config libwayland-dev libwayland-bin wayland-protocols libxkbcommon-dev libdbus-1-dev python3 tar xz-utils curl ;;
        *) return 1 ;;
    esac
}

kitty_user_release() (
    local work=$1 app=$HOME/.local/opt/kitty-$kitty_baseline arch cmd
    case "$(uname -m)" in
        x86_64) arch=x86_64 ;;
        aarch64) arch=arm64 ;;
        *) install_text "当前架构没有对应的 Kitty $kitty_baseline 官方包。" "No official Kitty $kitty_baseline package for this architecture." >&2; exit 1 ;;
    esac
    for cmd in "$app" "$HOME/.local/bin/kitty" "$HOME/.local/bin/kitten"; do
        if [[ -e $cmd || -L $cmd ]]; then
            install_text "已有自定义路径，未覆盖 $cmd。请先核对 Kitty 安装或使用 --config-only。" "Custom path detected. Kept $cmd. Check Kitty or use --config-only." >&2
            exit 1
        fi
    done
    cd "$work" || exit 1
    download_verified "kitty-$arch" kitty.txz
    mkdir -p "$HOME/.local/opt" "$HOME/.local/bin"
    local tmp
    tmp=$(mktemp -d "$HOME/.local/opt/.kitty.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    tar -xJf kitty.txz -C "$tmp"
    [[ $("$tmp/bin/kitty" --version) == "kitty $kitty_baseline "* ]]
    mv -T "$tmp" "$app"
    for cmd in kitty kitten; do ln -s "../opt/kitty-$kitty_baseline/bin/$cmd" "$HOME/.local/bin/$cmd"; done
)

prepare_kitty_backend() {
    local work=$1 module=$PWD/modules/terminals version stock cached kitty_baseline
    kitty_baseline=$(resource_version kitty)
    cached=$HOME/.config/kitty/titlebar-local
    export PATH="$HOME/.local/bin:$PATH"
    version=$(kitty --version | awk 'NR==1 {print $2}')
    if [[ $version != "$kitty_baseline" ]]; then
        if [[ $(printf '%s\n' "$kitty_baseline" "$version" | sort -V | head -1) == "$kitty_baseline" ]]; then
            install_text "保留较新的 Kitty $version，使用其原生标题栏。自定义绘制只适配 $kitty_baseline。" "Keeping Kitty $version and its native title bar. Custom rendering targets $kitty_baseline." >&2
            return
        fi
        install_text "系统 Kitty 版本较早，同时安装官方 $kitty_baseline 到 ~/.local/opt。" "Installing Kitty $kitty_baseline under ~/.local/opt alongside the older system version."
        kitty_build_deps
        kitty_user_release "$work"
        hash -r
    fi
    [[ $(kitty --version) == "kitty $kitty_baseline "* ]] || { install_text "未找到匹配的 Kitty。" "Matching Kitty version not found." >&2; return 1; }
    stock=$(kitty +runpy 'from kitty.constants import glfw_path; print(glfw_path("wayland"))')
    if [[ -e $cached || -L $cached ]]; then
        if [[ -L $cached || ! -f $cached/titlebar.py || ! -f $cached/glfw-wayland.so ]] ||
            ! diff -Zq "$module/titlebar.patch" "$cached/titlebar.patch"; then
            install_text "已有其他标题栏配置，请先检查 $cached。" "Check existing title bar configuration at $cached" >&2
            return 1
        fi
        if grep -Fq "$(sha256sum <"$stock" | cut -d' ' -f1)" "$cached/titlebar.py" &&
           grep -Fq "$(sha256sum <"$cached/glfw-wayland.so" | cut -d' ' -f1)" "$cached/titlebar.py"; then
            export NIRI_DMS_REUSE_BAR=1
            install_text "Kitty 标题栏与当前程序匹配，复用本地构建。" "Reusing the matching Kitty title bar build."
            return
        fi
    fi
    if [[ $version == "$kitty_baseline" ]]; then kitty_build_deps; fi
    (
        cd "$work" || exit 1
        download_verified kitty-source kitty.tar.xz
        tar -xJf kitty.tar.xz
        cd "kitty-$kitty_baseline" || exit 1
        patch --batch --fuzz=0 -p1 < "$module/titlebar.patch"
        python3 -I "$module/build-titlebar.py" "$stock" "$work/titlebar-local"
        kitty +runpy 'import ctypes,sys; ctypes.CDLL(sys.argv[-1])' "$work/titlebar-local/glfw-wayland.so"
    )
    export NIRI_DMS_TITLEBAR="$work/titlebar-local"
}
