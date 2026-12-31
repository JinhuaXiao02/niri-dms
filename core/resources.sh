# shellcheck shell=bash
# Resolve before any installer changes into its build directory.
resource_cli=$(cd -- "${BASH_SOURCE[0]%/*}" && pwd)/resources.py
download_verified() {
    python3 -IB "$resource_cli" --copy "$@"
}
resource_version() {
    python3 -IB "$resource_cli" --version-of "$1"
}
