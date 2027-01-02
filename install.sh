#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077
. ./core/console.sh
if [[ ${1:-} == --lang ]]; then
    NIRIFLOW_INSTALL_LANG=${2:?Usage: ./install.sh --lang auto|en|zh}
    shift 2
fi
install_language

# Explicit modes remain usable by scripts. Only the bare entry
# opens the manager. --full bypasses it without changing the module questions.
case "${1:-}" in
    --full) shift ;;
    --menu|--status|--repair|--integrity|--undo-repair|--uninstall|--undo-uninstall)
        exec python3 -IB core/manager.py "$@" ;;
    '')
        if [[ $# == 0 ]]; then
            if command -v python3 >/dev/null; then exec python3 -IB core/manager.py --menu; fi
            install_text '维护菜单需要 Python 3。仅继续完整安装？[y/N]' \
                'Python 3 is required for maintenance. Continue with full installation? [y/N]'
            read -r reply || exit 1
            [[ ${reply,,} == y || ${reply,,} == yes ]] || exit 0
        fi ;;
esac

choice=
preferred=
playerctl_choice=
rdp_backend=
shell_choice=
prompt_choice=
prompt_style=
prompt_effects=
fetch_choice=
fetch_ip=
font_profile=
ligatures=
mode=()
nf_full_install=0
nf_record_packages=0
resume=0
while (( $# )); do
    case "$1" in
        --rdp-backend)
            [[ -z $rdp_backend && ${2:-} =~ ^(keep|niri|dpms|biri)$ ]] || { echo 'Use --rdp-backend keep|niri|dpms' >&2; exit 2; }
            rdp_backend=$2
            shift 2 ;;
        --font-profile)
            [[ -z $font_profile && ${2:-} =~ ^(modern|gnome|noto|cjk|keep)$ ]] || { install_text '请指定 --font-profile modern|gnome|noto|cjk|keep' 'Specify --font-profile modern|gnome|noto|cjk|keep' >&2; exit 2; }
            font_profile=$2
            shift 2 ;;
        --ligatures)
            [[ -z $ligatures && ${2:-} =~ ^(on|off)$ ]] || { install_text '请指定 --ligatures on|off' 'Specify --ligatures on|off' >&2; exit 2; }
            ligatures=$2
            shift 2 ;;
        --prompt-effects)
            [[ -z $prompt_effects && ${2:-} =~ ^(auto|full|off)$ ]] || { install_text '请指定 --prompt-effects auto|full|off' 'Specify --prompt-effects auto|full|off' >&2; exit 2; }
            prompt_effects=$2
            shift 2 ;;
        --fastfetch)
            [[ -z $fetch_choice && ${2:-} =~ ^(always|once|manual|keep)$ ]] || { install_text '请指定 --fastfetch always|once|manual|keep' 'Specify --fastfetch always|once|manual|keep' >&2; exit 2; }
            fetch_choice=$2
            shift 2 ;;
        --fastfetch-ip)
            [[ -z $fetch_ip && ${2:-} =~ ^(show|hide)$ ]] || { install_text '请指定 --fastfetch-ip show|hide' 'Specify --fastfetch-ip show|hide' >&2; exit 2; }
            fetch_ip=$2
            shift 2 ;;
        --prompt-style)
            [[ -z $prompt_style && ${2:-} =~ ^(capsule|powerline|line)$ ]] || { install_text '请指定 --prompt-style capsule|powerline|line' 'Specify --prompt-style capsule|powerline|line' >&2; exit 2; }
            prompt_style=$2
            shift 2 ;;
        --shell)
            [[ -z $shell_choice && ${2:-} =~ ^(keep|fish|bash|zsh)$ ]] || { install_text '请指定 --shell keep|fish|bash|zsh' 'Specify --shell keep|fish|bash|zsh' >&2; exit 2; }
            shell_choice=$2
            shift 2 ;;
        --prompt)
            [[ -z $prompt_choice && ${2:-} =~ ^(keep|starship)$ ]] || { install_text '请指定 --prompt keep|starship' 'Specify --prompt keep|starship' >&2; exit 2; }
            prompt_choice=$2
            shift 2 ;;
        --playerctl)
            if [[ -n $playerctl_choice || ( ${2:-} != install && ${2:-} != skip ) ]]; then
                install_text '请只指定一次 --playerctl install 或 --playerctl skip。' 'Specify --playerctl install or skip only once.' >&2
                exit 2
            fi
            playerctl_choice=$2
            shift 2 ;;
        --terminal|--default-terminal)
            [[ $# -ge 2 && -n $2 ]] || { install_text "$1 缺少参数。" "Missing value for $1." >&2; exit 2; }
            if [[ $1 == --terminal ]]; then
                [[ -z $choice ]] || exit 2
                choice=$2
            else
                [[ -z $preferred ]] || exit 2
                preferred=$2
            fi
            shift 2 ;;
        --restore|--rdp-firewall) mode+=("$@"); break ;;
        *) mode+=("$1"); shift ;;
    esac
done
set -- "${mode[@]}"
if [[ -n $rdp_backend && $# != 0 && ${1:-} != --lamco-only ]]; then
    echo 'Use --rdp-backend with full installation or --lamco-only.' >&2
    exit 2
fi
unset NIRIFLOW_FONTS NIRIFLOW_LIGATURES
case "${1:-}" in
    ''|--check|--config-only|--fonts-only) ;;
    *) [[ -z $font_profile && -z $ligatures ]] || { install_text '该模式不处理字体方案。' 'Font options are not supported in this mode.' >&2; exit 2; } ;;
esac
unset NIRIFLOW_FASTFETCH NIRIFLOW_FASTFETCH_IP
case "${1:-}" in
    ''|--check|--config-only|--terminal-only|--fastfetch-only) ;;
    *) [[ -z $fetch_choice && -z $fetch_ip ]] || { install_text '此模式不支持 Fastfetch 选项。' 'This mode does not support Fastfetch options.' >&2; exit 2; } ;;
esac
if [[ -n $prompt_style || -n $prompt_effects ]]; then
    [[ $prompt_choice != keep ]] || { install_text '提示符样式和动效需要启用 Starship。' 'Prompt styles and effects require Starship.' >&2; exit 2; }
    prompt_choice=starship
fi
if [[ -n $playerctl_choice && $# != 0 ]]; then
    install_text '--playerctl 仅用于完整安装。' '--playerctl is only for a full installation.' >&2
    exit 2
fi
case "${1:-}" in
    --shell-only|--fastfetch-only|--fonts-only)
        [[ -z $preferred ]] || exit 2
        case "$choice" in ''|kitty|ghostty|both) ;; *) exit 2 ;; esac ;;
    ''|--check|--config-only|--terminal-only) ;;
    *) [[ -z $choice && -z $preferred && -z $shell_choice && -z $prompt_choice ]] || { install_text '该模式不处理终端选项。' 'This mode does not support terminal options.' >&2; exit 2; } ;;
esac
case "${1:-}" in
    -h|--help)
        if [[ $NIRIFLOW_INSTALL_LANG == en ]]; then
            cat <<'HELP'
Usage: ./install.sh [mode] [options]
Run ./install.sh in a terminal to open installation and maintenance.
  --menu                   Open the menu explicitly
  --status                 Detect the desktop and show a recommendation
  --full                   Go directly to the full installer
  --repair                 Preview and repair missing components
  --integrity              Check locally without changes
  --undo-repair            Undo the latest file repair
  --uninstall [--dry-run | --yes]  Remove managed user files with a backup
  --undo-uninstall [--dry-run | --yes]  Undo the last uninstall
Sign out of Niri and DMS before redeploying or removing the desktop.
An existing login manager is kept. New RDP installations start disabled.

  --check                  Validate without deploying
  --config-only            Skip package installation
  --restore DIRECTORY      Restore a configuration backup
  --terminal-only          Install and set the terminal on an existing desktop
  --fcitx5-only            Add missing Fcitx5 and Rime settings without installing packages
  --fonts-only             Configure fonts
  --shell-only [--rollback] Configure or undo terminal startup settings
  --fastfetch-only         Configure system information at terminal startup
  --xwayland-only [--rollback] Set up or undo X11 title bar integration
  --plugins-only           Sync pinned plugins without changing settings
  --search-only            Enable search (no folders indexed by default)
  --vmware-only            Install VMware guest integration
  --lamco-only             Update the RDP service and session guard
  --rdp-backend keep|niri|dpms  Optional privacy backend (default: keep, new: stock Niri)
  --rdp-rollback           Restore the previous RDP installation while idle
  --rdp-firewall [--source keep|IP|CIDR|lan|tailscale|all]  TCP 3389 (default keep)

  --terminal kitty|ghostty|both  [--default-terminal kitty|ghostty]
  --font-profile modern|gnome|noto|cjk|keep  [--ligatures on|off]
  --shell keep|fish|bash|zsh  --prompt keep|starship
  --prompt-style capsule|powerline|line  --prompt-effects auto|full|off
  --fastfetch always|once|manual|keep  --fastfetch-ip show|hide
  --playerctl install|skip  Reuse if present. Media keys need playerctl.

Use ./install.sh --lang auto|en|zh or set NIRIFLOW_INSTALL_LANG to select the menu language.
HELP
            exit 0
        fi
        echo '在终端直接运行 ./install.sh 打开安装与维护菜单。'
        echo '--menu 打开菜单，--status 查看检测结果，--full 直接完整安装，--repair 诊断与修复。--integrity 只检查，--undo-repair 撤销文件修复。'
        echo '--uninstall 卸载当前用户的受管文件，--undo-uninstall 撤销卸载。可加 --dry-run 预览或 --yes 确认。'
        echo '安装菜单语言可通过 ./install.sh --lang auto|en|zh 或 NIRIFLOW_INSTALL_LANG=auto、en 或 zh 选择。'
        echo '用法: ./install.sh [--terminal kitty|ghostty|both] [--default-terminal kitty|ghostty] [--playerctl install|skip] [--check | --search-only | --terminal-only | --xwayland-only [--rollback] | --lamco-only | --plugins-only | --vmware-only | --rdp-firewall | --config-only | --restore 备份目录]'
        echo '默认安装依赖、Lamco 服务端及配置，缺少登录管理器时安装 DMS Greeter，新装 RDP 默认关闭。--check 只检查配置，--config-only 跳过依赖安装。'
        echo '--terminal-only 只安装所选终端、外观并切换 Niri 和 DMS 的默认终端。需已有项目桌面。'
        echo '--fcitx5-only 只补齐 Fcitx5 和 Rime 默认设置，保留个人配置，不安装软件包。'
        echo '--fonts-only 单独配置字体。--font-profile modern|gnome|noto|cjk|keep 默认选择现代开发，--ligatures on|off 默认关闭。'
        echo '--shell-only 仅配置已有终端，可选 --terminal kitty|ghostty|both，--rollback 移除本模块的启动设置。'
        echo '--shell keep|fish|bash|zsh 和 --prompt keep|starship 支持完整安装、终端安装及单独配置 Shell，不改登录 Shell。'
        echo '--prompt-style capsule|powerline|line 选择 Starship 样式，首次默认圆角胶囊。'
        echo '--prompt-effects auto|full|off 选择 Starship 动效。默认 Kitty 开启，Ghostty 按需使用，关闭动效仍保留大图标。'
        echo '--fastfetch-only 单独设置系统信息。--fastfetch always|once|manual|keep 选择启动方式，--fastfetch-ip show|hide 控制局域网 IP，初次默认隐藏。'
        echo '完整安装可交互选择。--terminal both 默认使用 Kitty，也可加 --default-terminal ghostty。'
        echo '已有 playerctl 时直接复用。缺少时询问是否安装，回车或非交互默认安装。--playerctl skip 保留绑定，缺少该工具时媒体键不可用。'
        echo '--xwayland-only 安装 X11 动态标题栏，加 --rollback 回退。不会退出当前 X11 应用。'
        echo '--lamco-only 安装或升级 Lamco 修正版和会话监控，不改防火墙。'
        echo '--rdp-backend keep|niri|dpms 保留当前选择、官方 Niri 或 Niri 关屏防窥补丁。'
        echo '--rdp-rollback 空闲时恢复上一次远程模块安装前的状态。'
        echo '--search-only 安装搜索依赖并同步插件，启用 NiriFlow 搜索。默认不索引任何目录。'
        echo '--plugins-only 仅同步插件到项目锁定版本，保留设置，不安装软件或切换服务。'
        echo '--rdp-firewall [--source keep|IP|CIDR|lan|tailscale|all] 仅配置 TCP 3389 入站规则，默认保留现状。'
        echo '--vmware-only 只检测和部署 VMware 客户机适配，保留桌面设置。'
        exit 0 ;;
    --fastfetch-only|--fonts-only)
        [[ $# == 1 && -z $shell_choice && -z $prompt_choice ]] || exit 2 ;;
    --shell-only)
        if [[ $# == 2 && $2 == --rollback && -z $shell_choice && -z $prompt_choice ]]; then
            shell_choice=rollback
            prompt_choice=keep
            set -- --shell-only
        elif [[ $# != 1 ]]; then exit 2; fi ;;
    --restore) [[ $# == 2 ]] || exit 2 ;;
    --xwayland-only)
        shift
        if (( $# == 0 )) || [[ $# == 1 && $1 == --rollback ]]; then
            exec ./modules/xwayland/install.sh "$@"
        fi
        exit 2 ;;
    --vmware-only) [[ $# == 1 ]] || exit 2; exec ./modules/vmware/install.sh ;;
    --rdp-firewall) shift; exec python3 -I modules/rdp/firewall.py "$@" ;;
    --rdp-rollback|--fcitx5-only|--search-only|--terminal-only|--lamco-only|--plugins-only|--config-only|--check) [[ $# == 1 ]] || exit 2 ;;
    '') [[ $# == 0 ]] || exit 2 ;;
    *) install_text '参数错误，请运行 ./install.sh --help' \
        "Invalid arguments. Run ./install.sh --help." >&2; exit 2 ;;
esac
if (( EUID == 0 )); then
    install_text '请用普通用户执行，安装软件包时才会调用 sudo。' \
        "Run as a regular user. The installer calls sudo when needed." >&2
    exit 1
fi
if [[ ${1:-} == --rdp-rollback ]]; then exec python3 -IB modules/rdp/integration.py --rollback; fi
if [[ ${1:-} == --fcitx5-only ]]; then exec python3 -IB core/installer.py "$@"; fi
unset NIRIFLOW_SHELL NIRIFLOW_PROMPT NIRIFLOW_PROMPT_STYLE NIRIFLOW_PROMPT_EFFECTS
. ./modules/fastfetch/select.sh
. ./modules/fonts/select.sh
if [[ ${1:-} == --shell-only || ${1:-} == --fastfetch-only || ${1:-} == --fonts-only ]]; then
    if [[ -n $prompt_style && -z $prompt_effects && -z $choice && -z $shell_choice && -f $HOME/.local/lib/niriflow/shell/.managed ]]; then
        export NIRIFLOW_PROMPT_STYLE=$prompt_style
        exec python3 -IB core/installer.py --style-only
    fi
    . ./modules/shell/select.sh
    . /etc/os-release
    export NIRI_DMS_TERMINALS=${choice:-kitty}
    . ./distros/packages.sh
    if [[ -z $choice ]]; then
        if command -v kitty >/dev/null && command -v ghostty >/dev/null; then
            NIRI_DMS_TERMINALS=both
        elif command -v ghostty >/dev/null; then
            NIRI_DMS_TERMINALS=ghostty
        fi
    fi
    unset NIRI_DMS_DEFAULT
    if [[ $1 == --fonts-only ]]; then
        select_fonts "$1" "$font_profile" "$ligatures"
        install_fonts
        exec python3 -IB core/installer.py --fonts-only
    fi
    if [[ $1 == --fastfetch-only ]]; then
        select_fastfetch "$1" "$fetch_choice" "$fetch_ip"
        install_fastfetch
        exec python3 -IB core/installer.py --shell-only
    fi
    if [[ -n $prompt_effects && -z $shell_choice ]]; then shell_choice=keep; fi
    select_shell --shell-only "$shell_choice" "$prompt_choice" "$prompt_style" "$prompt_effects"
    if [[ $shell_choice != rollback ]]; then install_shell_packages; fi
    exec python3 -IB core/installer.py --shell-only
fi
if [[ ${1:-} == --search-only ]]; then
    . /etc/os-release
    . ./distros/packages.sh
    install_search_packages
    python3 -IB core/installer.py --search-only
    if command -v dms >/dev/null && dms ipc call plugin-scan scan >/dev/null 2>&1; then
        for _ in {1..12}; do
            sleep .35
            if dms ipc call plugins status flowSearch 2>/dev/null | grep -qx loaded; then
                if ! dms ipc call flowSearch colors 2>/dev/null | grep -q '"primary"'; then
                    install_text "DMS 尚未载入新的搜索组件，重新登录后才会显示实时配色和设置搜索。" "Sign in again for live colors and settings search in DMS."
                fi
                install_text "NiriFlow 搜索已加载。运行 niriflow search open 或使用 Ctrl+空格，点击齿轮选择目录。" "NiriFlow Search loaded. Press Ctrl+Space or run niriflow search open, then use the gear to choose folders."
                exit 0
            fi
            dms ipc call plugins enable flowSearch >/dev/null 2>&1 || :
        done
    fi
    install_text "下次启动 DMS 后请在插件设置中检查 NiriFlow 搜索。" "Check NiriFlow Search in plugin settings after starting DMS."
    exit 0
fi
if [[ ${1:-} != --lamco-only && ${1:-} != --check && ${1:-} != --plugins-only ]] && { [[ -n ${NIRI_SOCKET:-} ]] || pgrep -u "$UID" -x 'niri|dms' >/dev/null; }; then
    install_text '请退出 niri 和 DMS，在其他桌面或 TTY 中执行，避免热重载和并发写入。' \
        "Log out of Niri and DMS first. Switching TTYs alone leaves the session running." >&2
    exit 1
fi
# Check the actual renderer before changing packages or the display manager.
if [[ -z ${1:-} || ${1:-} == --check || ${1:-} == --config-only ]] &&
   [[ $(systemd-detect-virt 2>/dev/null || :) == vmware ]]; then
    if command -v python3 >/dev/null; then
        if python3 -IB modules/vmware/graphics.py; then
            :
        elif [[ $? == 1 && ${1:-} != --check && -t 0 ]]; then
            read -r -p "$(install_text '仍要继续吗？[y/N] ' \
                "Continue anyway? [y/N] ")" answer || exit 1
            [[ ${answer,,} == y || ${answer,,} == yes ]] || exit 1
        fi
    else
        install_text '请在 VMware 显示器设置中确认已开启 3D 加速。' 'Check VMware display settings for 3D acceleration.' >&2
    fi
fi
unset NIRIFLOW_XWAYLAND
unset NIRI_DMS_TERMINALS NIRI_DMS_DEFAULT NIRI_DMS_TITLEBAR NIRI_DMS_REUSE_BAR
case "${1:-}" in
    ''|--check|--config-only|--terminal-only)
        . ./modules/terminals/select.sh
        select_terminals "${1:-}" "$choice" "$preferred"
        if [[ ${1:-} != --terminal-only ]]; then
            select_fonts "${1:-}" "$font_profile" "$ligatures"
        fi
        . ./modules/shell/select.sh
        select_shell "${1:-}" "$shell_choice" "$prompt_choice" "$prompt_style" "$prompt_effects"
        select_fastfetch "${1:-}" "$fetch_choice" "$fetch_ip" ;;
esac
case "${1:-}" in
    ''|--terminal-only|--lamco-only)
        . /etc/os-release
        . ./distros/packages.sh ;;
esac
if (( $# == 0 )) || [[ $1 == --terminal-only ]]; then
    . ./modules/terminals/kitty.sh
    if (( $# == 0 )); then
        . ./modules/rdp/select.sh
        nf_full_install=1
        nf_record_packages=1
        resume=${NIRIFLOW_RESUME_STEP:-0}
        [[ $resume =~ ^[0-7]$ ]] || exit 2
        if (( resume == 0 )); then
            install_packages "$playerctl_choice"
            python3 -IB core/progress.py step 1
        fi
        if (( resume <= 1 )); then install_fonts; fi
    else
        [[ -f $HOME/.config/niri/config.kdl && -f $HOME/.local/state/dms/session.json ]] || {
            install_text '请先运行完整安装。' \
                "Run the full installation first." >&2; exit 1;
        }
        install_terminal_packages
    fi
    if (( resume <= 1 )); then
        install_shell_packages
        install_fastfetch
        if (( nf_full_install )); then python3 -IB core/progress.py step 2; fi
    fi
    nf_record_packages=0
    if (( resume <= 5 )) && { (( $# == 0 )) || [[ $NIRI_DMS_TERMINALS != ghostty ]]; }; then
        cache=${XDG_CACHE_HOME:-$HOME/.cache}
        mkdir -p "$cache"
        terminal_work=$(mktemp -d "$cache/niri-terminals.XXXXXXXX")
        trap 'rm -rf -- "$terminal_work"' EXIT
        if (( $# )) && [[ $NIRI_DMS_TERMINALS != ghostty ]]; then prepare_kitty_backend "$terminal_work"; fi
    fi
    if (( $# )); then
        python3 -IB core/installer.py --terminal-only
        exit 0
    fi
fi
if (( $# == 0 )) || [[ $1 == --lamco-only ]]; then
    . ./modules/rdp/package.sh
    . ./modules/rdp/select.sh
    select_rdp_backend "${1:-}"
    if [[ ${NIRIFLOW_UI_UPDATE:-0} == 1 ]] &&
       [[ ! -x /usr/bin/lamco-rdp-server || -e ${XDG_STATE_HOME:-$HOME/.local/state}/niri-dms/lamco-first-install ]]; then
        install_text "远程服务未安装完成，请单独执行 ./niriflow rdp。" "Remote service installation is incomplete. Run ./niriflow rdp separately." >&2
        exit 1
    fi
    if (( resume <= 2 )); then install_lamco; fi
    if (( $# )); then
        install_rdp_stack --lamco-only
        exit 0
    fi
    if (( resume <= 2 )); then python3 -IB core/progress.py step 3; fi
    if (( resume <= 3 )); then
        if [[ ${NIRIFLOW_KEEP_FIREWALL:-0} != 1 ]]; then python3 -I modules/rdp/firewall.py; fi
        python3 -IB core/progress.py step 4
    fi
    if (( resume <= 4 )); then
        ./modules/vmware/install.sh
        python3 -IB core/progress.py step 5
    fi
    if (( resume <= 5 )); then
        if [[ $NIRI_DMS_TERMINALS != ghostty ]]; then prepare_kitty_backend "$terminal_work"; fi
        xw_tmp=$terminal_work/xwayland
        mkdir "$xw_tmp"
        ./modules/xwayland/install.sh --auto "$xw_tmp"
        if [[ -f $xw_tmp/cached ]]; then export NIRIFLOW_XWAYLAND=cached
        elif [[ -f $xw_tmp/xwayland-satellite ]]; then export NIRIFLOW_XWAYLAND=$xw_tmp/xwayland-satellite
        fi
        python3 -IB core/installer.py
        python3 -IB core/progress.py step 6
    fi
    if (( resume <= 6 )); then
        . ./modules/greeter/install.sh
        install_greeter
        python3 -IB core/progress.py step 7
    fi
    install_rdp_stack
    python3 -IB core/progress.py step 8
    python3 -IB core/manager.py --post-install
    install_text '安装流程结束。请核对上方检查结果，在登录界面选择 Niri。' 'Setup finished. Review the report above and select Niri at login.'
    exit 0
fi
exec python3 -IB core/installer.py "$@"
