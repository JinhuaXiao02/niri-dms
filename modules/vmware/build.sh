#!/usr/bin/env bash
# Build only the Wayland clipboard plugin against the installed VMware libraries.
set -euo pipefail
umask 077
(( EUID != 0 )) || { echo '请以普通用户构建插件。' >&2; exit 1; }
dest=$(realpath -m -- "${1:?缺少输出路径}")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
export LC_ALL=C
version=13.1.10
commit=4bdc2007879b28d5bbde67ab4e5f861cd32d5beb
fetch() {
    curl -qfsSL --retry 2 --connect-timeout 15 --max-time 120 --proto '=https' --proto-redir '=https' "$1" -o "$2"
    printf '%s  %s\n' "$3" "$2" | sha256sum --check --strict -
}
fetch "https://github.com/vmware/open-vm-tools/releases/download/stable-$version/open-vm-tools-$version-25901045.tar.gz" source.tar.gz \
    cfde6c8105fd533ed464480d3f7a53016989ae74aa5ee45ed36d626bd5b26e35
tar -xzf source.tar.gz --strip-components=1
apply_wayland_patch() {
    fetch "https://raw.githubusercontent.com/goproslowyo/ovt-wayland/$commit/patches/$1.patch" "$1.patch" "$2"
    patch --batch --fuzz=0 -s -p1 < "$1.patch"
}
apply_wayland_patch 0201-dndcp-wayland-configure b87aad993825da5b98a71484439cc8f8a068ca6d2fed8e50f3f7eff64cdfa169
apply_wayland_patch 0202-dndcp-data-control-client ec12fcbcd1510a5973dc07560e8c638b0274658e9df9ab8365fd3a4552bf64d7
apply_wayland_patch 0203-dndcp-wayland-clipboard 09e2d1bd1b057c0f34083f5222a962b168d6479c8cd4b594c12058fd8d253b3a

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
