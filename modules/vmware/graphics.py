"""Read vmwgfx's 3D capability without starting a session or taking DRM master."""
import fcntl
import os
from pathlib import Path
import struct
import sys


def has_3d(device):
    # Linux vmwgfx_drm.h: DRM_IOCTL_VMW_GET_PARAM, DRM_VMW_PARAM_3D.
    # drm_vmw_getparam_arg is { __u64 value; __u32 param; __u32 pad64; }.
    with device.open("r+b", buffering=0) as render:
        result = fcntl.ioctl(render, 0xC0106440, struct.pack("=QII", 0, 2, 0))
    return bool(struct.unpack("=QII", result)[0])


def check(sysfs=Path("/sys/class/drm"), dev=Path("/dev/dri")):
    english = os.environ.get("NIRIFLOW_INSTALL_LANG") == "en"
    status = []
    for node in sysfs.glob("renderD*"):
        if (node / "device/driver").resolve().name != "vmwgfx":
            continue
        try:
            status.append(has_3d(dev / node.name))
        except OSError:
            status.append(None)
    if True in status:
        print("VMware 3D acceleration enabled." if english else "VMware 3D 加速已启用。")
        return 0
    if not status or None in status:
        print("Cannot verify VMware 3D support. Check display settings and drivers." if english else
              "无法确认 VMware 3D 能力，请检查显卡驱动及虚拟机显示设置。", file=sys.stderr)
        return 2
    print("VMware 3D acceleration is off. Niri and the login screen may be blank. "
          "Shut down the VM and enable Accelerate 3D graphics in Display settings." if english else
          "检测到 VMware 3D 加速已关闭，Niri 和登录界面可能黑屏。"
          "请先关机，在虚拟机设置的「显示器」中开启「加速 3D 图形」，再开机安装。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(check())
