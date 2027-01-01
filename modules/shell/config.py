"""Stage terminal-local shell choices without touching login or user startup files."""
import os
from pathlib import Path
import pwd
import re
import shlex
import shutil
import subprocess
import tarfile

from core import resources
from modules.shell import effects, styles
from modules.fastfetch import config as fetch
from modules.fonts import config as fonts
from modules.terminals import config as terminals

LIB = ".local/lib/niriflow/shell"
FILES = ("bashrc", "init.sh", "init.fish", "zshenv", "zshrc")
STYLE_FILES = (LIB + "/colors.py", LIB + "/starship.toml")
BEGIN = "# >>> NiriFlow shell >>>"
END = "# <<< NiriFlow shell <<<"
SHELLS = ("fish", "bash", "zsh")


def variants():
    for kitty in ((), (terminals.KITTY[1],)):
        for ghostty in ((), *((name,) for name in terminals.MAINS)):
            if kitty or ghostty:
                yield kitty + ghostty


def managed_starship(dst):
    existing = shutil.which("starship")
    if existing and Path(existing).parent != Path.home() / LIB:
        subprocess.run([existing, "--version"], check=True, stdout=subprocess.DEVNULL, timeout=5)
        print("复用现有 Starship。")
        return
    key = "starship-" + os.uname().machine
    archive = resources.fetch(key)
    try:
        with tarfile.open(archive, "r:gz") as tar:
            member = tar.getmember("starship")
            if not member.isfile() or not 0 < member.size <= 64 << 20:
                raise ValueError("Starship 文件异常")
            with tar.extractfile(member) as stream, dst.open("xb") as output:
                shutil.copyfileobj(stream, output)
    except (tarfile.TarError, EOFError, KeyError) as exc:
        raise ValueError("Starship 归档不可用") from exc
    dst.chmod(0o700)
    subprocess.run([dst, "--version"], check=True, stdout=subprocess.DEVNULL)


def stage_style(root, home, stage, *, installed=False, meslo=False):
    previous = home / LIB
    if installed and (previous.is_symlink() or not previous.resolve().is_relative_to(home)
                      or not (previous / ".managed").is_file()
                      or any((home / f).is_symlink() for f in STYLE_FILES)):
        raise ValueError("请检查现有的 NiriFlow Starship 目录")
    icons = meslo or bool(fonts.icon_family(home, stage))
    if not icons and shutil.which("fc-list"):
        # The first monospace fallback can be a CJK font even with Nerd Fonts installed.
        font = subprocess.run(["fc-list", ":charset=f303", "-f", "%{family}\\n"],
                              text=True, capture_output=True, timeout=5)
        icons = "Nerd" in font.stdout
    style = os.getenv("NIRIFLOW_PROMPT_STYLE", "capsule")
    source = root / "modules/shell"
    target = stage / LIB
    target.mkdir(parents=True, exist_ok=True)
    text = styles.build((source / "starship.toml").read_text(), style, icons)
    shutil.copyfile(source / "colors.py", target / "colors.py")
    (target / "starship.toml").write_text(text)
    print("Starship", style, "·", "Nerd Font" if icons else "文字图标")


def stage_runtime(root, home, stage):
    previous = home / LIB
    if (previous.is_symlink() or not previous.parent.resolve().is_relative_to(home)
            or (previous.exists() and not (previous / ".managed").is_file())):
        raise ValueError(f"保留现有的非项目目录 {previous}")
    target = stage / LIB
    target.mkdir(parents=True)
    for name in FILES:
        dest = "." + name if name in ("zshenv", "zshrc") else name
        shutil.copyfile(root / "modules/shell" / name, target / dest)
    mapped = fonts.icon_family(home, stage)
    extra = () if mapped else effects.stage_font(home, stage)
    meslo = not mapped and (bool(extra) or effects.has_family())
    stage_style(root, home, stage, meslo=meslo)
    effects.stage_profiles(root / "modules/shell", target, meslo, os.getenv("NIRIFLOW_PROMPT_EFFECTS", "auto"))
    managed_starship(target / "starship")
    (target / ".managed").touch()
    return extra


def strip_block(text):
    if BEGIN not in text and END not in text:
        return text
    hook = "|".join(map(re.escape, effects.HOOKS.values()))
    pattern = rf"(?m)^{BEGIN}\n(?:env (?:= )?ZDOTDIR=[^\n]+\n)?(?:shell |command = )[^\n]+\n(?:(?:{hook})\n)?{END}\n?"
    if text.count(BEGIN) != 1 or text.count(END) != 1 or not re.search(pattern, text):
        raise ValueError("终端的 NiriFlow Shell 配置块异常，请先检查")
    return re.sub(pattern, "", text)


def command(shell, starship, home, kitty, greeting=False):
    program = shutil.which(shell) if shell in SHELLS else None
    if not program or not os.path.isabs(program):
        raise ValueError(f"请先安装 {shell}，或选择保留当前 Shell")
    args, env = [program], ""
    if starship or greeting:
        startup = (fetch.LIB + ("/starship" if starship else "")) if greeting else LIB
        if shell == "fish":
            # Ghostty direct: takes one argument per word. Fish reads the file on stdin.
            if starship:
                args += ["-C", "source<~/.local/lib/niriflow/shell/init.fish"]
            if greeting:
                args += ["-C", "source<~/.local/lib/niriflow/fastfetch/init.fish"]
        elif shell == "bash":
            args += ["--rcfile", str(home / startup / "bashrc")]
        else:
            env = ("env " if kitty else "env = ") + f"ZDOTDIR={home / startup}\n"
    cmd = shlex.join(args)
    if any(c in cmd + str(home) for c in "\r\n$"):
        raise ValueError("Shell 路径包含不支持的字符")
    if kitty:
        return env + "shell " + cmd
    # Ghostty direct: does not parse quoted arguments or spaces in paths.
    if any(re.search(r"\s|['\"\\]", arg) for arg in args):
        return env + "command = shell:exec " + cmd
    return env + "command = direct:" + " ".join(args)


def prepare(root, home, stage, apps, *, standalone=False):
    choice = os.getenv("NIRIFLOW_SHELL", "keep")
    prompt = os.getenv("NIRIFLOW_PROMPT", "keep")
    rollback = choice == "rollback" and standalone
    mode = os.getenv("NIRIFLOW_FASTFETCH", "keep")
    if choice == prompt == mode == "keep":
        return ()
    starship = prompt == "starship"
    main = next((name for name in terminals.MAINS if (home / name).exists()), terminals.MAINS[0])
    mains = {"kitty": terminals.KITTY[1], "ghostty": main}
    targets = ()
    for app in apps:
        name = mains[app]
        path, target = home / name, stage / name
        if path.is_symlink() or path.parent.is_symlink() or not path.parent.resolve().is_relative_to(home):
            raise ValueError(f"请检查终端配置链接 {path}")
        source = path if standalone else target
        text = source.read_text() if source.exists() else ""
        clean = strip_block(text)
        if rollback:
            if clean == text:
                continue
        else:
            shell = choice
            if shell == "keep":
                # Never replace a custom command with a guessed login shell.
                key = r"shell\s+" if app == "kitty" else r"command\s*=\s*"
                shell = Path(pwd.getpwuid(os.getuid()).pw_shell).name
                lines = re.findall(r"(?m)^[ \t]*" + key + r"(.+)$", text)
                if lines:
                    args = shlex.split(lines[-1].removeprefix("direct:").removeprefix("shell:exec "))
                    if not args or (len(args) > 1 and clean == text) or Path(args[0]).name not in SHELLS:
                        raise ValueError(f"{path} 已指定程序，请明确选择 --shell fish、bash 或 zsh")
                    shell = Path(args[0]).name
            managed = text.partition(BEGIN)[2].partition(END)[0]
            greeting = mode != "keep" or fetch.LIB + "/" in managed
            previous_prompt = LIB + "/" in managed or fetch.LIB + "/starship" in managed
            use_prompt = previous_prompt if choice == prompt == "keep" else starship
            line = command(shell, use_prompt, home, app == "kitty", greeting)
            if starship:
                clean = effects.without_trial(clean, path.parent, app)
            if starship or (use_prompt and effects.HOOKS[app] in managed.splitlines()):
                line += "\n" + effects.HOOKS[app]
            if clean and not clean.endswith("\n"):
                clean += "\n"
            clean += f"{BEGIN}\n{line}\n{END}\n"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(clean)
        if standalone:
            targets += (name,)
    if starship:
        extra = stage_runtime(root, home, stage)
        targets = extra + (LIB,) + targets
    if mode != "keep":
        fetch.prepare(root, home, stage, mode, os.getenv("NIRIFLOW_FASTFETCH_IP", "keep"))
        targets = (fetch.LIB,) + targets
    return targets
