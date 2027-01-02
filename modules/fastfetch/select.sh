# shellcheck shell=bash
. ./core/console.sh
select_fastfetch() {
    local mode=$1 choice=$2 ip=$3 answer default=keep
    if [[ -z $mode && ! -e $HOME/.config/niri/config.kdl && ! -e $HOME/.config/fastfetch ]]; then
        default=always
    elif [[ $mode == --fastfetch-only ]]; then
        default=always
    fi
    if [[ -z $choice && -t 0 && ( -z $mode || $mode == --fastfetch-only || $mode == --terminal-only ) ]]; then
        while true; do
            read -r -p "$(install_text 'Fastfetch：' 'Fastfetch: ')$(install_options inline "$default" \
                always '1 每个终端' '1 Every terminal' \
                once '2 每次登录首次' '2 Once per login' \
                manual '3 只手动' '3 Manual' \
                keep '4 保持现状' '4 Keep')" answer || return 2
            case "$answer" in
                1) choice=always ;; 2) choice=once ;; 3) choice=manual ;;
                4) choice=keep ;; '') choice=$default ;; *) continue ;;
            esac
            break
        done
    fi
    if [[ -z $choice && ( -z $mode || $mode == --fastfetch-only ) ]]; then choice=$default; fi
    if [[ -n $ip && ${choice:-keep} == keep ]]; then
        install_text '请同时指定 --fastfetch always|once|manual。' \
            "Also specify --fastfetch always|once|manual." >&2
        return 2
    fi
    export NIRIFLOW_FASTFETCH=${choice:-keep} NIRIFLOW_FASTFETCH_IP=${ip:-keep}
}

install_fastfetch() {
    if [[ $NIRIFLOW_FASTFETCH != keep ]] && ! type -P fastfetch >/dev/null; then
        install_selected fastfetch
    fi
}
