# shellcheck shell=bash
. ./core/console.sh
select_fonts() {
    local mode=$1 profile=$2 ligatures=$3 answer saved=modern features=off
    local state=$HOME/.config/niriflow/fonts/selection
    if [[ -f $state && ! -L $state ]]; then
        read -r saved features < "$state" || return 2
    fi
    if [[ -t 0 && -z $profile && ( -z $mode || $mode == --fonts-only ) ]]; then
        install_text $'\n字体方案' \
            $'\nFont profile'
        while true; do
            read -r -p "$(install_options list "$saved" \
                modern '1 现代开发 · Inter + JetBrains Mono（推荐）' '1 Modern: Inter + JetBrains Mono (recommended)' \
                gnome '2 GNOME · Adwaita Sans + Mono' '2 GNOME: Adwaita Sans + Mono' \
                noto '3 通用 · Noto Sans + Mono' '3 Noto Sans + Mono' \
                cjk '4 中文 · Noto Sans CJK SC + Sarasa Mono SC' '4 Chinese: Noto Sans CJK SC + Sarasa Mono SC' \
                keep '5 保留现有字体' '5 Keep current fonts')" answer || return 2
            case "$answer" in
                1) profile=modern ;; 2) profile=gnome ;; 3) profile=noto ;;
                4) profile=cjk ;; 5) profile=keep ;; '') profile=$saved ;; *) continue ;;
            esac
            break
        done
        if [[ $profile != keep && -z $ligatures ]]; then
            while true; do
                read -r -p "$(install_text '终端编程连字：' 'Programming ligatures: ')$(install_options inline "$features" \
                    on '1 开启' '1 On' \
                    off '2 关闭' '2 Off')" answer || return 2
                case "${answer,,}" in
                    1|on) ligatures=on ;; 2|off) ligatures=off ;;
                    '') break ;; *) continue ;;
                esac
                break
            done
        fi
    fi
    profile=${profile:-$saved}
    case "$profile" in modern|gnome|noto|cjk|keep) ;; *) return 2 ;; esac
    [[ $profile != keep || -z $ligatures ]] || { install_text '保留字体时不能同时更改连字。' \
        "Cannot change ligatures when keeping current fonts." >&2; return 2; }
    export NIRIFLOW_FONTS=$profile NIRIFLOW_LIGATURES=${ligatures:-$features}
    [[ $NIRIFLOW_LIGATURES == on || $NIRIFLOW_LIGATURES == off ]]
}

install_fonts() {
    [[ $NIRIFLOW_FONTS != keep ]] || return 0
    local fonttools=
    if [[ ${NIRI_DMS_TERMINALS:-kitty} != ghostty ]] &&
        ! python3 -IB -c 'from fontTools import subset' 2>/dev/null; then
        case "$ID" in
            arch|cachyos|endeavouros) fonttools=python-fonttools ;;
            fedora|ubuntu|debian) fonttools=python3-fonttools ;;
        esac
    fi
    if type -P python3 >/dev/null && type -P fc-list >/dev/null && type -P curl >/dev/null &&
        python3 -B -c 'from modules.fonts.config import ready; raise SystemExit(not ready())'; then
        if [[ -n $fonttools ]]; then
            install_selected "$fonttools"
            return
        fi
        install_text '字体依赖已满足，跳过系统软件包安装。' \
            "Font dependencies already installed."
        return 0
    fi
    local -a packages=()
    case "$ID" in
        arch|cachyos|endeavouros)
            packages=(fontconfig noto-fonts noto-fonts-cjk noto-fonts-emoji ttf-nerd-fonts-symbols)
            case "$NIRIFLOW_FONTS" in
                modern) packages+=(inter-font ttf-jetbrains-mono) ;;
                gnome) packages+=(adwaita-fonts) ;;
                cjk) packages+=(ttf-sarasa-gothic) ;;
            esac ;;
        fedora)
            packages=(fontconfig google-noto-sans-cjk-fonts google-noto-color-emoji-fonts)
            case "$NIRIFLOW_FONTS" in
                modern) packages+=(rsms-inter-fonts jetbrains-mono-fonts) ;;
                gnome) packages+=(adwaita-sans-fonts adwaita-mono-fonts) ;;
                noto) packages+=(google-noto-sans-fonts google-noto-sans-mono-fonts) ;;
                cjk) packages+=(7zip) ;;
            esac ;;
        debian|ubuntu)
            packages=(fontconfig fonts-noto-cjk fonts-noto-color-emoji)
            case "$NIRIFLOW_FONTS" in
                modern) packages+=(fonts-inter fonts-jetbrains-mono) ;;
                gnome) packages+=(fonts-adwaita) ;;
                noto) packages+=(fonts-noto-core fonts-noto-mono) ;;
                cjk) packages+=(7zip) ;;
            esac ;;
        *) install_text "请先准备字体依赖，当前系统 $ID 不支持自动安装。" \
            "Install font dependencies manually on $ID." >&2; return 1 ;;
    esac
    if ! type -P curl >/dev/null; then packages+=(curl); fi
    if ! type -P python3 >/dev/null; then packages+=(python3); fi
    if [[ -n $fonttools ]]; then packages+=("$fonttools"); fi
    install_selected "${packages[@]}"
}
