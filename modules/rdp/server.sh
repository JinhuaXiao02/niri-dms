#!/usr/bin/env bash
# Called from the RDP transaction after prerequisites and the backup.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
. /etc/os-release
. ./distros/packages.sh
. ./modules/rdp/package.sh
. ./modules/rdp/lamco-disconnect.sh
install_lamco_fix "${1:-}"
