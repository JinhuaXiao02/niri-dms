"""Interactive front door. Route actions to the same installers and checks as the CLI."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import backup, compatibility, ownership, plugins, update_center
from core.installer import check_home
from core.i18n import tr
from core import removal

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
        except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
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
                pin=pin, partial=partial)


def summary():
    data = info()
    label = output(["git", "rev-parse", "--short", "HEAD"])
    print("\n  NiriFlow  " + compatibility.matrix()["version"] + "  " + label)
    print("  " + "-" * 52)
    try:
        system = update_center.distro()
    except (OSError, StopIteration):
        system = "?"
    for name, value in [(tr("System"), system), (tr("Current desktop"), data["desktop"]),
                        (tr("Login manager"), data["dm"]), ("Niri", data["niri"]), ("DMS", data["dms"]),
                        (tr("Plugin revision"), data["pin"]), ("NiriFlow", data["state"])]:
        print(f"  {name}   {value or tr('Not detected')}")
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


def update():
    choice = choose(tr("Updates"), [
        tr("Check and update NiriFlow from main"),
        tr("Preview and update system packages"),
        tr("Migrate legacy plugin links and repository URL"),
        tr("Check upstream releases only")])
    if choice in (1, 2):
        return reviewed("project" if choice == 1 else "system")
    if choice == 3 and confirm():
        return call("niriflow", "migrate")
    if choice == 4:
        return call("niriflow", "deps", "--upstream")


def install():
    choice = choose(tr("Install or redeploy"), [
        tr("Full installation including dependencies"),
        tr("Reapply desktop settings only"),
        tr("Validate the proposed configuration without deploying")])
    if choice == 3:
        return call("install.sh", "--check")
    if choice:
        print(tr("Sign out of Niri and DMS first. Managed files will be backed up and replaced. Other desktops and login managers stay installed."))
        if choice == 1:
            print(tr("The installer may add repositories, install packages and configure graphical login."))
        if confirm():
            return call("install.sh", "--full" if choice == 1 else "--config-only")


def modules():
    entries = [
        (tr("Terminal"), "terminal"), (tr("Fonts"), "fonts"),
        (tr("Shell and Starship"), "shell"), ("Fastfetch", "fastfetch", "install"),
        (tr("Search and emoji"), "search", "install"), ("Fcitx5 / Rime", "fcitx5"),
        (tr("Appearance sync"), "appearance", "install"), ("XWayland", "xwayland"),
        (tr("Remote desktop (keep current backend)"), "rdp"),
        (tr("Remote desktop with Niri privacy patch"), "rdp", "--rdp-backend", "dpms"),
        (tr("Use stock Niri"), "rdp", "--rdp-backend", "niri"),
        (tr("Remote desktop firewall"), "install", "--rdp-firewall"),
        (tr("VMware guest integration"), "install", "--vmware-only")]
    choice = choose(tr("Select a module"), [x[0] for x in entries])
    if choice and confirm():
        return call("niriflow", *entries[choice - 1][1:])


def recovery():
    choice = choose(tr("Backup and recovery"), [
        tr("Back up current settings"), tr("List backups"), tr("Restore a named configuration backup"),
        tr("Undo the last project update"), tr("Restore previous RDP integration"),
        tr("Undo uninstall")])
    if choice == 1:
        return call("update.sh", "--backup-only")
    if choice == 2:
        return call("restore.sh", "--list")
    if choice == 3:
        if call("restore.sh", "--list"):
            return 1
        name = input(tr("Backup name (empty cancels) > ")).strip()
        if name and name == Path(name).name and not name.startswith("-") and confirm():
            removal.require_idle()
            if removal.pointer().is_file() and name == backup.read(removal.pointer())["snapshot"]:
                return removal.run(undo=True)
            return call("restore.sh", name)
    if choice == 4:
        return reviewed("rollback")
    if choice == 5 and confirm():
        return call("niriflow", "rdp", "--rollback")
    if choice == 6:
        return removal.run(undo=True)


def repair():
    choice = choose(tr("Diagnostics and repair"), [
        tr("Check the installed desktop and compatibility"),
        tr("Preview system package candidates"),
        tr("Repair plugin links and the command entry"),
        tr("Repair missing desktop files only"),
        tr("Validate installer defaults")])
    if choice == 1:
        return call("niriflow", "doctor")
    if choice == 2:
        return call("niriflow", "update", "--candidates")
    if choice == 3 and confirm():
        return call("install.sh", "--plugins-only")
    if choice == 4:
        return removal.repair()
    if choice == 5:
        return call("install.sh", "--check")


def menu():
    while True:
        summary()
        n = choose(tr("Installation and maintenance"), [
            tr("Update or migrate"), tr("Install or redeploy"), tr("Install a module"),
            tr("Install or update plugins only"), tr("Diagnostics and repair"),
            tr("Backup and recovery"), tr("Uninstall NiriFlow")])
        if not n:
            return 0
        if n == 4:
            result = call("install.sh", "--plugins-only") if confirm() else None
        else:
            result = {1: update, 2: install, 3: modules, 5: repair, 6: recovery, 7: removal.run}[n]()
        if result is not None:
            return result


def main(args):
    check_home()
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    if args in ([], ["--menu"]):
        return menu()
    if args == ["--status"]:
        return summary()
    if args == ["--repair"]:
        return repair()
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
