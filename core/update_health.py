"""Version and build evidence for the update settings page. No package changes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shutil
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

from core import compatibility, patch_checks
from modules.rdp import integration as remote

COMPONENTS = {"niri": "Niri", "dms": "DMS", "lamco-rdp-server": "Lamco"}
CI = "https://api.github.com/repos/JinhuaXiao02/niriflow/actions/workflows/patches.yml/runs"


def read(path):
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def store(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        target = Path(tmp) / "report"
        target.write_text(json.dumps(data))
        os.replace(target, path)


def ci_state(commit):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        return "unknown"
    req = Request(f"{CI}?branch=main&head_sha={commit}&per_page=1",
                  headers={"User-Agent": "NiriFlow-update"})
    with urlopen(req, timeout=10) as response:
        runs = json.load(response)["workflow_runs"]
    if not runs or runs[0]["head_sha"] != commit:
        return "missing"
    run = runs[0]
    if run["status"] != "completed":
        return "running"
    return {"success": "pass", "failure": "fail"}.get(run["conclusion"], "incomplete")


def fetch(info):
    policy = compatibility.matrix()
    def query(key):
        try:
            if key == "ci":
                return ci_state(info["project"])
            return compatibility.release_version(policy["upstream"][key])
        except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
            return ""
    keys = [*COMPONENTS, "ci"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        result = dict(zip(keys, pool.map(query, keys)))
    return dict(result, project=info["project"], time=int(time.time()))


def lamco_version():
    try:
        text = subprocess.check_output(["/usr/bin/lamco-rdp-server", "--version"],
                                       text=True, stderr=subprocess.DEVNULL, timeout=4)
        return compatibility.number(text.splitlines()[0])
    except FileNotFoundError:
        return ""
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return "未知"


def rows(info, latest):
    policy = compatibility.matrix()
    tested = any((info["niri"], info["dms"]) == (p["niri"], p["dms"]) for p in policy["tested"])
    versions = {**info, "lamco-rdp-server": info["lamco"]}
    result = []
    for key, title in COMPONENTS.items():
        current, upstream = versions[key], latest.get(key, "")
        if key == "lamco-rdp-server":
            known = current == policy["components"][key]["version"]
            state = "匹配" if known else ("未安装" if not current else "补丁需适配")
        else:
            known = tested
            state = "组合已验证" if known else "组合待验证"
        if key == "niri" and info.get("dpms") and current != compatibility.number(remote.build.VERSION):
            known, state = False, "防窥需适配"
        if known and upstream and upstream != current:
            other = {**versions, key: upstream}
            ok = key != "lamco-rdp-server" and any(
                (other["niri"], other["dms"]) == (p["niri"], p["dms"]) for p in policy["tested"])
            if key == "niri" and info.get("dpms"):
                ok &= upstream == compatibility.number(remote.build.VERSION)
            state = "上游已验证" if ok else "上游待验证"
            known = ok
        result.append(dict(name=title, installed=current or "未安装", latest=upstream or "—",
                           status=state, ok=known))
    return result


def report(info, folder, refresh=False):
    path = folder / "upstream.json"
    latest = read(path)
    if refresh:
        latest = fetch(info)
        store(path, latest)
    if latest.get("project") != info["project"]:
        latest = {}
    evidence = read(folder / "builds.json")
    if evidence.get("inputs") != patch_checks.fingerprint():
        evidence = {}
    return dict(rows=rows(info, latest), ci=latest.get("ci", ""), time=latest.get("time", 0),
                builds=evidence.get("results", {}), built=evidence.get("time", 0))


def test_builds(folder, notify, expected):
    if patch_checks.fingerprint() != expected:
        raise ValueError("补丁来源已变化，请重新检查")
    missing = [c for c in ("cargo", "rustc", "git", "cc") if not shutil.which(c)]
    if missing:
        raise ValueError("缺少构建依赖：" + "、".join(missing))
    results = {}
    path = folder / "builds.json"
    with (folder / "build.log").open("w") as log:
        for key, title in patch_checks.NAMES.items():
            notify("正在构建并测试 " + title + "，不会替换正在使用的程序")
            print("==", title, "==", file=log, flush=True)
            result = subprocess.run([sys.executable, "-IB", patch_checks.__file__, key],
                                    cwd=patch_checks.ROOT, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT)
            results[key] = not result.returncode
            store(path, dict(time=int(time.time()), inputs=expected, results=results))
    if not all(results.values()):
        raise ValueError("部分补丁未通过，请查看 ~/.local/state/niriflow/update-center/build.log")
