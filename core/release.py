"""Update only the NiriFlow Git checkout, never the desktop or packages."""
from pathlib import Path
import json
import re
import subprocess

from core.compatibility import assess

ROOT = Path(__file__).resolve().parents[1]
OWNER = "JinhuaXiao02"
URL = f"https://github.com/{OWNER}/niriflow.git"


def git(*args):
    return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", *args],
                                   cwd=ROOT, text=True).strip()


def source():
    url = git("config", "--get", "remote.origin.url")
    for prefix in (f"https://github.com/{OWNER}/", f"git@github.com:{OWNER}/"):
        if url.removesuffix(".git") in (prefix + "niri-dms", prefix + "niriflow"):
            return prefix + "niriflow.git"
    raise ValueError("仅支持 NiriFlow 官方仓库的 origin，个人分支请自行更新。")


def migrate_origin():
    if (ROOT / ".git").exists():
        target = source()
        if target != git("config", "--get", "remote.origin.url"):
            git("remote", "set-url", "origin", target)
            print("主仓库 origin 已迁移到", target)


def stable_ref(refs):
    versions = []
    for line in refs.splitlines():
        ref = line.split()[-1]
        match = re.fullmatch(r"refs/tags/v(\d+)\.(\d+)\.(\d+)", ref)
        if match:
            versions.append((tuple(map(int, match.groups())), ref))
    if not versions:
        raise ValueError("未发现稳定发布标签，未切换到 main")
    return max(versions)[1]


def upgrade(channel, dry_run, current):
    if git("status", "--porcelain") or git("branch", "--show-current") != "main":
        raise ValueError("项目更新要求干净的 main 分支，已保留本地内容")
    target = source()
    ref = "refs/heads/main" if channel == "experimental" else stable_ref(
        git("ls-remote", "--tags", "--refs", target, "v*"))
    print("项目更新目标", target, ref, flush=True)
    if dry_run:
        return
    git("fetch", "--no-tags", target, ref)
    commit = git("rev-parse", "FETCH_HEAD^{commit}")
    if subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", commit], cwd=ROOT).returncode:
        raise ValueError("目标版本不包含本地提交。为保留现有历史，已停止更新")
    policy = json.loads(git("show", commit + ":compatibility/versions.json"))
    if channel == "stable" and ref != "refs/tags/v" + policy["version"]:
        raise ValueError("发布标签和版本记录不一致")
    assess(current, channel, policy=policy)
    git("merge", "--ff-only", commit)
    migrate_origin()
    print("已更新项目文件。桌面未重部署。可运行 ./niriflow migrate 同步插件。")
