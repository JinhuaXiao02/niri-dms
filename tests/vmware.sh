#!/usr/bin/env bash
# Simulate virtualization detection and installed state without contacting a host.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
sandbox=$(mktemp -d)
trap 'rm -rf -- "$sandbox"' EXIT
export HOME="$sandbox/home" XDG_CONFIG_HOME="$sandbox/home/.config" PATH="$sandbox/bin:$PATH"
mkdir -p "$HOME" "$sandbox/bin"
cat > "$sandbox/bin/systemd-detect-virt" <<'MOCK'
#!/bin/sh
echo "$VIRT"
test "$VIRT" != none
MOCK
cat > "$sandbox/bin/sudo" <<'MOCK'
#!/bin/sh
echo "unexpected sudo" >&2
exit 91
MOCK
chmod +x "$sandbox/bin/"*
for v in none kvm oracle docker; do
    NIRIFLOW_INSTALL_LANG=zh VIRT=$v ./install.sh --vmware-only | grep -q '跳过'
done
[[ -z $(ls -A "$HOME") ]]
export VIRT=vmware
cat > "$sandbox/bin/systemctl" <<'MOCK'
#!/bin/sh
case "$*" in
    '--user status '*) echo "vmtoolsd -n vmusr --plugin-path $HOME/.local/lib/niri-dms/vmware/plugins" ;;
    'is-active --quiet vmtoolsd.service'|'is-active --quiet open-vm-tools.service') exit "${FAIL:-0}" ;;
    *) exit 0 ;;
esac
MOCK
cat > "$sandbox/bin/vmware-toolbox-cmd" <<'MOCK'
#!/bin/sh
echo "13.1.10.0.25901045"
MOCK
chmod +x "$sandbox/bin/"*
dir="$XDG_CONFIG_HOME/systemd/user/app-vmware\x2duser@autostart.service.d"
mkdir -p "$dir" "$HOME/.local/lib/niri-dms/vmware/plugins"
touch "$HOME/.local/lib/niri-dms/vmware/plugins/libdndcp.so"
echo '# Managed by niri-dms/vmware' > "$dir/70-niri-dms-vmware.conf"
modules/vmware/install.sh --check | grep 'Wayland' >/dev/null
if FAIL=1 modules/vmware/install.sh --check >/dev/null; then exit 1; fi
echo 'VMware checks PASS'
