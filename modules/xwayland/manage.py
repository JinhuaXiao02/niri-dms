"""Install the user-level X11 decoration backend without stopping X11 clients."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from core import backup, resources
from core.installer import check_home

BASE, RULE = backup.XWAYLAND
NIRI = ".config/niri/config.kdl"
HOME = backup.HOME
INCLUDE = 'include optional=true "niriflow-xwayland.kdl"'
PREVIOUS = 'xwayland-satellite {\n    path "/usr/local/bin/xwayland-satellite"\n}'
OLD_NOTE = "// Use the patched xwayland-satellite with a dark X11 titlebar matching the theme.\n"
HEADER = "// Managed by NiriFlow XWayland\n"
ACTIVE = HEADER + 'xwayland-satellite {\n    path "~/' + BASE + '/launch"\n}\n'
FILES = ("launch", "xwayland-satellite", "installation.json", "disabled")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def revision():
    files = [sha(HERE / name) for name in ("build.sh", "theme.rs", "titlebar.patch", "launch")]
    return files + [resources.fingerprint("xwayland-satellite")]


def check_paths():
    for name in (BASE, RULE, NIRI):
        p = HOME / name
        if p.is_symlink() or not p.parent.resolve().is_relative_to(HOME):
            raise ValueError(f"目标路径异常，已保留 {p}")
    base = HOME / BASE
    if base.exists() and (not (base / "installation.json").is_file() or
                          any(p.name not in FILES or p.is_symlink() or not p.is_file()
                              for p in base.iterdir())):
        raise ValueError(f"非项目管理的目录，未替换 {base}")
    rule = HOME / RULE
    if rule.exists() and rule.read_text() not in (ACTIVE, HEADER, HEADER + PREVIOUS + "\n"):
        raise ValueError(f"发现个人窗口规则，未覆盖 {rule}")


def cached():
    base = HOME / BASE
    if not (base / "installation.json").exists():
        return False
    meta = backup.read(base / "installation.json")
    return (meta["sources"] == revision() and
            all(os.access(base / name, os.X_OK) and sha(base / name) == meta[name]
                for name in ("launch", "xwayland-satellite")))


def configure(text):
    # Migrate only the known previous local override, never arbitrary user blocks.
    text = text.replace(OLD_NOTE + PREVIOUS, PREVIOUS)
    if PREVIOUS in text:
        text = text.replace(PREVIOUS, INCLUDE, 1)
    if re.search(r"(?m)^\s*xwayland-satellite\b", text):
        raise ValueError("发现自定义 XWayland 配置，未自动覆盖")
    if INCLUDE not in text.splitlines():
        text = text.rstrip() + "\n\n" + INCLUDE + "\n"
    return text


def stage_files(stage, binary=None, rollback=False):
    check_paths()
    base = HOME / BASE
    dest = stage / BASE
    rule = stage / RULE
    rule.parent.mkdir(parents=True, exist_ok=True)
    dest.mkdir(parents=True)
    previous = False
    if (base / "installation.json").exists():
        previous = backup.read(base / "installation.json")["previous"]
    if (HOME / NIRI).exists() and PREVIOUS in (HOME / NIRI).read_text():
        previous = True
    if rollback:
        if not base.exists():
            raise ValueError("未安装 NiriFlow XWayland 模块")
        shutil.copytree(base, dest, dirs_exist_ok=True)
        (dest / "disabled").touch()
        old = PREVIOUS + "\n" if previous and Path("/usr/local/bin/xwayland-satellite").is_file() else ""
        rule.write_text(HEADER + old)
        return
    if binary is None and not cached():
        raise ValueError("本地程序与构建记录不匹配，请重新构建")
    binary = binary or base / "xwayland-satellite"
    metadata = {"previous": previous, "sources": revision()}
    for name, source in (("xwayland-satellite", binary), ("launch", HERE / "launch")):
        shutil.copyfile(source, dest / name)
        (dest / name).chmod(0o700)
        metadata[name] = sha(dest / name)
    subprocess.run([dest / "xwayland-satellite", ":0", "--test-listenfd-support"], check=True, timeout=6)
    backup.write(dest / "installation.json", metadata)
    rule.write_text(ACTIVE)


def main():
    check_home()
    check_paths()
    action, *args = sys.argv[1:]
    if action == "cached":
        return 0 if cached() else 1
    config = HOME / NIRI
    before = config.read_text()
    updated = configure(before)
    if action == "preflight":
        return 0
    if action not in ("enable", "rollback"):
        raise ValueError("无效操作")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        stage_files(stage, Path(args[0]) if args else None, action == "rollback")
        (stage / NIRI).write_text(updated)
        (stage / NIRI).with_name("dms").symlink_to(config.with_name("dms"))
        subprocess.run(["niri", "validate", "-c", stage / NIRI], check=True)
        if config.read_text() != before:
            raise ValueError("Niri 配置已变化，请重新运行")
        if (action == "enable" and before == updated and cached() and
                not (HOME / BASE / "disabled").exists() and
                (HOME / RULE).is_file() and (HOME / RULE).read_text() == ACTIVE):
            print("XWayland 模块已是当前版本。")
            return 0
        backup.deploy(stage, backup.XWAYLAND + (NIRI,), "XWayland 标题栏切换前")
    print("已回退 XWayland 标题栏。" if action == "rollback" else "已安装 XWayland 动态标题栏。")
    print("保留正在运行的 X11 应用，下次登录时生效。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"XWayland 配置未完成，{exc}")
