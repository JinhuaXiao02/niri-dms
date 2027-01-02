"""Refresh an idle, already-running Lamco listener after its only output changes."""
import json
import os
import re
import selectors
import subprocess
import sys
import time
from pathlib import Path

UNIT = "app-io.lamco.rdp-server.service"
BUS = "io.lamco.RdpServer"
EVENTS = "DMS capture: tracking connector|DMS capture: output removed|wl_output global"
BINARY = Path.home() / ".local/lib/dms-lamco-1.4.6/lamco-rdp-server"
NIRI = Path.home() / ".local/lib/niriflow/rdp-privacy/niri-dpms"
ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)


def run(*args):
    return subprocess.run(args, text=True, capture_output=True, timeout=4,
                          check=True).stdout.strip()


def service():
    data = dict(row.split("=", 1) for row in run(
        "systemctl", "--user", "show", UNIT, "-p", "MainPID,ActiveState,InvocationID"
    ).splitlines())
    pid, token = int(data["MainPID"]), data["InvocationID"]
    if data["ActiveState"] != "active" or pid <= 1 or not re.fullmatch("[0-9a-f]{32}", token):
        return None
    if not BINARY.samefile(f"/proc/{pid}/exe"):
        return None
    return pid, token


def outputs():
    sock = os.environ.get("NIRI_SOCKET", "")
    match = re.search(r"\.(\d+)\.sock$", sock)
    if not match or not NIRI.samefile(f"/proc/{match[1]}/exe"):
        return set()
    items = json.loads(run(NIRI, "msg", "-j", "outputs"))
    return {item["name"] for item in items.values() if item["current_mode"] is not None
            and item["logical"] is not None}


def journal(identity):
    pid, token = identity
    return run("journalctl", "--user", "-b", "--no-pager", "--output=cat",
               f"_SYSTEMD_INVOCATION_ID={token}", f"_PID={pid}",
               "--grep=DMS capture: tracking connector|DMS capture: output removed")


def stale(log, target):
    text = re.sub(r"\x1b\[[0-9;]*m", "", log)
    tracked = dict(re.findall(r"DMS capture: tracking connector, node_id: (\d+), name: ([\w.-]+), generation:", text))
    removed = set(re.findall(r"DMS capture: output removed, blocking stale frames and input, node: (\d+),", text))
    return bool(tracked) and any(name != target and node in removed for node, name in tracked.items())


def idle(identity):
    pid, _ = identity
    def bus(*args):
        return run("busctl", "--user", "--auto-start=no", "call", *args)
    if bus("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
           "GetConnectionUnixProcessID", "s", BUS) != f"u {pid}":
        return False
    manager = BUS, "/io/lamco/RdpServer", BUS + ".Manager"
    if not re.fullmatch(r"tb \d+ false", bus(*manager, "NiriFlowDesktop")):
        return False
    if bus(*manager, "GetConnections") != "a(ssst) 0":
        return False
    # Also avoid interrupting clients which have not completed the handshake.
    if f"pid={pid}," not in run("ss", "-Hltpn", "( sport = :3389 )"):
        return False
    return not run("ss", "-Htn", "state", "connected", "exclude", "time-wait", "( sport = :3389 )")


def restart():
    # Never start a stopped listener or replace a queued stop job.
    run("systemctl", "--user", "--job-mode=fail", "try-restart", UNIT)


def candidate():
    identity = service()
    if not identity:
        return None
    active = outputs()
    if len(active) != 1:
        return None
    target, = active
    if not stale(journal(identity), target):
        return None
    return identity, target


class Refresh:
    def __init__(self):
        self.last = float("-inf")
        self.attempt = None

    def check(self):
        plan = candidate()
        if not plan or self.attempt == plan:
            return None
        remaining = 12 - (time.monotonic() - self.last)
        if remaining > 0:
            return remaining
        identity, target = plan
        if not idle(identity):
            return 2
        time.sleep(.6)
        if plan != candidate() or not idle(identity) or service() != identity:
            return 2
        self.last = time.monotonic()
        self.attempt = plan
        restart()
        print(f"Refreshed idle Lamco for {target}", flush=True)
        return None


def main():
    if sys.argv[1:] == ["check"]:
        identity = service()
        if not identity:
            print("no matching listener")
            return
        log = journal(identity)
        print("active", sorted(outputs()), "tracking", "tracking connector" in log,
              "idle", idle(identity), "needs refresh", bool(candidate()))
        return
    if sys.argv[1:]:
        raise SystemExit(2)
    job = Refresh()
    # Sleep on connector events. A pending change is rechecked after the
    # last client has left, even if no further connector events arrive.
    cmd = ["journalctl", "--user", "-b", "-u", UNIT, "--follow", "--no-pager",
           "--output=cat", "--lines=1", "--grep=" + EVENTS]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as reader, selectors.DefaultSelector() as sel:
        sel.register(reader.stdout, selectors.EVENT_READ)
        delay = 2
        failures = 0
        while True:
            if sel.select(delay):
                if not os.read(reader.stdout.fileno(), 65536):
                    raise SystemExit(1)
                delay, failures = 2, 0
                continue
            try:
                delay, failures = job.check(), 0
            except ERRORS:
                failures += 1
                delay = 3 if failures < 4 else None
                if failures == 4:
                    print("Could not verify the output or idle state, no further action until hotplug", flush=True)


if __name__ == "__main__":
    main()
