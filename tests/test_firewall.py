"""No real sudo or network operations. Exercise both firewall backends."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/rdp"))
import firewall as fw


def interface(dev, ip, prefix):
    return {"ifname": dev, "addr_info": [{"local": ip, "prefixlen": prefix, "scope": "global"}]}


class FirewallTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.added = set()
        self.ufw = []
        self.routes = [{"dev": "ens160"}]
        self.devices = [interface("ens160", "192.168.47.23", 24),
                        interface("docker0", "172.17.0.1", 16),
                        interface("tailscale0", "100.65.16.7", 32)]
        mocked = patch.object(fw, "run", self.command)
        mocked.start()
        self.addCleanup(mocked.stop)
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def command(self, *cmd):
        self.calls.append(cmd)
        if cmd[:2] == ("ip", "-j"):
            return json.dumps(self.routes if "route" in cmd else self.devices)
        self.assertEqual(cmd[0], "sudo")
        if cmd[1] == "ufw":
            if cmd[2:] == ("show", "added"):
                return "\n".join(self.ufw)
            if cmd[2:] == ("status",):
                return "Status: active"
            self.assertEqual(cmd[2], "allow")
            self.ufw.append(" ".join(cmd[1:]))
            return "ok"
        self.assertEqual(cmd[1], "firewall-cmd")
        arg = cmd[-1]
        if arg == "--get-default-zone":
            return "public"
        if arg.startswith("--get-zone-of-interface="):
            return "vpn" if arg.endswith("tailscale0") else "work"
        if arg == "--list-all":
            return "ports: 3389/tcp"
        rule = (cmd[2], "--permanent" in cmd, arg.split("-", 3)[-1])
        if arg.startswith("--query-"):
            if rule not in self.added:
                raise subprocess.CalledProcessError(1, cmd, output="no")
            return "yes"
        self.assertTrue(arg.startswith("--add-"))
        self.added.add(rule)
        return "ok"

    def test_default_and_noninteractive_keep_policy(self):
        with patch.object(fw.os, "geteuid", return_value=1000), patch.object(sys, "argv", ["fw"]), \
                patch.object(sys.stdin, "isatty", return_value=False):
            fw.main()
        self.assertEqual(self.calls, [])
        with patch("builtins.input", return_value=""):
            fw.apply("firewalld", fw.choose())
        self.assertEqual(self.calls, [])

    def test_menu(self):
        for answer, source in [("1", "keep"), ("3", "lan"), ("4", "tailscale"), ("5", "all")]:
            with patch("builtins.input", return_value=answer):
                self.assertEqual(fw.choose(), source)
        with patch("builtins.input", side_effect=["2", "192.168.47.1"]):
            self.assertEqual(fw.choose(), "192.168.47.1/32")
        with patch("builtins.input", side_effect=["2", "all"]), self.assertRaises(ValueError):
            fw.choose()

    def test_firewalld_ip_is_persistent_and_idempotent(self):
        fw.apply("firewalld", "192.168.47.1")
        self.assertEqual(len(self.added), 2)
        self.assertEqual({perm for _, perm, _ in self.added}, {True, False})
        for zone, _, option in self.added:
            self.assertEqual(zone, "--zone=public")
            self.assertIn('source address="192.168.47.1/32"', option)
            self.assertIn('port="3389" protocol="tcp" accept', option)
        self.calls.clear()
        fw.apply("firewalld", "192.168.47.1")
        self.assertFalse(any("--add-" in c[-1] for c in self.calls))
        self.added = {r for r in self.added if r[1]}
        fw.apply("firewalld", "192.168.47.1")
        self.assertEqual(len([c for c in self.calls if "--add-" in c[-1]]), 1)

    def test_lan_excludes_non_default_interfaces(self):
        fw.apply("firewalld", "lan")
        self.assertTrue(all(z == "--zone=work" and "192.168.47.0/24" in o for z, _, o in self.added))
        fw.apply("ufw", "lan")
        self.assertEqual(self.ufw, ["ufw allow in proto tcp from 192.168.47.0/24 to any port 3389"])
        self.devices = [interface("ens160", "198.51.100.5", 24)]
        with self.assertRaises(ValueError):
            fw.apply("ufw", "lan")

    def test_tailscale_scope_and_existing_ufw_comments(self):
        fw.apply("firewalld", "tailscale")
        self.assertEqual(len(self.added), 2)
        for zone, _, option in self.added:
            self.assertEqual(zone, "--zone=vpn")
            self.assertIn('source address="100.64.0.0/10"', option)
            self.assertIn('destination address="100.65.16.7"', option)
        self.ufw = ["ufw allow in on tailscale0 to any port 3389 proto tcp comment 'existing'"]
        fw.apply("ufw", "tailscale")
        self.assertEqual(len(self.ufw), 1)
        self.devices = []
        with self.assertRaises(ValueError):
            fw.apply("firewalld", "tailscale")

    def test_all_tcp_only(self):
        fw.apply("firewalld", "all", "home")
        self.assertEqual(self.added, {("--zone=home", p, "port=3389/tcp") for p in (True, False)})
        fw.apply("ufw", "all")
        self.assertEqual(self.ufw, ["ufw allow 3389/tcp"])

    def test_invalid_and_query_failure_never_open(self):
        for bad in ["", "0.0.0.0/0", "::/0", "127.0.0.1", "bad", "192.168.1.7/24", "--add-service=ssh"]:
            with self.assertRaises(ValueError):
                fw.apply("firewalld", bad)
        self.assertFalse(self.added)
        with patch.object(fw, "run", side_effect=subprocess.CalledProcessError(1, "sudo", output="")) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                fw.apply("firewalld", "all", "public")
            self.assertEqual(run.call_count, 1)

    def test_interactive_retry_and_cancel(self):
        with patch.object(fw.os, "geteuid", return_value=1000), patch.object(sys, "argv", ["fw"]), \
                patch.object(sys.stdin, "isatty", return_value=True), patch.object(fw.shutil, "which", return_value="ok"), \
                patch.object(fw, "manager", return_value="firewalld"), contextlib.redirect_stderr(io.StringIO()), \
                patch("builtins.input", side_effect=["2", "wrong", ""]):
            fw.main()
        self.assertFalse(self.added)
        self.assertFalse(self.ufw)

    def test_unbound_interface_uses_default_zone(self):
        with patch.object(fw, "run", side_effect=[
            subprocess.CalledProcessError(1, "firewall-cmd", output="no zone"), "public"
        ]):
            self.assertEqual(fw.zone_for("ens160"), "public")

    def test_no_firewall_and_conflict(self):
        with patch.object(fw.shutil, "which", return_value=None):
            self.assertIsNone(fw.manager())
        with patch.object(fw.shutil, "which", return_value="installed"), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
                self.assertRaises(ValueError):
            fw.manager()


if __name__ == "__main__":
    unittest.main()
