# Loaded with fish -C after the user's config, before the first greeting.
status is-interactive; or return
function fastfetch
    if test (count $argv) -gt 0; and contains -- "$argv[1]" --layout --show-ip
        python3 -IB "$HOME/.local/lib/niriflow/fastfetch/show.py" $argv
    else if test (count $argv) -gt 0
        command fastfetch $argv
    else
        python3 -IB "$HOME/.local/lib/niriflow/fastfetch/show.py"
    end
end
# Replace the vendor greeting for this terminal only (CachyOS already calls fastfetch).
function fish_greeting
    python3 -IB "$HOME/.local/lib/niriflow/fastfetch/show.py" --greeting
end
