# shellcheck shell=bash
# Only a new interactive installation suggests changing the terminal programs.
select_shell() {
    local mode=$1 shell=$2 prompt=$3 answer default=keep
    if [[ -z $mode && ! -e $HOME/.config/niri/config.kdl &&
          ! -e $HOME/.config/kitty/kitty.conf && ! -e $HOME/.config/ghostty/config &&
          ! -e $HOME/.config/ghostty/config.ghostty && ! -e $HOME/.config/starship.toml &&
          ! -e $HOME/.config/fish/config.fish && ! -e $HOME/.zshrc ]]; then
        default=fish
    fi
    if [[ -t 0 && ( -z $mode || $mode == --shell-only || $mode == --terminal-only ) ]]; then
        if [[ -z $shell ]]; then
            echo '终端交互 Shell（不改登录 Shell 和 SSH）'
            while true; do
                read -r -p "1 保留  2 Fish（推荐）  3 Bash  4 Zsh  [默认 $default] " answer || return 2
                case "$answer" in
                    1) shell=keep ;; 2) shell=fish ;; 3) shell=bash ;; 4) shell=zsh ;;
                    '') shell=$default ;; *) continue ;;
                esac
                break
            done
        fi
        if [[ -z $prompt ]]; then
            if [[ $default == fish && $shell != keep ]]; then default=starship; else default=keep; fi
            while true; do
                read -r -p "提示符：1 保留  2 Starship（DMS 动态配色）  [默认 $default] " answer || return 2
                case "$answer" in
                    1) prompt=keep ;; 2) prompt=starship ;; '') prompt=$default ;; *) continue ;;
                esac
                break
            done
        fi
    fi
    export NIRIFLOW_SHELL=${shell:-keep} NIRIFLOW_PROMPT=${prompt:-keep}
}

install_shell_packages() {
    local missing=()
    if [[ $NIRIFLOW_SHELL != keep ]] && ! type -P "$NIRIFLOW_SHELL" >/dev/null; then
        missing+=("$NIRIFLOW_SHELL")
    fi
    if [[ $NIRIFLOW_PROMPT == starship ]] && ! type -P starship >/dev/null; then
        if ! type -P curl >/dev/null; then missing+=(curl); fi
    fi
    if (( ${#missing[@]} )); then install_selected "${missing[@]}"; fi
}
