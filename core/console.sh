# shellcheck shell=bash
# Resolve once in install.sh, before Python or any optional packages are available.
install_language() {
    local device
    case "${NIRIFLOW_INSTALL_LANG:-auto}" in
        auto)
            NIRIFLOW_INSTALL_LANG=zh
            if [[ -t 0 ]]; then
                device=$(tty 2>/dev/null || :)
                if [[ $device =~ ^/dev/tty[0-9]+$ || $device == /dev/console || ${TERM:-} == linux ]]; then
                    NIRIFLOW_INSTALL_LANG=en
                fi
            fi ;;
        en|zh) ;;
        *) echo 'NIRIFLOW_INSTALL_LANG must be auto, en or zh.' >&2; return 2 ;;
    esac
    export NIRIFLOW_INSTALL_LANG
    # Also request English prompts from sudo and the package manager for this run.
    if [[ $NIRIFLOW_INSTALL_LANG == en ]]; then
        export LC_ALL=C.UTF-8 LANGUAGE=C
    fi
}

install_text() {
    if [[ ${NIRIFLOW_INSTALL_LANG:-zh} == en ]]; then
        printf '%s\n' "$2"
    else
        printf '%s\n' "$1"
    fi
}
