# shellcheck shell=bash
# Build only the matching Wayland decoration module, never replace system files.
kitty_release=https://github.com/kovidgoyal/kitty/releases/download/v0.51.1

kitty_build_deps() {
    case "$ID" in
        fedora) system_dnf install gcc patch pkgconf-pkg-config wayland-devel wayland-protocols-devel libxkbcommon-devel dbus-devel python3 tar xz /usr/bin/curl ;;
        arch|cachyos|endeavouros) sudo pacman -S --needed gcc patch pkgconf wayland wayland-protocols libxkbcommon dbus python tar xz curl ;;
        ubuntu|debian) sudo apt-get --no-remove install gcc libc6-dev patch pkg-config libwayland-dev libwayland-bin wayland-protocols libxkbcommon-dev libdbus-1-dev python3 tar xz-utils curl ;;
        *) return 1 ;;
    esac
}

kitty_user_release() (
    local work=$1 app=$HOME/.local/opt/kitty-0.51.1 arch sha cmd
    case "$(uname -m)" in
        x86_64) arch=x86_64; sha=d309be978f017dbdcccae175d281092fefe7c8bc64478fa620581604ab0b53c0 ;;
        aarch64) arch=arm64; sha=9c3e8e38a5068c511e3a94e065cbd2c5af4922d76d2d205d5084018e8572648d ;;
        *) echo '当前架构没有对应的 Kitty 0.51.1 官方包。' >&2; exit 1 ;;
    esac
    for cmd in "$app" "$HOME/.local/bin/kitty" "$HOME/.local/bin/kitten"; do
        if [[ -e $cmd || -L $cmd ]]; then
            echo "已有自定义路径，未覆盖 $cmd。请先核对 Kitty 安装或使用 --config-only。" >&2
            exit 1
        fi
    done
    cd "$work" || exit 1
    download_verified "$kitty_release/kitty-0.51.1-$arch.txz" kitty.txz "$sha"
    mkdir -p "$HOME/.local/opt" "$HOME/.local/bin"
    local tmp
    tmp=$(mktemp -d "$HOME/.local/opt/.kitty.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    tar -xJf kitty.txz -C "$tmp"
    [[ $("$tmp/bin/kitty" --version) == "kitty 0.51.1 "* ]]
    mv -T "$tmp" "$app"
    for cmd in kitty kitten; do ln -s "../opt/kitty-0.51.1/bin/$cmd" "$HOME/.local/bin/$cmd"; done
)

prepare_kitty_backend() {
    local work=$1 module=$PWD/modules/terminals version stock cached
    cached=$HOME/.config/kitty/titlebar-local
    export PATH="$HOME/.local/bin:$PATH"
    version=$(kitty --version | awk 'NR==1 {print $2}')
    if [[ $version != 0.51.1 ]]; then
        if [[ $(printf '%s\n' 0.51.1 "$version" | sort -V | head -1) == 0.51.1 ]]; then
            echo "保留较新的 Kitty $version，使用其原生标题栏。自定义绘制只适配 0.51.1。" >&2
            return
        fi
        echo '系统 Kitty 版本较早，同时安装官方 0.51.1 到 ~/.local/opt。'
        kitty_build_deps
        kitty_user_release "$work"
        hash -r
    fi
    [[ $(kitty --version) == 'kitty 0.51.1 '* ]] || { echo '未找到匹配的 Kitty。' >&2; return 1; }
    stock=$(kitty +runpy 'from kitty.constants import glfw_path; print(glfw_path("wayland"))')
    if [[ -e $cached || -L $cached ]]; then
        if [[ -L $cached || ! -f $cached/titlebar.py || ! -f $cached/glfw-wayland.so ]] ||
            ! diff -Zq "$module/titlebar.patch" "$cached/titlebar.patch"; then
            echo "已有其他标题栏配置，请先检查 $cached。" >&2
            return 1
        fi
        if grep -Fq "$(sha256sum <"$stock" | cut -d' ' -f1)" "$cached/titlebar.py" &&
           grep -Fq "$(sha256sum <"$cached/glfw-wayland.so" | cut -d' ' -f1)" "$cached/titlebar.py"; then
            export NIRI_DMS_REUSE_BAR=1
            echo 'Kitty 标题栏与当前程序匹配，复用本地构建。'
            return
        fi
    fi
    if [[ $version == 0.51.1 ]]; then kitty_build_deps; fi
    (
        cd "$work" || exit 1
        download_verified "$kitty_release/kitty-0.51.1.tar.xz" kitty.tar.xz d10050949feed8bfa584eb28c2a458996aa6e96d9c6b199f8f03980e37c42312
        tar -xJf kitty.tar.xz
        cd kitty-0.51.1 || exit 1
        patch --batch --fuzz=0 -p1 < "$module/titlebar.patch"
        python3 -I "$module/build-titlebar.py" "$stock" "$work/titlebar-local"
        kitty +runpy 'import ctypes,sys; ctypes.CDLL(sys.argv[-1])' "$work/titlebar-local/glfw-wayland.so"
    )
    export NIRI_DMS_TITLEBAR="$work/titlebar-local"
}
