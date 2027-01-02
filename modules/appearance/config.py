"""Files owned by the appearance module. Never deploy over DMS or GTK settings."""
import os
import shutil
import subprocess
from core.i18n import tr

LIB = ".local/lib/niriflow/appearance"
THEME = ".local/share/themes/NiriFlow-dark"
UNIT = "niriflow-appearance.service"
SYSTEMD = ".config/systemd/user/"
TARGETS = (LIB, THEME, SYSTEMD + UNIT, SYSTEMD + "niri.service.wants/" + UNIT)


def stage_files(root, stage):
    source = root / "modules/appearance"
    for name in ("sync.py", "x11.py"):
        (stage / LIB).mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, stage / LIB / name)
    # Some distros ship GTK's dark resources but omit the Adwaita-dark alias.
    for version, resource in (("3", "Adwaita/gtk-contained-dark"), ("4", "Default/Default-dark")):
        path = stage / THEME / f"gtk-{version}.0/gtk.css"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'@import url("resource:///org/gtk/libgtk/theme/{resource}.css");\n')
    link = stage / TARGETS[-1]
    link.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source / UNIT, stage / SYSTEMD / UNIT)
    link.symlink_to("../" + UNIT)
    return TARGETS


def activate(home):
    if not shutil.which("systemctl") or not os.getenv("XDG_RUNTIME_DIR"):
        return
    ctl = ["systemctl", "--user"]
    if subprocess.run(ctl + ["is-active", "--quiet", "niri.service"], stderr=subprocess.DEVNULL).returncode:
        return
    action = "restart" if (home / SYSTEMD / UNIT).is_file() else "stop"
    if subprocess.run(ctl + [action, UNIT]).returncode:
        print(tr("Appearance sync service unchanged. Check the user journal."))
