# shellcheck shell=bash
# Sourced by the terminal-only Bash and Zsh entry points.
__nf_root="$HOME/.local/lib/niriflow/shell"
__nf_bin="$__nf_root/starship"
if [[ ! -x $__nf_bin ]]; then
    __nf_bin=$(command -v starship) || return
elif [[ :$PATH: != *":$__nf_root:"* ]]; then
    export PATH="$__nf_root:$PATH"
fi
export STARSHIP_CONFIG="$HOME/.cache/niriflow/shell/starship.toml"
__nf_colors() {
    if [[ ! -s $STARSHIP_CONFIG ||
        $HOME/.local/state/dms/dms-colors.json -nt $STARSHIP_CONFIG ||
        $HOME/.cache/dms/dms-colors.json -nt $STARSHIP_CONFIG ||
        $HOME/.local/state/dms/session.json -nt $STARSHIP_CONFIG ||
        $HOME/.config/dms/settings.json -nt $STARSHIP_CONFIG ||
        $__nf_root/starship.toml -nt $STARSHIP_CONFIG ]]; then
        python3 -IB "$__nf_root/colors.py"
    fi
}
__nf_colors
[[ -s $STARSHIP_CONFIG ]] || return
if [[ -n ${ZSH_VERSION:-} ]]; then
    eval "$("$__nf_bin" init zsh)"
    add-zsh-hook precmd __nf_colors
else
    # Starship captures the exit code before calling the user hook.
    __nf_previous=${starship_precmd_user_func:-}
    __nf_precmd() {
        __nf_colors
        if [[ -n $__nf_previous ]]; then "$__nf_previous"; fi
    }
    # shellcheck disable=SC2034
    starship_precmd_user_func=__nf_precmd
    eval "$("$__nf_bin" init bash)"
fi
