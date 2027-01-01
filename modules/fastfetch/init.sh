# shellcheck shell=bash
# This file is sourced only in terminals configured by NiriFlow.
[[ $- == *i* ]] || return
function fastfetch {
    if [[ ${1:-} == --layout || ${1:-} == --show-ip ]]; then
        python3 -IB "$HOME/.local/lib/niriflow/fastfetch/show.py" "$@"
    elif (( $# )); then
        command fastfetch "$@"
    else
        python3 -IB "$HOME/.local/lib/niriflow/fastfetch/show.py"
    fi
}
python3 -IB "$HOME/.local/lib/niriflow/fastfetch/show.py" --greeting
