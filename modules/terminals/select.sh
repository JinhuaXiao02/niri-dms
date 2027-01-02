# shellcheck shell=bash
. ./core/console.sh
# Keep the parser independent of package managers and Python (minimal installs).
select_terminals() {
    local mode=$1 choice=$2 preferred=$3 saved answer
    local state=$HOME/.local/state/niri-dms/terminal-selection
    if [[ -z $choice ]]; then
        if [[ -n $preferred ]]; then
            install_text '请同时指定 --terminal both。' \
                "Also specify --terminal both." >&2
            return 2
        fi
        saved=kitty
        if [[ -f $state && ! -L $state ]]; then
            saved=$(<"$state")
        elif ! command -v kitty >/dev/null && command -v ghostty >/dev/null; then
            saved=ghostty
        fi
        case "$saved" in
            kitty|ghostty|both:kitty|both:ghostty) ;;
            *) install_text '终端记录无效，请用 --terminal 重新选择。' \
                "Invalid terminal selection. Use --terminal to choose again." >&2; return 2 ;;
        esac
        if [[ -t 0 && ( -z $mode || $mode == --terminal-only ) ]]; then
            install_text $'\n选择终端（不会卸载已装软件）' \
                $'\nChoose a terminal (installed apps will be kept)'
            while true; do
                read -r -p "$(install_options list "$saved" \
                    kitty '1 Kitty' '1 Kitty' \
                    ghostty '2 Ghostty' '2 Ghostty' \
                    both:kitty '3 两者都装，默认 Kitty' '3 Both, default Kitty' \
                    both:ghostty '4 两者都装，默认 Ghostty' '4 Both, default Ghostty')" answer || return 2
                case "$answer" in
                    1) saved=kitty; break ;;
                    2) saved=ghostty; break ;;
                    3) saved=both:kitty; break ;;
                    4) saved=both:ghostty; break ;;
                    '') break ;;
                    *) install_text '请输入 1、2、3 或 4。' \
                        "Enter 1, 2, 3 or 4." >&2 ;;
                esac
            done
        fi
        choice=${saved%%:*}
        preferred=${saved##*:}
    fi
    case "$choice:$preferred" in
        kitty:|ghostty:) preferred=$choice ;;
        both:) preferred=kitty ;;
        kitty:kitty|ghostty:ghostty|both:kitty|both:ghostty) ;;
        *) install_text '请用 --terminal kitty|ghostty|both，默认终端必须在所选范围内。' \
            "Use --terminal kitty|ghostty|both. The default must be selected." >&2; return 2 ;;
    esac
    export NIRI_DMS_TERMINALS=$choice NIRI_DMS_DEFAULT=$preferred
    if [[ $choice == both ]]; then
        install_text "已选择 Kitty 和 Ghostty，默认使用 ${preferred^}。" \
            "Selected Kitty and Ghostty. Default: ${preferred^}."
    else
        install_text "已选择 ${choice^} 作为默认终端。" "Default terminal: ${choice^}."
    fi
}
