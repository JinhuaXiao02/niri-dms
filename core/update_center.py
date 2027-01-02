"""User-initiated DMS updates. No background checks, shell strings or stored passwords."""

import contextlib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import backup, compatibility, maintenance, plugins, release, resources
from core.installer import check_home
from core import patch_checks, update_health, update_undo
from modules.rdp import integration as remote

ROOT = backup.ROOT
HOME = backup.HOME
STATE = HOME / ".local/state/niriflow/update-center"
KINDS = ("project", "system", "build", "rollback", "stock")


def distro():
    return next(
        line.split("=", 1)[1].strip('"')
        for line in Path("/etc/os-release").read_text().splitlines()
        if line.startswith("ID=")
    )


def git(*args, timeout=12):
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )
    return result.stdout.strip()


def saved():
    try:
        return json.loads((STATE / "result.json").read_text())
    except (OSError, ValueError):
        return {}


def save(**values):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        record = Path(tmp) / "result"
        record.write_text(json.dumps(dict(time=int(time.time()), **values), ensure_ascii=False))
        os.replace(record, STATE / "result.json")


@contextlib.contextmanager
def exclusive(*, read_only=False):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "update.lock").open("a") as handle:
        try:
            mode = fcntl.LOCK_SH if read_only else fcntl.LOCK_EX
            fcntl.flock(handle, mode | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("已有更新任务正在执行")
        yield


def progress():
    result = saved()
    if result.get("busy"):
        try:
            with exclusive():
                if not result.get("opening") or time.time() - result["time"] > 30:
                    return dict(result, busy=False, error="更新已中断，请重新检查版本。")
        except ValueError:
            pass
    return result


def versions():
    lines = maintenance.versions()
    return [compatibility.number(line) for line in lines]


def checkout():
    if not (ROOT / ".git").exists():
        raise ValueError("未找到 NiriFlow Git 仓库，请检查安装目录。")
    return git("rev-parse", "HEAD")


def installed():
    current = checkout()
    pair = versions()
    folder = HOME / plugins.CHECKOUT
    pin = plugins.git("-C", folder, "rev-parse", "HEAD") if (folder / ".git").is_dir() else ""
    guard = (HOME / remote.LIB / ".managed").is_file() and (HOME / remote.DROP).is_file()
    biri = guard and (HOME / remote.OVERRIDE).is_file()
    binary = HOME / remote.LIB / remote.selection(HOME)
    build = ""
    if biri:
        try:
            build = (
                subprocess.check_output([binary, "--version"], text=True, timeout=5)
                .strip()
                .removeprefix("niri ")
            )
        except (OSError, subprocess.SubprocessError):
            build = "无法读取"
    return dict(
        project=current,
        plugins=pin,
        niri=pair[0],
        dms=pair[1],
        lamco=update_health.lamco_version(),
        guard=guard,
        biri=build,
        dpms=(remote.build.VERSION if remote.build.current(HOME / remote.LIB) else "待检查")
        if guard and (HOME / remote.DPMS).is_file() else "",
        version=compatibility.matrix()["version"],
        distro=distro(),
    )


def main_revision():
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError("需要干净的 main 分支。请先保存本地改动。")
    source = release.source()
    try:
        git("fetch", "--quiet", "--no-tags", source, "refs/heads/main", timeout=90)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ValueError("未能读取项目 main，请检查网络或代理后重试。")
    target = git("rev-parse", "FETCH_HEAD^{commit}")
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", "HEAD", target], cwd=ROOT, check=False
    ).returncode:
        raise ValueError("项目历史发生分叉，已保留本地提交。")
    return target


def json_at(commit, filename):
    return json.loads(git("show", commit + ":" + filename))


def remote_plan(info, policy, catalog):
    if not info["guard"]:
        return False, False
    lib = HOME / remote.LIB
    files = catalog["plugin-tools"]["files"]
    expected = remote.build_inputs(catalog)
    # Do not opt in to remote access or switch compositors on an upgrade.
    needs = not (lib / "build.json").exists() or backup.read(lib / "build.json") != expected
    for item in (*remote.HELPERS, remote.GUARD):
        path = HOME / remote.UNIT if item == remote.GUARD else lib / item
        needs |= not resources.valid(path, files["rdp/" + item]["sha256"])
    if info.get("dpms"):
        needs |= not remote.build.current(lib)
        for src, dest in (("dpms-session", lib / "dpms-session"),
                          ("display_refresh.py", lib / "display_refresh.py"),
                          (remote.REFRESH, HOME / remote.REFRESH_UNIT)):
            needs |= not resources.valid(dest, resources.digest(remote.build.HERE / src))
        needs |= not (HOME / remote.REFRESH_LINK).is_symlink()
    biri = False
    if info["biri"]:
        spec = policy["biri"]
        expected = spec["binaries"][remote.family_for(info["distro"])]
        biri = not resources.valid(lib / remote.selection(HOME), expected)
    return needs or biri, biri


def project_plan(info):
    target = main_revision()
    policy = json_at(target, "compatibility/versions.json")
    pins = json_at(target, plugins.LOCK)
    pin = plugins.revision(pins)
    compatibility.assess([info["niri"], info["dms"]], "stable", policy=policy)
    sync = pin != info["plugins"]
    if not sync:
        try:
            plugins.verify(HOME)
        except (OSError, KeyError, ValueError, subprocess.CalledProcessError):
            sync = True
    if sync and info["plugins"] and plugins.dirty(HOME / plugins.CHECKOUT):
        raise ValueError("插件目录有本地改动，更新前请先保存。")
    guard, biri = remote_plan(info, policy, json_at(target, "compatibility/downloads.json"))
    if info.get("dpms") and info["project"] != target:
        guard |= bool(git("diff", "--name-only", info["project"], target, "--", "modules/rdp/dpms"))
    actions = []
    if target != info["project"]:
        actions.append("项目代码")
    if sync:
        actions.append("DMS 插件")
    if guard:
        actions.append("远程模块")
    if biri:
        actions.append("Biri")
    return dict(
        target=target,
        version=policy["version"],
        plugins=pin,
        sync=sync,
        guard=guard,
        biri=biri,
        biriVersion=policy["biri"]["version"] + " · " + policy["biri"]["revision"] if biri else "",
        actions=actions,
        relogin=sync or guard,
    )


def system_plan(info):
    name = info["distro"]
    commands = maintenance.package_commands(name, Path("/run/ostree-booted").exists())
    old = [info["niri"], info["dms"]]
    pending = []
    candidate = compatibility.candidates(name, old, pending=pending)
    compatibility.assess(candidate, "stable")
    whole = name in compatibility.ARCH
    if info["guard"]:
        for row in pending:
            fields = row.split()
            if len(fields) == 4 and fields[0] == "lamco-rdp-server":
                candidate_lamco = compatibility.number(fields[3].split(":")[-1])
                if candidate_lamco != compatibility.baselines()["lamco-rdp-server"]:
                    raise ValueError(f"Lamco {candidate_lamco} 尚未适配远程补丁，已暂停本次更新。")
    if info.get("dpms") and candidate[0] != compatibility.number(remote.build.VERSION):
        raise ValueError("候选 Niri 与已启用的防窥补丁不匹配。请先切回官方 Niri。")
    return dict(
        niri=candidate[0],
        dms=candidate[1],
        whole=whole,
        count=len(pending),
        packageSet=hashlib.sha256(json.dumps(pending).encode()).hexdigest(),
        commands=[" ".join(c) for c in commands],
        actions=(
            ["完整系统升级"]
            if whole and (pending or old != candidate)
            else ["Niri 与 DMS"] if old != candidate or name in ("ubuntu", "debian") else []
        ),
        relogin=True,
    )


def review(kind):
    if kind not in KINDS:
        raise ValueError("未知的更新类型")
    info = installed()
    if kind == "rollback":
        plan = update_undo.review(STATE, git)
    elif kind == "stock":
        plan = update_undo.stock_plan()
    elif kind == "build":
        plan = dict(actions=list(patch_checks.NAMES.values()), inputs=patch_checks.fingerprint(), relogin=False)
    else:
        plan = (project_plan if kind == "project" else system_plan)(info)
    data = dict(kind=kind, current=info, plan=plan)
    data["token"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return data


def message(exc):
    if isinstance(exc, subprocess.TimeoutExpired):
        return "操作超时，请检查网络并重试。"
    if isinstance(exc, subprocess.CalledProcessError):
        return f"命令执行失败（{exc.returncode}），请检查项目目录、网络和依赖。"
    return str(exc)[:320]


def notify(text):
    save(busy=True, message=text, pid=os.getpid())


def apply(data, log):
    plan, info = data["plan"], data["current"]
    if not plan["actions"]:
        raise ValueError("没有需要执行的更新。")
    if data["kind"] == "build":
        update_health.test_builds(STATE, notify, plan["inputs"])
        return
    if info["guard"] or data["kind"] in ("stock", "rollback"):
        remote.idle()
    if data["kind"] == "stock":
        update_undo.stock(plan)
        return
    if data["kind"] == "rollback":
        update_undo.restore(STATE, git, plan)
        return
    if data["kind"] == "system":
        notify("请在终端核对系统软件包并授权")
        subprocess.run([ROOT / "update.sh", "--channel", "stable"], cwd=ROOT, check=True)
        return
    if info["project"] != plan["target"]:
        notify("正在更新项目代码")
        if checkout() != info["project"] or git("status", "--porcelain"):
            raise ValueError("本地项目有变化，请重新检查。")
        git("merge", "--ff-only", plan["target"], timeout=60)
    env = dict(os.environ, NIRIFLOW_UI_UPDATE="1", NIRIFLOW_INSTALL_LANG="zh")
    for enabled, label, args in (
        (plan["sync"], "正在备份并同步插件", ["--plugins-only"]),
        (
            plan["guard"],
            "正在校验远程组件和防窥后端",
            ["--lamco-only", "--rdp-backend", "biri" if plan["biri"] else "keep"],
        ),
    ):
        if not enabled:
            continue
        notify(label)
        print(label, file=log, flush=True)
        if checkout() != plan["target"] or git("status", "--porcelain"):
            raise ValueError("项目已变化，停止后续步骤，请重新检查。")
        subprocess.run(
            [ROOT / "install.sh", *args],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    if plan["guard"]:
        updated = installed()
        if not updated["guard"] or any(
            remote_plan(updated, compatibility.matrix(), backup.read(resources.MANIFEST))
        ):
            raise ValueError("远程组件校验未通过，请检查更新日志。")
    if plan["sync"]:
        if plugins.verify(HOME) != plan["plugins"]:
            raise ValueError("插件安装结果与确认版本不一致。")


def execute(kind, token):
    with exclusive():
        try:
            notify("正在重新核对版本")
            data = review(kind)
            if token != data["token"]:
                raise ValueError("更新范围或版本已变化，请重新检查后确认。")
            with (STATE / "update.log").open("w") as log:
                if kind == "project" and data["plan"]["actions"]:
                    if data["current"]["guard"]:
                        remote.idle()
                    with update_undo.capture(STATE, git, data["plan"]):
                        apply(data, log)
                else:
                    apply(data, log)
            note = "更新完成。保存工作并重新登录后生效。" if data["plan"]["relogin"] else "项目代码已更新。"
            note = {"build": "两项构建和自检通过，未替换当前程序。",
                    "rollback": "已撤销上次项目更新。请重新登录使桌面组件生效。",
                    "stock": "下次登录将使用官方 Niri。远程服务、认证和系统软件包保持不变。"}.get(kind, note)
            save(busy=False, message=note, kind=kind)
        except Exception as error:
            save(
                busy=False,
                error=message(error)
                + (
                    " 请查看 ~/.local/state/niriflow/update-center/update.log"
                    if kind == "project" and isinstance(error, subprocess.CalledProcessError)
                    else ""
                ),
                kind=kind,
            )
            raise


def start(kind, token):
    if kind not in KINDS or not re.fullmatch("[0-9a-f]{64}", token):
        raise ValueError("请先检查更新。")
    with exclusive():
        prev = saved()
        if prev.get("opening") and time.time() - prev["time"] < 30:
            raise ValueError("任务正在启动。")
        argv = [sys.executable, "-IB", str(Path(__file__).resolve()), "execute", kind, token]
        if kind == "system":
            term = next(
                (t for t in ("kitty", "ghostty", "foot", "x-terminal-emulator") if shutil.which(t)), None
            )
            if not term:
                raise ValueError("未找到支持的终端，不能请求系统更新授权。")
            argv = [term] + ([] if term == "kitty" else ["-e"]) + argv
        save(busy=True, opening=True, message="正在启动更新")
        try:
            subprocess.Popen(
                argv,
                cwd=ROOT,
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            save(busy=False, error=message(error))
            raise
    return {"started": True}


def main(args):
    check_home()
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    if len(args) == 3 and args[0] == "execute":
        if args[1] == "system":
            print("NiriFlow · 系统更新。请在终端核对软件包清单。")
        execute(*args[1:])
        return
    with contextlib.redirect_stdout(io.StringIO()):
        if args in (["status"], ["compatibility"]):
            info = installed()
            reply = dict(current=info, result=progress(),
                         health=update_health.report(info, STATE, refresh=args == ["compatibility"]),
                         canUndo=(STATE / "undo.json").is_file())
        elif args == ["progress"]:
            reply = dict(result=progress())
        elif len(args) == 2 and args[0] == "check":
            # DMS may instantiate multiple views during navigation. Serialize
            # their Git fetches without treating a read as another update.
            STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (STATE / "check.lock").open("a") as gate:
                fcntl.flock(gate, fcntl.LOCK_EX)
                with exclusive(read_only=True):
                    reply = review(args[1])
        elif len(args) == 3 and args[0] == "start":
            reply = start(*args[1:])
        else:
            raise ValueError("未知的更新请求")
    print(json.dumps(reply, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as exc:
        if sys.argv[1:2] == ["execute"]:
            print(message(exc), file=sys.stderr)
            if sys.stdin.isatty():
                input("按回车关闭窗口…")
            sys.exit(1)
        print(json.dumps(dict(error=message(exc)), ensure_ascii=False))
