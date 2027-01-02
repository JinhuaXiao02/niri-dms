"""Interactive front door. Route actions to the same installers and checks as the CLI."""
import os
import shutil
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import backup, compatibility, ownership, plugins, update_center
from core.installer import check_home
from core.i18n import tr
from core import removal, integrity, progress

ROOT = backup.ROOT
HOME = backup.HOME


def output(args):
    try:
        return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=6).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def manager():
    # Reuse the full installer's display-manager guard, including disabled managers.
    result = output(["bash", "-c", ". ./modules/greeter/install.sh; existing_manager"])
    if result.startswith("/") and Path(result).is_symlink():
        return Path(result).resolve().name
    return result


def info():
    marker = removal.installed()
    config = HOME / backup.terminals.NIRI
    legacy = removal.legacy_desktop()
    checkout = HOME / plugins.CHECKOUT
    pin = output(["git", "-C", checkout, "rev-parse", "--short", "HEAD"]) if (checkout / ".git").exists() else ""
    partial = []
    links = any((HOME / plugins.DIRECTORY / key).is_symlink() for key in plugins.IDS)
    if marker or legacy or pin or links:
        if marker or legacy:
            for name in (backup.terminals.NIRI, ".local/bin/niriflow-session", backup.fonts.DMS, ".local/bin/niriflow"):
                if not (HOME / name).is_file():
                    partial.append(name)
        try:
            plugins.verify(HOME)
        except (ValueError, OSError, KeyError, TypeError, SyntaxError, AttributeError, subprocess.SubprocessError):
            partial.append(tr("Plugin files or lock"))
    niri = output(["niri", "--version"])
    dms = output(["dms", "version"])
    if marker or legacy:
        if not niri:
            partial.append("Niri")
        if not dms:
            partial.append("DMS")
    desktop = os.getenv("XDG_CURRENT_DESKTOP") or os.getenv("DESKTOP_SESSION") or ""
    dm = manager()
    legacy_links = (HOME / plugins.OLD_CHECKOUT).is_dir() or (HOME / ".local/bin/niri-dms-start").is_file()
    if not pin and legacy_links:
        state, recommendation = tr("Legacy NiriFlow"), tr("Check the old checkout and migrate plugin links")
    elif progress.pending() and not removal.pointer().exists():
        state, recommendation = tr("Incomplete"), tr("Continue installation")
    elif partial:
        state, recommendation = tr("Incomplete"), tr("Check and repair missing components")
    elif marker or legacy or pin or legacy_links:
        state = tr("Existing installation") if marker else tr("Existing or legacy installation")
        recommendation = tr("Update in place and keep personal settings")
    elif ownership.load():
        state, recommendation = tr("Selected modules installed"), tr("Keep settings and install plugins or selected modules")
    elif config.is_file() or (niri and dms) or (HOME / backup.fonts.DMS).is_file():
        state, recommendation = tr("Existing desktop settings"), tr("Keep settings and install plugins or selected modules")
    elif desktop or dm:
        state, recommendation = tr("New installation"), tr("Install alongside the existing desktop")
    else:
        state, recommendation = tr("New installation"), tr("Install the desktop and check graphical login")
    return dict(niri=niri, dms=dms, desktop=desktop, dm=dm, state=state, advice=recommendation,
                pin=pin, partial=partial, fresh=not (marker or legacy or pin or links or legacy_links or ownership.load()))


def summary(data=None, compact=False):
    data = data or info()
    label = output(["git", "rev-parse", "--short", "HEAD"])
    print("\n  NiriFlow  " + compatibility.matrix()["version"] + "  " + label)
    print("  " + "-" * 52)
    try:
        system = update_center.distro()
    except (OSError, StopIteration):
        system = "?"
    rows = [(tr("System"), system), (tr("Current desktop"), data["desktop"]),
                        (tr("Login manager"), data["dm"]), ("Niri", data["niri"]), ("DMS", data["dms"]),
                        (tr("Plugin revision"), data["pin"]), ("NiriFlow", data["state"])]
    for name, value in (rows[:3] + rows[-1:] if compact else rows):
        print(f"  {name}   {value or tr('Not detected')}")
    if compact:
        if data["fresh"]:
            print("  " + data["advice"])
        return
    sessions = {f.stem for d in ("wayland-sessions", "xsessions")
                for f in (Path("/usr/share") / d).glob("*.desktop")}
    if sessions:
        print("  " + tr("Login sessions") + "   " + ", ".join(sorted(sessions)))
    if label:
        # Never claim to know the remote version from stale local refs.
        ahead = output(["git", "rev-list", "--count", "HEAD..origin/main"])
        if ahead.isdecimal() and int(ahead):
            print("  " + tr("New commits in local origin/main") + "   " + ahead)
    if data["pin"]:
        pin = plugins.revision(backup.read(ROOT / plugins.LOCK))
        print("  " + tr("Bundled plugins") + "   " + pin[:8])
    if data["partial"]:
        print("  " + tr("Check these items") + "  " + ", ".join(data["partial"]))
    print("\n  " + tr("Recommended") + "  " + data["advice"])


def choose(title, items):
    print("\n  " + title)
    for i, label in enumerate(items, 1):
        print(f"  {i}. {label}")
    print("  0. " + tr("Back or exit"))
    while True:
        answer = input(tr("Select an action > ")).strip()
        if answer.isascii() and answer.isdecimal() and len(answer) <= 3 and int(answer) <= len(items):
            return int(answer)
        print(tr("Choose one of the listed numbers."))


def confirm():
    return input(tr("Continue? [y/N] ")).strip().casefold() in ("y", "yes", "是")


def call(*args):
    return subprocess.run([str(ROOT / args[0]), *args[1:]], cwd=ROOT).returncode


def reviewed(kind):
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    with update_center.exclusive(read_only=True):
        data = update_center.review(kind)
    a, plan = data["current"], data["plan"]
    print("  NiriFlow  " + a["project"][:8] + " -> " + plan.get("target", a["project"])[:8])
    print("  " + tr("Changes") + "  " + ", ".join(plan["actions"]))
    if not plan["actions"]:
        print(tr("No updates to install."))
        return 0
    if kind == "system":
        print(*plan["commands"], sep="\n")
    if not confirm():
        return 0
    update_center.execute(kind, data["token"])
    print(update_center.progress().get("message", ""))
    return 0


def report(plan):
    print("\n  " + tr("Installation integrity"))
    if plan["limited"]:
        print(tr("No full install record. Checking known components only."))
    for line in plan["actions"]:
        print("  +", line)
        for part in plan["files"].get(line, []):
            print("      ", part)
    for line in plan["review"]:
        print("  !", tr("Review manually"), line)
    if not plan["actions"] and not plan["review"]:
        print(tr("No gaps found in checked components."))
    if plan["logout"]:
        print(tr("Sign out of Niri and DMS before applying these changes."))
    if plan["packages"]:
        print(tr("Review packages in the terminal. File rollback does not uninstall packages."))


def check(repairs_only=False):
    plan = integrity.inspect()
    report(plan)
    if plan["resume"]:
        data = progress.pending()
        if data["step"] <= 5:
            print(tr("Remaining installation includes desktop deployment. Managed settings will be backed up and replaced."))
        if not confirm():
            return 0
        removal.require_idle()
        if data != progress.pending():
            raise ValueError(tr("Installation changed. Review the current state again."))
        env = dict(os.environ, NIRIFLOW_RESUME_STEP=str(data["step"]))
        if data.get("keep_firewall"):
            env["NIRIFLOW_KEEP_FIREWALL"] = "1"
        return subprocess.run([ROOT / "install.sh", "--full", *progress.args(data["options"])],
                              cwd=ROOT, env=env).returncode
    if plan["actions"]:
        print(tr("Repair the listed components only?"))
        if not confirm():
            return 0
        integrity.repair(plan)
        plan = integrity.inspect()
        report(plan)
        if plan["actions"]:
            return 1
    if not repairs_only:
        print(tr("Check for updates from main"))
        try:
            return reviewed("project")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(update_center.message(exc))
            return 1
    return 0


def invoke(label, *command, idle=False):
    if idle:
        removal.require_idle()
    print(label)
    if confirm():
        return call(*command)


def full(custom=False):
    removal.require_idle()
    print(tr("Sign out of Niri and DMS first. Managed files will be backed up and replaced. Other desktops and login managers stay installed."))
    print(tr("The installer may add repositories, install packages and configure graphical login."))
    # The CLI's --full remains the interactive, step-by-step installer.
    if custom:
        return invoke(tr("Full installation including dependencies"), "install.sh", "--full")
    print(tr("Kitty · Inter / JetBrains Mono · Fish · Starship (Capsule) · Fastfetch (every terminal)"))
    print(tr("Media keys enabled. Keep remote backend and firewall. New remote access stays off."))
    if confirm():
        return subprocess.run([ROOT / "install.sh", "--full", "--terminal", "kitty",
            "--font-profile", "modern", "--ligatures", "off", "--shell", "fish", "--prompt", "starship",
            "--prompt-style", "capsule", "--prompt-effects", "auto", "--fastfetch", "always",
            "--playerctl", "install", "--rdp-backend", "keep"], cwd=ROOT,
            env=dict(os.environ, NIRIFLOW_KEEP_FIREWALL="1")).returncode


def dispatch(title, options):
    entries = [(name, action) for name, action in options if action is not None]
    n = choose(title, [name for name, _ in entries])
    if n:
        return entries[n - 1][1]()


def modules():
    def group(title, entries):
        def run(entry):
            label, *args = entry
            return invoke(label, "niriflow", *args, idle=args[0] == "terminal")
        return title, lambda: dispatch(title, [(entry[0], lambda e=entry: run(e)) for entry in entries])

    vm = output(["systemd-detect-virt"]) == "vmware"
    return dispatch(tr("Manage features"), [
        group(tr("Desktop and appearance"), [
            (tr("Fonts"), "fonts"), (tr("Appearance sync"), "appearance", "install"),
            ("XWayland", "xwayland"), (tr("Restore stock XWayland"), "xwayland", "--rollback")]),
        group(tr("Terminal and shell"), [(tr("Terminal"), "terminal"),
            (tr("Shell and Starship"), "shell"), ("Fastfetch", "fastfetch", "install")]),
        group(tr("Search and input"), [(tr("Search and emoji"), "search", "install"),
            (tr("Fcitx5 / Rime"), "fcitx5")]),
        group(tr("Remote desktop"), [
            (tr("Remote desktop (keep current backend)"), "rdp"),
            (tr("Remote desktop with Niri privacy patch"), "rdp", "--rdp-backend", "dpms"),
            (tr("Use stock Niri"), "rdp", "--rdp-backend", "niri"),
            (tr("Remote desktop firewall"), "install", "--rdp-firewall")]),
        (tr("Install or update plugins only"), lambda: invoke(tr("DMS plugins"), "install.sh", "--plugins-only")),
        (tr("VMware guest integration"), (lambda: invoke(tr("VMware guest integration"),
            "install.sh", "--vmware-only")) if vm else None)])


def restore_config():
    if call("restore.sh", "--list"):
        return 1
    name = input(tr("Backup name (empty cancels) > ")).strip()
    if name and name == Path(name).name and not name.startswith("-") and confirm():
        removal.require_idle()
        if removal.pointer().is_file() and name == backup.read(removal.pointer())["snapshot"]:
            return removal.run(undo=True)
        if progress.state(integrity.UNDO).is_file() and name == backup.read(progress.state(integrity.UNDO))["snapshot"]:
            return integrity.undo() or 0
        return call("restore.sh", name)


def restore():
    def undo():
        print(tr("Undo repaired files only. System packages are kept."))
        if confirm():
            integrity.undo()
            return 0
    return dispatch(tr("Restore"), [
        (tr("List or restore configuration backups"), restore_config),
        (tr("Undo file repair"), undo if progress.state(integrity.UNDO).is_file() else None),
        (tr("Undo the last project update"), (lambda: reviewed("rollback"))
            if (update_center.STATE / "undo.json").is_file() else None),
        (tr("Restore previous RDP integration"), (lambda: invoke(tr("Restore previous RDP integration"),
            "niriflow", "rdp", "--rollback")) if (removal.rdp.STATE / "last").is_file() else None),
        (tr("Undo uninstall"), (lambda: removal.run(undo=True)) if removal.pointer().is_file() else None)])


def recovery():
    return dispatch(tr("Backup and recovery"), [
        (tr("Back up current settings"), lambda: call("update.sh", "--backup-only")),
        (tr("Restore"), restore)])


def advanced():
    return dispatch(tr("Advanced maintenance"), [
        (tr("Preview and update system packages"), lambda: reviewed("system")),
        (tr("Check the installed desktop and compatibility"), lambda: call("niriflow", "doctor")),
        (tr("Validate installer defaults"), lambda: call("install.sh", "--check")),
        (tr("Reapply desktop settings only"), lambda: invoke(
            tr("Reapply desktop settings only"), "install.sh", "--config-only", idle=True)),
        (tr("Full installation including dependencies"), lambda: full(True)),
        (tr("Migrate legacy plugin links and repository URL"),
            (lambda: invoke(tr("Migrate legacy plugin links and repository URL"), "niriflow", "migrate"))
            if (HOME / plugins.OLD_CHECKOUT).exists() or "niri-dms" in output(["git", "remote", "get-url", "origin"]) else None),
        (tr("Uninstall NiriFlow"), removal.run)])


def custom():
    return dispatch(tr("Custom installation"), [
        (tr("Full installation including dependencies"), lambda: full(True)),
        (tr("Manage features"), modules),
        (tr("Reapply desktop settings only"), lambda: invoke(tr("Reapply desktop settings only"),
            "install.sh", "--config-only", idle=True))])


def environment():
    summary()
    if shutil.which("niri") and shutil.which("dms"):
        compatibility.assess([output(["niri", "--version"]), output(["dms", "version"])],
                             "stable", enforce=False)
    else:
        print(tr("Missing desktop programs will be installed by the full installer."))
    return 0


def menu():
    while True:
        data = info()
        plan = integrity.inspect()
        if plan["actions"]:
            data["state"] = tr("Incomplete")
        summary(data, compact=True)
        if plan["resume"]:
            print(tr("Continue installation"), "·", progress.STEPS[progress.pending()["step"]])
        elif plan["actions"] or plan["review"]:
            print(tr("Check these items"), len(plan["actions"]) + len(plan["review"]))
        if data["fresh"] and not plan["resume"]:
            entries = [(tr("Recommended installation"), full),
                       (tr("Custom installation"), custom),
                       (tr("Check environment"), environment)]
            if removal.pointer().is_file():
                entries.append((tr("Undo uninstall"), lambda: removal.run(undo=True)))
        else:
            label = tr("Continue installation") if plan["resume"] else tr("Check updates and repair")
            entries = [(label, check), (tr("Manage features"), modules),
                       (tr("Backup and recovery"), recovery), (tr("Advanced maintenance"), advanced)]
        n = choose(tr("Installation and maintenance"), [key for key, _ in entries])
        if not n:
            return 0
        result = entries[n - 1][1]()
        if result is not None:
            return result


def main(args):
    check_home()
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    if args in ([], ["--menu"]):
        return menu()
    if args == ["--status"]:
        summary()
        return report(integrity.inspect())
    if args == ["--repair"]:
        return check(True)
    if args in (["--integrity"], ["--post-install"]):
        if args == ["--post-install"] and sys.stdin.isatty():
            return check(True)
        report(integrity.inspect())
        return 0
    if args in (["--care"], ["--recovery"]):
        try:
            return check() if args == ["--care"] else recovery()
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
            print(update_center.message(error))
            return 1
        finally:
            if sys.stdin.isatty():
                input(tr("Press Enter to close…"))
    if args == ["--undo-repair"]:
        print(tr("Undo repaired files only. System packages are kept."))
        return integrity.undo() if confirm() else 0
    if args[0] in ("--uninstall", "--undo-uninstall") and args[1:] in ([], ["--dry-run"], ["--yes"]):
        return removal.run(undo=args[0] == "--undo-uninstall", dry="--dry-run" in args, yes="--yes" in args)
    raise ValueError(tr("Invalid maintenance options. See ./install.sh --help"))


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (EOFError, KeyboardInterrupt):
        print(tr("Cancelled."))
        sys.exit(0)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(update_center.message(exc))
