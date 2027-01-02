"""Transactional, per-user RDP components. Never start a listener here."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import backup, resources, compatibility, shortcuts
from modules.rdp.dpms import build
from core.backup import HOME, ROOT, BACKUPS, exists

LIB = ".local/lib/niriflow/rdp-privacy"
SYSTEMD = ".config/systemd/user"
GUARD = "niriflow-rdp-privacy.service"
UNIT = f"{SYSTEMD}/{GUARD}"
WANTS = f"{SYSTEMD}/graphical-session.target.wants/{GUARD}"
OVERRIDE = f"{SYSTEMD}/niri.service.d/95-niriflow-biri.conf"
SERVICE = "app-io.lamco.rdp-server.service"
CURSOR = f"{SYSTEMD}/{SERVICE}.d/95-niriflow-cursor.conf"
KEY = ".config/niri/niriflow-rdp.kdl"
HOOK = 'include optional=true "niriflow-rdp.kdl"'
DROP = f"{SYSTEMD}/{SERVICE}.d/80-dms-disconnect.conf"
BASE = ".local/lib/dms-lamco-1.4.6"
UNDO = ".local/bin/lamco-rdp-rollback"
STATE = HOME / ".local/state/niriflow/rdp"
LAMCO = (BASE, DROP, UNDO)
HELPERS = ("privacy.py", "rdp.py", "privacy.kdl", "experimental-session")
FILES = tuple(
    f"{LIB}/{name}"
    for name in (
        *HELPERS,
        ".managed",
        "session.kdl",
        "niri",
        "niri.alt",
        ".alternate",
        "LICENSE",
        "build.json",
    )
)
DPMS = f"{SYSTEMD}/niri.service.d/95-niriflow-dpms.conf"
REFRESH = "niriflow-display-refresh.service"
REFRESH_UNIT = f"{SYSTEMD}/{REFRESH}"
REFRESH_LINK = f"{SYSTEMD}/graphical-session.target.wants/{REFRESH}"
DPMS_UNIT = f"""[Service]
ExecStart=
ExecStart=%h/{LIB}/dpms-session
ExecStartPost=-/usr/bin/unlink %h/{LIB}/dpms-pending
"""
DPMS_FILES = (DPMS, REFRESH_UNIT, REFRESH_LINK, f"{LIB}/dpms-session",
              f"{LIB}/display_refresh.py", f"{LIB}/dpms.kdl")
DPMS_BINARY = tuple(f"{LIB}/{name}" for name in ("niri-dpms", "LICENSE.niri", "dpms.json"))
ALLOWED = set((*DPMS_FILES, *DPMS_BINARY, *LAMCO, *FILES, UNIT, WANTS, OVERRIDE, CURSOR, KEY))
BIRI = "[Service]\nExecStart=\nExecStart=%h/.local/lib/niriflow/rdp-privacy/experimental-session\nExecStartPost=-/usr/bin/unlink %h/.local/lib/niriflow/rdp-privacy/login-pending\n"
POINTER = "[Service]\nEnvironment=NIRIFLOW_RDP_CURSOR=platform\n"
KEYS = """binds {
    Ctrl+Alt+Escape repeat=false allow-inhibiting=false allow-when-locked=true hotkey-overlay-title="Disconnect remote session or cancel preview" { spawn "python3" "-IB" "{{HELPER}}" "emergency"; }
}
"""


def ctl(*args):
    return subprocess.check_output(["systemctl", "--user", *args], text=True).strip()


def fingerprint(path):
    if path.is_symlink():
        return ["link", os.readlink(path)]
    if path.is_file():
        return ["file", resources.digest(path), path.stat().st_mode & 0o777]
    if path.is_dir():
        return ["directory", backup.inventory(path)]
    if exists(path):
        raise ValueError(f"Unsupported file: {path}")
    return None


def safe(path):
    if not path.parent.resolve().is_relative_to(HOME):
        raise ValueError(f"Unsafe destination: {path}")


def check_ownership():
    for name in ALLOWED:
        path = HOME / name
        safe(path)
        if path.is_symlink() and name not in (WANTS, REFRESH_LINK):
            raise ValueError(f"Refusing to replace a symlink: {path}")
    folder = HOME / LIB
    if folder.is_symlink() or (
        folder.exists() and any(folder.iterdir()) and not (folder / ".managed").is_file()
    ):
        raise ValueError("Unmanaged remote desktop folder")
    for name, expected in ((OVERRIDE, BIRI), (DPMS, DPMS_UNIT), (CURSOR, POINTER)):
        path = HOME / name
        if exists(path) and path.read_text().strip() != expected.strip():
            raise ValueError(f"Preserving custom override: {name}")
    if exists(HOME / REFRESH_LINK) and (HOME / REFRESH_LINK).resolve() != HOME / REFRESH_UNIT:
        raise ValueError("Unexpected display refresh link")
    if exists(HOME / REFRESH_UNIT) and f"%h/{LIB}/display_refresh.py" not in (HOME / REFRESH_UNIT).read_text():
        raise ValueError("Preserving custom display refresh service")
    if exists(HOME / WANTS) and (HOME / WANTS).resolve() != HOME / UNIT:
        raise ValueError(f"Unexpected service link: {WANTS}")
    if exists(HOME / UNIT) and f"%h/{LIB}/privacy.py worker" not in (HOME / UNIT).read_text():
        raise ValueError(f"Preserving custom unit: {UNIT}")
    if exists(HOME / KEY) and not (HOME / KEY).read_text().startswith("// NiriFlow RDP\n"):
        raise ValueError(f"Preserving custom key: {KEY}")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o600)


def family_for(distro):
    if platform.machine() != "x86_64":
        raise ValueError("Biri requires x86_64. Use --rdp-backend niri.")
    return {
        "arch": "arch",
        "cachyos": "arch",
        "endeavouros": "arch",
        "fedora": "fedora",
        "debian": "debian",
        "ubuntu": "debian",
    }[distro]


def extract_biri(distro, target, work):
    family = family_for(distro)
    archive = resources.fetch("biri-" + family)
    out = work / "package"
    out.mkdir()
    paths = ["usr/bin/niri", "usr/share/licenses/biri/LICENSE"]
    if family == "fedora":
        with subprocess.Popen(["rpm2cpio", str(archive)], stdout=subprocess.PIPE) as proc:
            subprocess.run(
                ["cpio", "-id", "--quiet", "--no-absolute-filenames", *("./" + p for p in paths)],
                stdin=proc.stdout,
                cwd=out,
                check=True,
            )
            if proc.wait():
                raise ValueError("Biri RPM extraction failed")
    elif family == "arch":
        subprocess.run(["bsdtar", "-xf", archive, *paths], cwd=out, check=True)
    else:
        subprocess.run(["dpkg-deb", "-x", archive, out], check=True)
    for name in paths:
        source = out / name
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(out):
            raise ValueError("Unexpected Biri package layout")
        dest = target / source.name
        shutil.copyfile(source, dest)
        dest.chmod(0o700 if source.name == "niri" else 0o600)


def selection(home):
    return "niri.alt" if (home / LIB / ".alternate").is_file() else "niri"


def select_binary(stage, distro, explicit):
    """Keep the running executable intact. Switch slots at the next login."""
    spec = compatibility.matrix()["biri"]
    expected = spec["binaries"][family_for(distro)]
    lib = stage / LIB
    slot = selection(HOME)
    selected = HOME / LIB / slot
    changed = []
    if not selected.exists() or explicit and not resources.valid(selected, expected):
        extract_biri(distro, lib, stage)
        if not resources.valid(lib / "niri", expected):
            raise ValueError("Biri executable checksum mismatch")
        if selected.exists():
            slot = "niri" if slot == "niri.alt" else "niri.alt"
        if slot == "niri.alt":
            (lib / "niri").rename(lib / slot)
            write(lib / ".alternate", "niri.alt\n")
        selected = lib / slot
        changed = [LIB + "/" + slot, LIB + "/LICENSE", LIB + "/.alternate"]
    version = subprocess.check_output([selected, "--version"], text=True).strip()
    if version != f"niri {spec['version']} ({spec['revision']})":
        raise ValueError("Unverified Biri build: " + version)
    return selected, changed


def build_inputs(catalog):
    return {
        name: item["sha256"]
        for name, item in catalog["plugin-tools"]["files"].items()
        if name.startswith("tools/") and name != "tools/use-lamco-disconnect.sh"
    } | {"source": catalog["lamco-rdp-server"]["files"]["lamco-source"]["sha256"]}


def stage_dpms(stage, original, config, candidates):
    lib = stage / LIB
    if not original.is_file():
        raise ValueError("Install the Niri configuration before selecting DPMS")
    if not exists(HOME / DPMS) and not exists(HOME / OVERRIDE):
        start = ctl("show", "niri.service", "-p", "ExecStart", "--value")
        if "path=niri ;" not in start and "path=/usr/bin/niri ;" not in start:
            raise ValueError("Preserving custom niri.service launcher")
    system = subprocess.check_output(["/usr/bin/niri", "--version"], text=True).split()
    if system[:2] != ["niri", "26.12"]:
        raise ValueError("DPMS requires Niri 26.12. Select --rdp-backend niri for system Niri.")
    binary = HOME / LIB / "niri-dpms"
    if not build.current(HOME / LIB):
        if running_compositor("niri-dpms"):
            raise ValueError("Log out before rebuilding the active Niri patch")
        build.compile_binary(stage, lib)
        candidates.extend(DPMS_BINARY)
        binary = lib / "niri-dpms"
    if subprocess.check_output([binary, "--version"], text=True).strip() != build.VERSION:
        raise ValueError("Unexpected Niri privacy build")
    write(lib / "dpms.kdl", config)
    subprocess.run([binary, "validate", "-c", lib / "dpms.kdl"], check=True)
    for name in ("dpms-session", "display_refresh.py"):
        write(lib / name, (build.HERE / name).read_text())
    (lib / "dpms-session").chmod(0o700)
    write(stage / DPMS, DPMS_UNIT)
    write(stage / REFRESH_UNIT, (build.HERE / REFRESH).read_text())
    (stage / REFRESH_LINK).symlink_to("../" + REFRESH)


def stage_files(stage, backend, distro):
    check_ownership()
    use_dpms = backend == "dpms" or (backend == "keep" and exists(HOME / DPMS))
    use_biri = backend == "biri" or (backend == "keep" and exists(HOME / OVERRIDE))
    lib = stage / LIB
    lib.mkdir(parents=True)
    plugin = HOME / ".config/dms/plugins/remoteDesktop"
    for name in (*HELPERS, GUARD):
        dest = stage / UNIT if name == GUARD else lib / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        resources.fetch("rdp/" + name, dest, local=plugin / name)
        dest.chmod(0o700 if name == "experimental-session" else 0o600)
    write(lib / ".managed", "")
    write(lib / "build.json", json.dumps(build_inputs(backup.read(resources.MANIFEST)), sort_keys=True))
    write(stage / CURSOR, POINTER)
    link = stage / WANTS
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to("../" + GUARD)
    # Preserve the system unit's GPU selection and any display-specific root.
    env = shlex.split(ctl("show", "niri.service", "-p", "Environment", "--value"))
    default = HOME / ".config/niri/config.kdl"
    original = Path(next((x.split("=", 1)[1] for x in env if x.startswith("NIRI_CONFIG=")), str(default)))
    if not original.resolve().is_relative_to(HOME / ".config/niri"):
        raise ValueError("Custom NIRI_CONFIG outside ~/.config/niri; refusing to replace it")
    hook = default.is_file() and HOOK in default.read_text().splitlines()
    path = str(HOME / LIB / "privacy.py")
    keys = shortcuts.localize(KEYS).replace('"{{HELPER}}"', json.dumps(path, ensure_ascii=False))
    if hook:
        write(stage / KEY, "// NiriFlow RDP\n" + keys)
    original_include = "include " + json.dumps(str(original), ensure_ascii=False) + "\n"
    candidates = [
        UNIT,
        WANTS,
        CURSOR,
        KEY,
        OVERRIDE,
        *(DPMS_FILES if use_dpms or exists(HOME / DPMS) else ()),
        *(f"{LIB}/{x}" for x in (*HELPERS, ".managed", "build.json")),
    ]
    if use_dpms and use_biri:
        raise ValueError("Conflicting privacy launchers, select one backend explicitly")
    if use_dpms:
        stage_dpms(stage, original, original_include + ("" if hook else keys), candidates)
    elif use_biri:
        if not original.is_file():
            raise ValueError("Install the Niri configuration before selecting Biri")
        if not exists(HOME / OVERRIDE) and not exists(HOME / DPMS):
            start = ctl("show", "niri.service", "-p", "ExecStart", "--value")
            if "path=niri ;" not in start and "path=/usr/bin/niri ;" not in start:
                raise ValueError("Preserving custom niri.service launcher")
        binary, binary_changes = select_binary(stage, distro, backend == "biri")
        candidates.extend(binary_changes)
        write(lib / "session.kdl", original_include + ("" if hook else keys))
        candidates.append(LIB + "/session.kdl")
        for name in ("session.kdl", "privacy.kdl"):
            subprocess.run([binary, "validate", "-c", lib / name], check=True)
        write(stage / OVERRIDE, BIRI)
    if original.is_file():
        # Validate the same key on stock Niri before publication of its include.
        extra = keys if hook and not exists(HOME / KEY) else ""
        write(stage / "check.kdl", original_include + extra)
        subprocess.run(["/usr/bin/niri", "validate", "-c", stage / "check.kdl"], check=True)
    if not hook and not use_biri and not use_dpms:
        print(
            "Existing Niri config lacks the optional RDP key include. Add the include described in docs/rdp.md."
        )
    return [name for name in candidates if fingerprint(stage / name) != fingerprint(HOME / name)]


def running_compositor(slot):
    binary = HOME / LIB / slot
    if not binary.is_file():
        return False
    pid = ctl("show", "niri.service", "-p", "MainPID", "--value")
    try:
        return bool(pid.isdigit() and binary.samefile(f"/proc/{pid}/exe"))
    except OSError:
        return False


def idle():
    if ctl("show", SERVICE, "-p", "ActiveState", "--value") == "active":
        count = subprocess.check_output(
            [
                "busctl",
                "--user",
                "--auto-start=no",
                "get-property",
                "io.lamco.RdpServer",
                "/io/lamco/RdpServer",
                "io.lamco.RdpServer.Manager",
                "ActiveConnections",
            ],
            text=True,
        )
        if count.strip() != "u 0":
            raise ValueError("Disconnect RDP clients first")
    if os.environ.get("NIRI_SOCKET") and (HOME / LIB / "privacy.py").exists():
        status = json.loads(
            subprocess.check_output([sys.executable, "-IB", HOME / LIB / "privacy.py", "status"])
        )
        if status["masked"] or status["mode"] == "preview":
            raise ValueError("Wait for the privacy mask to clear")


def refresh():
    ctl("daemon-reload")
    print("RDP changes apply at next login. No client or desktop was restarted.")


def install(args):
    if (HOME / BASE / "disabled.conf").is_file() and not exists(HOME / DROP) and not args.explicit:
        print("Keeping the previous Lamco rollback. Run ./niriflow rdp to re-enable.")
        return
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        stage = Path(tmp)
        changes = stage_files(stage, args.backend, args.distro)
        if any(LIB + "/" + slot in changes and running_compositor(slot) for slot in ("niri", "niri.alt", "niri-dpms")):
            raise ValueError("Log out before upgrading the compositor")
        idle()
        record = (*LAMCO, *changes)
        before = {name: fingerprint(HOME / name) for name in record}
        saved = backup.snapshot(record, "RDP")
        try:
            env = os.environ.copy()
            receipt = HOME / LIB / "build.json"
            # Pre-receipt installations still use the binary feature checks.
            if receipt.is_file() and LIB + "/build.json" in changes:
                env["NIRIFLOW_REBUILD_LAMCO"] = "1"
            subprocess.run(
                ["bash", "modules/rdp/server.sh", *(["--lamco-only"] if args.explicit else [])],
                cwd=ROOT,
                env=env,
                check=True,
            )
            idle()
            backup.deploy(stage, changes, backup=saved)
            after = {name: fingerprint(HOME / name) for name in record}
            refresh()
            if after != before:
                write(saved / "after.json", json.dumps(after))
                # The core snapshot remains self-verifying, including the RDP receipts.
                data = backup.read(saved / "manifest.json")
                data["entries"] = backup.inventory(saved)
                backup.write(saved / "manifest.json", data)
                from core import ownership
                ownership.remember(saved, record)
                write(STATE / "last", saved.name)
            else:
                shutil.rmtree(saved)
                print("RDP is already up to date.")
        except BaseException:
            changed = [name for name in record if before[name] != fingerprint(HOME / name)]
            if changed:
                backup.deploy(saved, changed, "RDP recovery")
                refresh()
            raise


def rollback():
    if not (STATE / "last").is_file():
        raise ValueError("No RDP snapshot available")
    saved = (BACKUPS / (STATE / "last").read_text().strip()).resolve()
    if saved.parent != BACKUPS or backup.read(saved / "manifest.json")["entries"] != backup.inventory(saved):
        raise ValueError("Missing or changed RDP backup")
    after = backup.read(saved / "after.json")
    if not set(after) <= ALLOWED or not set(LAMCO) <= set(after):
        raise ValueError("Unexpected RDP backup targets")
    for name, expected in after.items():
        safe(HOME / name)
        if fingerprint(HOME / name) != expected:
            raise ValueError(f"File changed after installation: {name}")
    idle()
    changes = [name for name in after if fingerprint(saved / name) != after[name]]
    if any(LIB + "/" + slot in changes and running_compositor(slot) for slot in ("niri", "niri.alt", "niri-dpms")):
        raise ValueError("Log out before restoring the active compositor")
    backup.deploy(saved, changes, "RDP rollback")
    refresh()
    if not (HOME / LIB / ".managed").exists():
        # Biri creates this transient selector on login, not at installation.
        active = HOME / LIB / "active.kdl"
        if (
            active.is_file()
            and not active.is_symlink()
            and active.read_text().strip() in ('include "session.kdl"', 'include "privacy.kdl"')
        ):
            active.unlink()
    (STATE / "last").unlink()
    print("Restored the previous RDP configuration. Packages and firewall rules were retained.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["niri", "dpms", "biri", "keep"], default="keep")
    parser.add_argument("--distro")
    parser.add_argument("--explicit", action="store_true")
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        if args.rollback:
            rollback()
        else:
            install(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"NiriFlow RDP: {error}")
