# Fish runs -C after config.fish, keeping the user's aliases and completions.
set -g __nf_root "$HOME/.local/lib/niriflow/shell"
set -g __nf_bin "$__nf_root/starship"
if not test -x "$__nf_bin"
    set -g __nf_bin (command -s starship)
    test -n "$__nf_bin"; or return
else if not contains -- "$__nf_root" $PATH
    set -gx PATH "$__nf_root" $PATH
end
set -gx STARSHIP_CONFIG "$HOME/.cache/niriflow/shell/starship.toml"
function __nf_colors --on-event fish_prompt
    if not test -s "$STARSHIP_CONFIG"; or test "$__nf_root/starship.toml" -nt "$STARSHIP_CONFIG"; \
        or test "$HOME/.local/state/dms/dms-colors.json" -nt "$STARSHIP_CONFIG"; \
        or test "$HOME/.cache/dms/dms-colors.json" -nt "$STARSHIP_CONFIG"; \
        or test "$HOME/.local/state/dms/session.json" -nt "$STARSHIP_CONFIG"; \
        or test "$HOME/.config/dms/settings.json" -nt "$STARSHIP_CONFIG"
        python3 -IB "$__nf_root/colors.py"
    end
end
__nf_colors
test -s "$STARSHIP_CONFIG"; or return
# Pure's prompt event inserts its own line break. Disable it only in this Fish.
functions -e _pure_prompt_new_line
"$__nf_bin" init fish | source
