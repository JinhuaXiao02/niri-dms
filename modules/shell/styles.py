"""Build a single Starship file at installation time, without per-prompt scripts."""
import re
from core.i18n import tr

# Keep each optional tool's delimiters inside its module. They disappear with it.
TOOLS = {"python": " ($version)( · $virtualenv)", "conda": "󱔎 $environment",
         "nodejs": " $version", "rust": " $version"}
PLAIN = {
    "": "Arch", "": "Fedora", "": "Ubuntu", "": "Debian", "": "Linux",
    "  ": "", "": "ro", "󰒋 ": "ssh:", " ": "git:", "": "py", "󱔎": "conda",
    "": "node", "": "rust", "󱎫 ": "", "  ": "", "": " ", "": " ", "": "▸",
}


def formats(style):
    head = "$hostname$os$directory"
    git = "$git_branch$git_status"
    tools = "$python$conda$nodejs$rust"
    tail = "$fill$cmd_duration$time$line_break"
    clock = "[   $time](faint)"
    if style == "capsule":
        parts = dict(
            prompt=head + "(" + git + "[](gitbg))" + tools + tail + "[ ╰─](line)$character",
            os="[](accent)[ $symbol ](bold fg:ink bg:accent)[](accent)",
            directory=" [](pathbg)[  $path$read_only](fg:paper bg:pathbg)[](pathbg)",
            git=" [](gitbg)[ $branch](bold fg:branch bg:gitbg)",
            status="([ $all_status$ahead_behind](fg:branch bg:gitbg))",
            time=clock,
        )
        tool = " [](envbg)[{}](fg:mint bg:envbg)[](envbg)"
    elif style == "powerline":
        parts = dict(
            prompt=head + git + tools + "[](fg:prev_bg)" + tail + "[ ❯](mid)$character",
            os="[](accent)[ $symbol ](bold fg:ink bg:accent)",
            directory="[](fg:accent bg:mid)[   $path$read_only ](bold fg:paper bg:mid)",
            git="[](fg:prev_bg bg:branch)[  $branch ](bold fg:ink bg:branch)",
            status="([$all_status$ahead_behind ](fg:ink bg:branch))",
            time="[](cool)[  $time](fg:detail bg:cool)[](cool)",
        )
        tool = "[](fg:prev_bg bg:mint)[ {} ](fg:ink bg:mint)"
    elif style == "line":
        parts = dict(
            prompt="[╭─](line) " + head + git + tools + "$fill$cmd_duration$line_break[╰─](line)$character",
            os="[$symbol](accent) ",
            directory="[$path$read_only](bold accent)",
            git=" [·](faint) [ $branch](branch)",
            status="([ $all_status$ahead_behind](branch))",
            time=clock,
        )
        tool = " [·](faint) [{}](mint)"
    else:
        raise ValueError(tr("Unknown Starship style"))
    parts.update({key: tool.format(value) for key, value in TOOLS.items()})
    return parts


def build(template, style, icons):
    parts = formats(style)
    text = re.sub(r"@([a-z]+)@", lambda m: parts[m[1]], template)
    if icons:
        for symbol in ("", "", "󱔎", "", ""):
            text = text.replace(symbol + " ", symbol + "  ")
    else:
        text = text.replace('CachyOS = ""', 'CachyOS = "CachyOS"')
        for symbol, fallback in PLAIN.items():
            text = text.replace(symbol, fallback)
    return f"# NiriFlow style {style}\n" + text
