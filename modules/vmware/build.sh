#!/usr/bin/env bash
# Build only the Wayland clipboard plugin against the installed VMware libraries.
set -euo pipefail
umask 077
# shellcheck source=core/console.sh
. "$(dirname -- "$0")/../../core/console.sh"
[[ -n ${NIRIFLOW_INSTALL_LANG:-} ]] || install_language
(( EUID != 0 )) || { install_text "请以普通用户构建插件。" "Build the plugin as a regular user." >&2; exit 1; }
dest=$(realpath -m -- "${1:?Missing output path}")
cd -- "$(dirname -- "$0")/../.."
. ./core/resources.sh
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
export LC_ALL=C
download_verified vmware-source source.tar.gz
tar -xzf source.tar.gz --strip-components=1
apply_wayland_patch() {
    download_verified "vmware/$1" "$1.patch"
    patch --batch --fuzz=0 -s -p1 < "$1.patch"
}
apply_wayland_patch 0201-dndcp-wayland-configure
apply_wayland_patch 0202-dndcp-data-control-client
apply_wayland_patch 0203-dndcp-wayland-clipboard

build_plugin() {
    export CFLAGS="-O2 -fPIC -std=gnu17" CXXFLAGS="-O2 -fPIC"
    autoreconf -fi
    ./configure --prefix=/usr --sysconfdir=/etc --disable-tests --disable-docs --disable-deploypkg \
        --disable-containerinfo --disable-vgauth --without-xmlsec1 --without-xml2 --without-pam \
        --without-fuse --without-kernel-modules --without-dnet --without-icu --with-gtk4 \
        --with-wayland --with-udev-rules-dir=/usr/lib/udev/rules.d
    # Only link the desktop plugin. Use the runtime's versioned shared libraries.
    sed -i 's|[^[:space:]]*/libvmtools/libvmtools\.la|-l:libvmtools.so.0|g; s|[^[:space:]]*/libhgfs/libhgfs\.la|-l:libhgfs.so.0|g' services/plugins/dndcp/Makefile
    make -s -C lib/hgfsUri hgfsUriPosix.lo
    make -j2 -s -C services/plugins/dndcp
}
trap 'tail -n 24 build.log >&2' ERR
build_plugin >build.log 2>&1
trap - ERR
plugin=services/plugins/dndcp/.libs/libdndcp.so
test -s "$plugin"
install -m 0755 "$plugin" "$dest"
