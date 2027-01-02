"""Stage the DMS plugins as one ordinary, independently updatable Git checkout."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

URL = "https://github.com/JinhuaXiao02/niriflow-plugins"
OLD_URL = "https://github.com/JinhuaXiao02/dms-plugins"
IDS = ("displayOutput", "remoteDesktop", "flowSearch", "flowUpdate")
LOCK = ".config/dms/plugins.lock.json"
DIRECTORY = ".config/dms/plugins"
# DMS 2.2 Manager.getRepoName uses the first 16 hex digits of SHA-256(repo URL).
REPO_ID = hashlib.sha256(URL.encode()).hexdigest()[:16]
OLD_ID = hashlib.sha256(OLD_URL.encode()).hexdigest()[:16]
OLD_CHECKOUT = f"{DIRECTORY}/.repos/{OLD_ID}"
CHECKOUT = f"{DIRECTORY}/.repos/{REPO_ID}"
TARGETS = (CHECKOUT, *(f"{DIRECTORY}/{name}{suffix}" for name in IDS
                        for suffix in (".meta", "")), LOCK)


CENTER_TARGETS = (f"{DIRECTORY}/flowUpdate.meta", f"{DIRECTORY}/flowUpdate")
SEARCH_TARGETS = (f"{DIRECTORY}/flowSearch.meta", f"{DIRECTORY}/flowSearch")
SETTINGS = ".config/dms/plugin_settings.json"
SEARCH_BIND = ".config/niri/dms/binds.kdl"
OLD_BIND = 'Ctrl+space hotkey-overlay-title="Open Launcher: DMS" { spawn "dms" "ipc" "call" "spotlight" "toggle"; }'


def git(*args):
    return subprocess.check_output(
        ["git", "-c", "core.hooksPath=/dev/null", *args], text=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}).strip()


def revision(lock):
    pins = lock["plugins"]
    commit = pins[IDS[0]]["commit"]
    if (lock.get("lockfileVersion") != 1 or not re.fullmatch("[0-9a-f]{40}", commit)
            or any(pins[name] != {"repo": URL, "path": name, "commit": commit} for name in IDS)):
        raise ValueError("插件来源、目录或锁定版本不一致")
    return commit


def verify_manifest(folder, version):
    manifest = json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("id") != folder.name:
        raise ValueError(f"{folder.name} 插件 ID 不匹配")
    if version is not None:
        requirement = manifest.get("requires_dms", "")
        constraint = re.fullmatch(r">=\s*(\d+)\.(\d+)\.(\d+)", requirement)
        if not constraint or version < tuple(map(int, constraint.groups())):
            raise ValueError(f"{folder.name} 要求 DMS {requirement}")

    entries = {key: manifest[key] for key in ("component", "settings")}
    if "startupCheck" in manifest:
        entries["startupCheck"] = manifest["startupCheck"]
    components = manifest.get("components", {})
    if not isinstance(components, dict):
        raise ValueError(f"{folder.name} 的 components 应是 JSON 对象")
    for surface, path in components.items():
        entries[f"components.{surface}"] = path
    for key, path in entries.items():
        entry = (folder / path).resolve()
        if not entry.is_relative_to(folder.resolve()) or not entry.is_file():
            raise ValueError(f"{folder.name} 缺少入口 {key}")


def verify(root, version=None):
    lock = json.loads((root / LOCK).read_text(encoding="utf-8"))
    if not isinstance(lock, dict):
        raise ValueError(f"{root / LOCK} 应是 JSON 对象")
    if any(name not in lock["plugins"] or not lock["plugins"][name].get("path") for name in IDS):
        raise ValueError("请先运行 ./install.sh --plugins-only 迁移旧版插件")
    commit = revision(lock)
    repo = root / CHECKOUT
    if (not (repo / ".git").is_dir() or git("-C", repo, "rev-parse", "HEAD") != commit
            or git("-C", repo, "config", "--get", "remote.origin.url") != URL):
        raise ValueError("插件仓库与锁文件不匹配，请运行 ./install.sh --plugins-only")
    for name in IDS:
        link = root / DIRECTORY / name
        folder = repo / name
        if not link.is_symlink() or link.resolve() != folder.resolve() or folder.is_symlink():
            raise ValueError(f"{name} 插件目录指向错误")
        meta = dict(line.split("=", 1) for line in link.with_suffix(".meta").read_text().splitlines())
        if meta != {"repo": URL, "path": name, "repodir": REPO_ID}:
            raise ValueError(f"{name} 更新来源不匹配")
        verify_manifest(folder, version)
    compile((repo / "remoteDesktop/rdp.py").read_bytes(), "rdp.py", "exec")
    guard = repo / "remoteDesktop/privacy.py"
    if guard.is_file():
        compile(guard.read_bytes(), "privacy.py", "exec")
    helpers = ("search.py", "documents.py", "quick.py", "palette.py", "launcher.py", "rates.py", "binding.py")
    # The bridge is present from 1.3. Keep doctor usable on earlier installed versions.
    if (repo / "flowSearch/Bridge.qml").is_file():
        helpers += ("appearance.py", "dms_bridge.py")
    if "import emojis" in (repo / "flowSearch/launcher.py").read_text(encoding="utf-8"):
        helpers += ("emojis.py", "emoji_picker.py")
    for name in helpers:
        compile((repo / "flowSearch" / name).read_bytes(), name, "exec")
    return commit


def dirty(repo):
    # Older remoteDesktop releases wrote a bytecode cache when polled by DMS.
    # Ignore only untracked interpreter output, never tracked or edited sources.
    rows = git("-C", repo, "status", "--porcelain", "--untracked-files=all")
    return any(not re.fullmatch(r"\?\? remoteDesktop/__pycache__/(privacy|rdp)\.cpython-\d+\.pyc", row)
               for row in rows.splitlines())


def stage_plugins(root, home, stage):
    lock = json.loads((root / LOCK).read_text(encoding="utf-8"))
    commit = revision(lock)
    if set(lock["plugins"]) != set(IDS):
        raise ValueError("项目锁文件包含未知插件")
    live = home / LOCK
    merged = json.loads(live.read_text(encoding="utf-8")) if live.exists() else {"lockfileVersion": 1}
    if merged.get("lockfileVersion", 1) != 1 or merged.get("app"):
        raise ValueError("无法合并此版本的 DMS 锁文件")
    merged["lockfileVersion"] = 1
    plugins = merged.setdefault("plugins", {})
    for name, pin in plugins.items():
        if name not in IDS and pin.get("repo") == URL and pin.get("commit") != commit:
            raise ValueError("同一仓库有额外插件使用不同版本，请先检查插件锁文件")
    # Only retire a checkout that belongs entirely to our two old bindings.
    # Include it in the transaction so restoring the backup restores the old links.
    retire = ()
    if any(plugins.get(key, {}).get("repo") == OLD_URL for key in IDS):
        old = home / OLD_CHECKOUT
        if old.is_symlink():
            raise ValueError("旧插件仓库是符号链接，已停止迁移")
        if old.exists():
            if (not (old / ".git").is_dir()
                    or git("-C", old, "config", "--get", "remote.origin.url") != OLD_URL
                    or git("-C", old, "status", "--porcelain")
                    or any(plugins.get(key, {}).get("commit") != git("-C", old, "rev-parse", "HEAD")
                           for key in IDS if plugins.get(key, {}).get("repo") == OLD_URL)):
                raise ValueError("旧插件仓库来源、版本异常或有本地修改，保留原文件")
            other = any(k not in IDS and v.get("repo") == OLD_URL for k, v in plugins.items())
            links = (home / DIRECTORY).iterdir()
            if not other and not any(link.is_symlink() and link.name not in IDS
                                     and link.resolve().is_relative_to(old.resolve()) for link in links):
                retire = (OLD_CHECKOUT,)
    plugins.update(lock["plugins"])

    repo = stage / CHECKOUT
    repo.parent.mkdir(parents=True, exist_ok=True)
    existing = home / CHECKOUT
    source = URL
    if existing.exists() or existing.is_symlink():
        if (existing.is_symlink() or not (existing / ".git").is_dir()
                or git("-C", existing, "config", "--get", "remote.origin.url") != URL
                or dirty(existing)):
            raise ValueError(f"已有仓库来源异常或存在未提交的改动，未覆盖 {existing}")
        if git("-C", existing, "rev-parse", "HEAD") == commit:
            source = str(existing)
    # Clone without alternates or hardlinks so backups remain self-contained.
    git("clone", "--quiet", "--no-local", "--no-checkout", "--branch", "main", source, repo)
    git("-C", repo, "remote", "set-url", "origin", URL)
    git("-C", repo, "checkout", "--quiet", "-B", "main", commit)
    for name in IDS:
        link = stage / DIRECTORY / name
        link.symlink_to(Path(".repos") / REPO_ID / name, target_is_directory=True)
        link.with_suffix(".meta").write_text(f"repo={URL}\npath={name}\nrepodir={REPO_ID}", encoding="utf-8")
    (stage / LOCK).write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("插件仓库已验证", verify(stage)[:12])
    return retire
