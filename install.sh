#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077

case "${1:-}" in
    -h|--help)
        echo '用法: ./install.sh [--check | --lamco-only | --plugins-only | --vmware-only | --rdp-firewall | --config-only | --restore 备份目录]'
        echo '默认安装依赖、Lamco 服务端及配置，缺少登录管理器时安装 DMS Greeter，新装 RDP 默认关闭。--check 只检查配置，--config-only 跳过依赖安装。'
        echo '--lamco-only 仅安装或升级 Lamco 主动断开和采集恢复修正版，不改桌面和防火墙。'
        echo '--plugins-only 仅迁移两个插件到项目锁定版本，保留设置，不安装软件或切换服务。'
        echo '--rdp-firewall [--source keep|IP|CIDR|lan|tailscale|all] 仅配置 TCP 3389 入站规则，默认保留现状。'
        echo '--vmware-only 只检测和部署 VMware 客户机适配，保留桌面设置。'
        exit 0 ;;
    --restore) [[ $# == 2 ]] || exit 2 ;;
    --vmware-only) [[ $# == 1 ]] || exit 2; exec ./modules/vmware/install.sh ;;
    --rdp-firewall) shift; exec python3 -I modules/rdp/firewall.py "$@" ;;
    --lamco-only|--plugins-only|--config-only|--check) [[ $# == 1 ]] || exit 2 ;;
    '') [[ $# == 0 ]] || exit 2 ;;
    *) echo '参数错误，请运行 ./install.sh --help' >&2; exit 2 ;;
esac
if (( EUID == 0 )); then
    echo '请用普通用户执行，安装软件包时才会调用 sudo。' >&2
    exit 1
fi
if [[ ${1:-} != --lamco-only && ${1:-} != --check && ${1:-} != --plugins-only ]] && { [[ -n ${NIRI_SOCKET:-} ]] || pgrep -u "$UID" -x 'niri|dms' >/dev/null; }; then
    echo '请退出 niri 和 DMS，在其他桌面或 TTY 中执行，避免热重载和并发写入。' >&2
    exit 1
fi
if (( $# == 0 )) || [[ $1 == --lamco-only ]]; then
    . /etc/os-release
    . ./packages.sh
    if (( $# == 0 )); then install_packages; fi
    . ./lamco.sh
    . ./modules/rdp/lamco-disconnect.sh
    install_lamco
    if (( $# )); then
        install_lamco_fix --lamco-only
        exit 0
    fi
    python3 -I modules/rdp/firewall.py
    ./modules/vmware/install.sh
    python3 -I install.py
    . ./greeter.sh
    install_greeter
    install_lamco_fix
    exit 0
fi
exec python3 -I install.py "$@"
