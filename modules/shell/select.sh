# shellcheck shell=bash
. ./core/console.sh
# Only a new interactive installation suggests changing the terminal programs.
select_shell() {
    local mode=$1 shell=$2 prompt=$3 style=${4:-} answer default=keep
    local effects=${5:-} motion=auto record=$HOME/.local/lib/niriflow/shell/effects/mode
    if [[ -f $record && ! -L $record ]]; then
        case "$(<"$record")" in full) motion=full ;; off) motion=off ;; esac
    fi
    local saved=capsule file=$HOME/.local/lib/niriflow/shell/starship.toml header
    if [[ -f $file && ! -L $file ]] && read -r header < "$file"; then
        case "$header" in
            '# NiriFlow style powerline') saved=powerline ;;
            '# NiriFlow style line') saved=line ;;
        esac
    fi
    if [[ -z $mode && ! -e $HOME/.config/niri/config.kdl &&
          ! -e $HOME/.config/kitty/kitty.conf && ! -e $HOME/.config/ghostty/config &&
          ! -e $HOME/.config/ghostty/config.ghostty && ! -e $HOME/.config/starship.toml &&
          ! -e $HOME/.config/fish/config.fish && ! -e $HOME/.zshrc ]]; then
        default=fish
    fi
    if [[ -t 0 && ( -z $mode || $mode == --shell-only || $mode == --terminal-only ) ]]; then
        if [[ -z $shell ]]; then
            install_text '终端交互 Shell（不改登录 Shell 和 SSH）' \
                "Interactive shell for terminals (login shell and SSH unchanged)"
            while true; do
                read -r -p "$(install_options inline "$default" \
                    keep '1 保留' '1 Keep' \
                    fish '2 Fish（推荐）' '2 Fish (recommended)' \
                    bash '3 Bash' '3 Bash' \
                    zsh '4 Zsh' '4 Zsh')" answer || return 2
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
                read -r -p "$(install_text '提示符：' 'Prompt: ')$(install_options inline "$default" \
                    keep '1 保留' '1 Keep' \
                    starship '2 Starship（DMS 动态配色）' '2 Starship (DMS colors)')" answer || return 2
                case "$answer" in
                    1) prompt=keep ;; 2) prompt=starship ;; '') prompt=$default ;; *) continue ;;
                esac
                break
            done
        fi
        if [[ $prompt == starship && -z $style ]]; then
            while true; do
                read -r -p "$(install_text 'Starship 样式：' 'Starship: ')$(install_options inline "$saved" \
                    capsule 'A 圆角胶囊' 'A Capsule' \
                    powerline 'B 渐变色带' 'B Powerline' \
                    line 'C 极简双行' 'C Minimal two lines')" answer || return 2
                case "${answer,,}" in
                    a|1|capsule) style=capsule ;; b|2|powerline) style=powerline ;;
                    c|3|line) style=line ;; '') style=$saved ;; *) continue ;;
                esac
                break
            done
        fi
        if [[ $prompt == starship && -z $effects && -z $3 ]]; then
            install_text 'Starship 大图标与动效。Ghostty 持续重绘会增加耗电。' \
                "Large icons and effects. Ghostty animation can increase power use."
            while true; do
                read -r -p "$(install_text '动效：' 'Effects: ')$(install_options inline "$motion" \
                    auto '1 仅 Kitty 动效' '1 Kitty only' \
                    full '2 两者都开' '2 Both' \
                    off '3 只放大图标' '3 Larger icons only')" answer || return 2
                case "$answer" in
                    1|auto) effects=auto ;; 2|full) effects=full ;; 3|off) effects=off ;;
                    '') effects=$motion ;; *) continue ;;
                esac
                break
            done
        fi
    fi
    export NIRIFLOW_PROMPT_EFFECTS=${effects:-$motion}
    export NIRIFLOW_PROMPT_STYLE=${style:-$saved}
    export NIRIFLOW_SHELL=${shell:-keep} NIRIFLOW_PROMPT=${prompt:-keep}
}

install_shell_packages() {
    local missing=()
    if [[ $NIRIFLOW_SHELL != keep ]] && ! type -P "$NIRIFLOW_SHELL" >/dev/null; then
        missing+=("$NIRIFLOW_SHELL")
    fi
    if [[ $NIRIFLOW_PROMPT == starship ]]; then
        if ! type -P curl >/dev/null && [[ ${NIRIFLOW_DOWNLOADS_OFFLINE:-0} != 1 ]]; then
            missing+=(curl)
        fi
        if [[ $NIRIFLOW_PROMPT_EFFECTS != off && ${NIRI_DMS_TERMINALS:-} != ghostty &&
              ${ID:-} =~ ^(arch|cachyos|endeavouros)$ && ! -x $HOME/.local/lib/niriflow/prompt-fx/bin/slangc ]] &&
           ! type -P slangc >/dev/null && pacman -Si shader-slang >/dev/null 2>&1; then
            missing+=(shader-slang)
        fi
    fi
    if (( ${#missing[@]} )); then install_selected "${missing[@]}"; fi
}
