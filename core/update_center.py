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
from core.i18n import tr, LANG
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
            raise ValueError(tr("Another update is in progress"))
        yield


def progress():
    result = saved()
    if result.get("busy"):
        try:
            with exclusive():
                if not result.get("opening") or time.time() - result["time"] > 30:
                    return dict(result, busy=False, error=tr("Update interrupted. Check versions again."))
        except ValueError:
            pass
    return result


def versions():
    lines = maintenance.versions()
    return [compatibility.number(line) for line in lines]


def checkout():
    if not (ROOT / ".git").exists():
        raise ValueError(tr("NiriFlow Git repository not found. Check the installation path."))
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
            build = tr("Unavailable")
    return dict(
        project=current,
        plugins=pin,
        niri=pair[0],
        dms=pair[1],
        lamco=update_health.lamco_version(),
        guard=guard,
        biri=build,
        dpms=(remote.build.VERSION if remote.build.current(HOME / remote.LIB) else tr("Check required"))
        if guard and (HOME / remote.DPMS).is_file() else "",
        version=compatibility.matrix()["version"],
        distro=distro(),
    )


def main_revision():
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError(tr("A clean main branch is required. Save local changes first."))
    source = release.source()
    try:
        git("fetch", "--quiet", "--no-tags", source, "refs/heads/main", timeout=90)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ValueError(tr("Cannot read main. Check your connection or proxy and retry."))
    target = git("rev-parse", "FETCH_HEAD^{commit}")
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", "HEAD", target], cwd=ROOT, check=False
    ).returncode:
        raise ValueError(tr("Project histories diverged. Local commits preserved."))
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
        raise ValueError(tr("Save local plugin changes before updating."))
    guard, biri = remote_plan(info, policy, json_at(target, "compatibility/downloads.json"))
    if info.get("dpms") and info["project"] != target:
        guard |= bool(git("diff", "--name-only", info["project"], target, "--", "modules/rdp/dpms"))
    actions = []
    if target != info["project"]:
        actions.append(tr("Project code"))
    if sync:
        actions.append(tr("DMS plugins"))
    if guard:
        actions.append(tr("Remote module"))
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
                    raise ValueError(tr("Lamco {0} is not supported by the remote patch. Update paused.").format(candidate_lamco))
    if info.get("dpms") and candidate[0] != compatibility.number(remote.build.VERSION):
        raise ValueError(tr("The Niri candidate is incompatible with privacy mode. Switch to stock Niri first."))
    return dict(
        niri=candidate[0],
        dms=candidate[1],
        whole=whole,
        count=len(pending),
        packageSet=hashlib.sha256(json.dumps(pending).encode()).hexdigest(),
        commands=[" ".join(c) for c in commands],
        actions=(
            [tr("Full system upgrade")]
            if whole and (pending or old != candidate)
            else [tr("Niri and DMS")] if old != candidate or name in ("ubuntu", "debian") else []
        ),
        relogin=True,
    )


def review(kind):
    if kind not in KINDS:
        raise ValueError(tr("Unknown update type"))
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
        return tr("Operation timed out. Check the connection and retry.")
    if isinstance(exc, subprocess.CalledProcessError):
        return tr("Command failed ({0}). Check the project path, network and dependencies.").format(exc.returncode)
    return str(exc)[:320]


def notify(text):
    save(busy=True, message=text, pid=os.getpid())


def apply(data, log):
    plan, info = data["plan"], data["current"]
    if not plan["actions"]:
        raise ValueError(tr("No updates to install."))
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
        notify(tr("Review and authorize system packages in the terminal"))
        subprocess.run([ROOT / "update.sh", "--channel", "stable"], cwd=ROOT, check=True)
        return
    if info["project"] != plan["target"]:
        notify(tr("Updating project"))
        if checkout() != info["project"] or git("status", "--porcelain"):
            raise ValueError(tr("Local checkout changed. Check again."))
        git("merge", "--ff-only", plan["target"], timeout=60)
    env = dict(os.environ, NIRIFLOW_UI_UPDATE="1", NIRIFLOW_INSTALL_LANG=LANG)
    for enabled, label, args in (
        (plan["sync"], tr("Backing up and syncing plugins"), ["--plugins-only"]),
        (
            plan["guard"],
            tr("Verifying remote components and privacy support"),
            ["--lamco-only", "--rdp-backend", "biri" if plan["biri"] else "keep"],
        ),
    ):
        if not enabled:
            continue
        notify(label)
        print(label, file=log, flush=True)
        if checkout() != plan["target"] or git("status", "--porcelain"):
            raise ValueError(tr("Project changed. Stopped. Check again."))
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
            raise ValueError(tr("Remote component verification failed. See the update log."))
    if plan["sync"]:
        if plugins.verify(HOME) != plan["plugins"]:
            raise ValueError(tr("Installed plugins do not match the confirmed version."))


def execute(kind, token):
    with exclusive():
        try:
            notify(tr("Rechecking versions"))
            data = review(kind)
            if token != data["token"]:
                raise ValueError(tr("Scope or version changed. Check again and confirm."))
            with (STATE / "update.log").open("w") as log:
                if kind == "project" and data["plan"]["actions"]:
                    if data["current"]["guard"]:
                        remote.idle()
                    with update_undo.capture(STATE, git, data["plan"]):
                        apply(data, log)
                else:
                    apply(data, log)
            note = tr("Update complete. Save your work and sign in again to apply.") if data["plan"]["relogin"] else tr("Project updated.")
            note = {"build": tr("Both builds passed. Running programs were left untouched."),
                    "rollback": tr("Last project update undone. Sign in again to apply desktop changes."),
                    "stock": tr("Stock Niri will start next login. Remote service, credentials and system packages are unchanged.")}.get(kind, note)
            save(busy=False, message=note, kind=kind)
        except Exception as error:
            save(
                busy=False,
                error=message(error)
                + (
                    tr(" See ~/.local/state/niriflow/update-center/update.log")
                    if kind == "project" and isinstance(error, subprocess.CalledProcessError)
                    else ""
                ),
                kind=kind,
            )
            raise


def start(kind, token):
    if kind not in KINDS or not re.fullmatch("[0-9a-f]{64}", token):
        raise ValueError(tr("Check for updates first."))
    with exclusive():
        prev = saved()
        if prev.get("opening") and time.time() - prev["time"] < 30:
            raise ValueError(tr("Task is starting."))
        argv = [sys.executable, "-IB", str(Path(__file__).resolve()), "execute", kind, token]
        if kind == "system":
            term = next(
                (t for t in ("kitty", "ghostty", "foot", "x-terminal-emulator") if shutil.which(t)), None
            )
            if not term:
                raise ValueError(tr("No supported terminal available for system update approval."))
            argv = [term] + ([] if term == "kitty" else ["-e"]) + argv
        save(busy=True, opening=True, message=tr("Starting update"))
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


def open_menu(mode):
    if mode not in ("care", "recovery"):
        raise ValueError(tr("Unknown update request"))
    terminal = next((t for t in ("kitty", "ghostty", "foot", "x-terminal-emulator")
                     if shutil.which(t)), None)
    if not terminal:
        raise ValueError(tr("Open a terminal to continue."))
    command = [sys.executable, "-IB", str(ROOT / "core/manager.py"), "--" + mode]
    subprocess.Popen([terminal] + ([] if terminal == "kitty" else ["-e"]) + command,
                     cwd=ROOT, start_new_session=True, env=dict(os.environ, NIRIFLOW_INSTALL_LANG=LANG),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"opened": True}


def main(args):
    check_home()
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    if len(args) == 3 and args[0] == "execute":
        if args[1] == "system":
            print(tr("NiriFlow · Review system packages in the terminal."))
        execute(*args[1:])
        return
    with contextlib.redirect_stdout(io.StringIO()):
        if len(args) == 2 and args[0] == "open":
            reply = open_menu(args[1])
        elif args in (["status"], ["compatibility"]):
            from core import integrity
            try:
                audit = integrity.inspect()
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
                audit = dict(actions=[], review=[tr("Local check failed. Run ./install.sh --integrity for details.")])
            try:
                info = installed()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                reply = dict(result=progress(), integrity=audit, error=message(error))
            else:
                reply = dict(current=info, result=progress(), integrity=audit,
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
            raise ValueError(tr("Unknown update request"))
    print(json.dumps(reply, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as exc:
        if sys.argv[1:2] == ["execute"]:
            print(message(exc), file=sys.stderr)
            if sys.stdin.isatty():
                input(tr("Press Enter to close…"))
            sys.exit(1)
        print(json.dumps(dict(error=message(exc)), ensure_ascii=False))
