"""Update only the NiriFlow Git checkout, never the desktop or packages."""
from pathlib import Path
import json
import re
import subprocess

from core.compatibility import assess
from core.i18n import tr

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
    raise ValueError(tr("Updates require an official NiriFlow origin. Update forks manually."))


def migrate_origin():
    if (ROOT / ".git").exists():
        target = source()
        if target != git("config", "--get", "remote.origin.url"):
            git("remote", "set-url", "origin", target)
            print(tr("Updated origin to"), target)


def stable_ref(refs):
    versions = []
    for line in refs.splitlines():
        ref = line.split()[-1]
        match = re.fullmatch(r"refs/tags/v(\d+)\.(\d+)\.(\d+)", ref)
        if match:
            versions.append((tuple(map(int, match.groups())), ref))
    if not versions:
        raise ValueError(tr("No stable release tag found. Kept current branch."))
    return max(versions)[1]


def upgrade(channel, dry_run, current):
    if git("status", "--porcelain") or git("branch", "--show-current") != "main":
        raise ValueError(tr("Update requires a clean main branch. Local changes preserved."))
    target = source()
    ref = "refs/heads/main" if channel == "experimental" else stable_ref(
        git("ls-remote", "--tags", "--refs", target, "v*"))
    print(tr("Update target"), target, ref, flush=True)
    if dry_run:
        return
    git("fetch", "--no-tags", target, ref)
    commit = git("rev-parse", "FETCH_HEAD^{commit}")
    if subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", commit], cwd=ROOT).returncode:
        raise ValueError(tr("Target lacks local commits. Stopped to preserve history."))
    policy = json.loads(git("show", commit + ":compatibility/versions.json"))
    if channel == "stable" and ref != "refs/tags/v" + policy["version"]:
        raise ValueError(tr("Release tag and compatibility matrix disagree"))
    assess(current, channel, policy=policy)
    git("merge", "--ff-only", commit)
    migrate_origin()
    print(tr("Project updated. Desktop unchanged. Run ./niriflow migrate to sync plugins."))
