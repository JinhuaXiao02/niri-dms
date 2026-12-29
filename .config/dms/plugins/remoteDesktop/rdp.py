"""Small, unprivileged bridge from DMS to the current user's Lamco service."""
import ipaddress
import json
import os
import subprocess
import sys

UNIT = "app-io.lamco.rdp-server.service"
SOCKET = UNIT.removesuffix(".service") + ".socket"


def run(*cmd, timeout=4):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                            env={**os.environ, "LC_ALL": "C"})
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:220] or "命令执行失败")
    return result.stdout.strip()


def addresses(host, port):
    if host not in ("*", "::", "0.0.0.0"):
        label = "仅本机" if ipaddress.ip_address(host).is_loopback else "指定地址"
        return [{"label": label, "value": f"[{host}]:{port}" if ":" in host else f"{host}:{port}"}]
    entries = []
    for dev in json.loads(run("ip", "-j", "-4", "address", "show", "up")):
        name = dev["ifname"]
        if name.startswith(("lo", "docker", "veth", "virbr", "br-", "vnet")):
            continue
        for info in dev.get("addr_info", []):
            if info.get("scope") == "global":
                label = "Tailscale" if name == "tailscale0" else name
                entries.append({"label": label, "value": f"{info['local']}:{port}"})
    return sorted(entries, key=lambda e: e["label"] != "Tailscale")


def status():
    fields = "Id,LoadState,UnitFileState,ActiveState,MainPID"
    props = run("systemctl", "--user", "show", "-p", fields, UNIT, SOCKET)
    units = {}
    for block in props.split("\n\n"):
        attrs = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        units[attrs.get("Id")] = attrs
    service = units.get(UNIT, {})
    active = service.get("ActiveState")
    loaded = service.get("LoadState") == "loaded"
    running = active == "active"
    socket = units.get(SOCKET, {}).get("ActiveState") == "active"
    result = dict(available=loaded, running=running, socket=socket, listening=False,
                  autostart=service.get("UnitFileState") == "enabled",
                  pending=active in ("activating", "deactivating", "reloading"),
                  failed=active == "failed", clients=-1, endpoints=[], listen="")
    if not running:
        return result
    # Never let a read-only probe start the server via D-Bus activation.
    try:
        data = run("busctl", "--user", "--auto-start=no", "get-property",
                   "io.lamco.RdpServer", "/io/lamco/RdpServer",
                   "io.lamco.RdpServer.Manager", "ActiveConnections", "ListenAddress")
        count, addr = data.splitlines()
        result.update(clients=int(count.split()[1]), listen=json.loads(addr[2:]))
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired):
        pass
    pid = int(service.get("MainPID", 0))
    try:
        rows = run("ss", "-Hlnpt").splitlines()
        local = next((r.split()[3] for r in rows if pid and f"pid={pid}," in r), "")
        if local:
            host, port = local.rsplit(":", 1)
            result.update(listening=True, listen=local)
            result["endpoints"] = addresses(host.strip("[]"), port)
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired):
        result["warning"] = "无法读取监听地址，请检查 iproute2"
    return result


def dispatch(action):
    before = status()
    if action == "status":
        return before
    if action not in ("start", "stop", "confirm-stop", "enable", "disable"):
        raise ValueError("不支持的操作")
    if not before["available"] or before["pending"]:
        raise ValueError("请检查 Lamco 服务是否已安装或正在切换")
    if action in ("stop", "confirm-stop"):
        if before["socket"]:
            raise ValueError("按需启动套接字仍在监听，请先检查 Lamco socket")
        if before["clients"] != 0 and before["running"] and action == "stop":
            return dict(before, confirm=True)
        action = "stop"
    run("systemctl", "--user", action, UNIT, timeout=20)
    after = status()
    field = "running" if action in ("start", "stop") else "autostart"
    if after[field] != (action in ("start", "enable")):
        after["error"] = "状态未按预期改变，请检查 Lamco 用户服务"
    return after


if __name__ == "__main__":
    try:
        print(json.dumps(dispatch(sys.argv[1]), ensure_ascii=False))
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
