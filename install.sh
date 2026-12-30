#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077

case "${1:-}" in
    -h|--help)
        echo '用法: ./install.sh [--check | --config-only | --restore 备份目录]'
        echo '默认安装依赖、Lamco 服务端及配置，缺少登录管理器时安装 DMS Greeter，新装 RDP 默认关闭。--check 只检查配置，--config-only 跳过依赖安装。'
        exit 0 ;;
    --restore) [[ $# == 2 ]] || exit 2 ;;
    --config-only|--check) [[ $# == 1 ]] || exit 2 ;;
    '') [[ $# == 0 ]] || exit 2 ;;
    *) echo '参数错误，请运行 ./install.sh --help' >&2; exit 2 ;;
esac
if (( EUID == 0 )); then
    echo '请用普通用户执行，安装软件包时才会调用 sudo。' >&2
    exit 1
fi
if [[ ${1:-} != --check ]] && { [[ -n ${NIRI_SOCKET:-} ]] || pgrep -u "$UID" -x 'niri|dms' >/dev/null; }; then
    echo '请退出 niri 和 DMS，在其他桌面或 TTY 中执行，避免热重载和并发写入。' >&2
    exit 1
fi
if (( $# == 0 )); then
    . /etc/os-release
    . ./packages.sh
    install_packages
    . ./lamco.sh
    install_lamco
    python3 -I install.py
    . ./greeter.sh
    install_greeter
    exit 0
fi
exec python3 -I install.py "$@"
