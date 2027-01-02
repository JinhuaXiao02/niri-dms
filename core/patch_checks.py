"""Build the pinned privacy and RDP patches in scratch space, never deploy them."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.i18n import tr
from core import compatibility, plugins, resources
from modules.rdp.dpms import build

ROOT = resources.ROOT
TOOLS = ("build-lamco-disconnect.sh", "lamco-capture.py", "lamco-cursor.py",
         "lamco-desktop.py", "capture_gate.rs")
NAMES = {"niri": tr("Niri privacy"), "lamco": tr("Lamco Remote Desktop")}


def fingerprint():
    catalog = resources.catalog()
    data = {k: catalog[k].sha256 for k in ("lamco-source", *("tools/" + t for t in TOOLS))}
    data.update(build.inputs())
    for p in [Path(__file__), build.HERE / "build.py", *sorted((ROOT / ".config/niri").rglob("*.kdl"))]:
        data[str(p.relative_to(ROOT))] = resources.digest(p)
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def check_niri(work):
    out = work / "out"
    out.mkdir()
    build.compile_binary(work, out)
    binary = out / "niri-dpms"
    if not build.current(out) or subprocess.check_output([binary, "--version"], text=True).strip() != build.VERSION:
        raise ValueError(tr("Unexpected Niri patch build or version"))
    subprocess.run([binary, "validate", "-c", ROOT / ".config/niri/config.kdl"], check=True, timeout=30)


def check_lamco(work):
    for tool in TOOLS:
        resources.fetch("tools/" + tool, work / tool, local=Path.home() / plugins.CHECKOUT / "tools" / tool)
    source = resources.fetch("lamco-source")
    env = dict(os.environ, XDG_CACHE_HOME=str(work), CARGO_TARGET_DIR="target")
    subprocess.run(["bash", work / TOOLS[0], source], cwd=work, env=env, check=True)
    binary, = work.glob("dms-lamco.*/target/release/lamco-rdp-server")
    version = compatibility.baselines()["lamco-rdp-server"]
    if subprocess.check_output([binary, "--version"], text=True, timeout=15).splitlines()[0] != "lamco-rdp-server " + version:
        raise ValueError(tr("Unexpected Lamco patch version"))
    subprocess.run(["rustc", "--edition", "2024", "--test", "capture_gate.rs", "-o", "gate"],
                   cwd=work, check=True)
    subprocess.run([work / "gate"], cwd=work, check=True, timeout=30)


def run(name):
    if name not in NAMES or os.geteuid() == 0:
        raise ValueError(tr("Choose niri or lamco as a regular user"))
    os.umask(0o077)
    os.environ.setdefault("CARGO_BUILD_JOBS", "3")
    # Keep the desktop and its session bus out of the smoke tests.
    for var in ("DISPLAY", "WAYLAND_DISPLAY", "NIRI_SOCKET", "DBUS_SESSION_BUS_ADDRESS"):
        os.environ.pop(var, None)
    root = resources.cache_root().parent
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="patch-test-", dir=root) as tmp:
        if shutil.disk_usage(tmp).free < 3 * 1024**3:
            raise ValueError(tr("Patch tests require at least 3 GiB of free space"))
        (check_niri if name == "niri" else check_lamco)(Path(tmp))
    print(NAMES[name] + tr(" built and tested successfully. No files installed."))


if __name__ == "__main__":
    run(sys.argv[1])
