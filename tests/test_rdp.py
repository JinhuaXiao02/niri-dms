"""Exercise the RDP control path without touching systemd or a live session."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / ".config/dms/plugins/remoteDesktop"
spec = importlib.util.spec_from_file_location("rdp", PLUGIN / "rdp.py")
rdp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rdp)


class TestRdp(unittest.TestCase):
    def setUp(self):
        self.running = False
        self.enabled = True
        self.clients = 0
        self.socket = False
        self.calls = []
        self.changes = []
        mock = patch.object(rdp, "run", side_effect=self.fake)
        mock.start()
        self.addCleanup(mock.stop)

    def fake(self, cmd, *args, **kwargs):
        self.calls.append(cmd)
        if cmd == "systemctl":
            self.assertEqual(args[0], "--user")
            if args[1] == "show":
                return (f"Id={rdp.UNIT}\nLoadState=loaded\nMainPID=123\n"
                        f"ActiveState={'active' if self.running else 'inactive'}\n"
                        f"UnitFileState={'enabled' if self.enabled else 'disabled'}\n\n"
                        f"Id={rdp.SOCKET}\nActiveState={'active' if self.socket else 'inactive'}")
            self.assertEqual(args[2:], (rdp.UNIT,))
            self.changes.append(args[1])
            if args[1] in ("start", "stop"):
                self.running = args[1] == "start"
            else:
                self.enabled = args[1] == "enable"
            return ""
        if cmd == "busctl":
            self.assertIn("--auto-start=no", args)
            if self.clients is None:
                raise RuntimeError("no dbus")
            return f'u {self.clients}\ns "[::]:3398"'
        if cmd == "ss":
            return 'LISTEN 0 128 *:1234 *:* users:(("other",pid=1234,fd=4))\nLISTEN 0 128 *:3398 *:* users:(("lamco",pid=123,fd=5))'
        if cmd == "ip":
            return json.dumps([{"ifname": name, "addr_info": [{"local": ip, "scope": "global"}]}
                               for name, ip in (("eth0", "192.0.2.1"), ("tailscale0", "192.0.2.2"))])
        self.fail(cmd)

    def test_status_does_not_start_server(self):
        self.assertFalse(rdp.dispatch("status")["running"])
        self.assertEqual(self.calls, ["systemctl"])
        self.assertFalse(self.changes)

    def test_runtime_and_login_are_independent(self):
        active = rdp.dispatch("start")
        self.assertTrue(active["listening"])
        self.assertEqual(active["endpoints"][0]["value"], "192.0.2.2:3398")
        self.assertFalse(rdp.dispatch("disable")["autostart"])
        self.assertTrue(self.running)
        self.assertFalse(rdp.dispatch("stop")["running"])
        self.assertTrue(rdp.dispatch("enable")["autostart"])
        self.assertFalse(self.running)
        self.assertEqual(self.changes, ["start", "disable", "stop", "enable"])

    def test_disconnect_requires_confirmation(self):
        self.running = True
        for self.clients in (1, None):
            self.assertTrue(rdp.dispatch("stop")["confirm"])
            self.assertFalse(self.changes)
        self.assertFalse(rdp.dispatch("confirm-stop")["running"])

    def test_socket_and_invalid_actions(self):
        self.socket = True
        for action in ("stop", "confirm-stop", "restart"):
            with self.assertRaises(ValueError):
                rdp.dispatch(action)
        self.assertFalse(self.changes)

    def test_loopback_does_not_offer_external_ips(self):
        self.assertEqual(rdp.addresses("127.0.0.1", "3389"),
                         [{"label": "仅本机", "value": "127.0.0.1:3389"}])
        self.assertFalse(self.calls)

    def test_control_center_only(self):
        manifest = json.loads((PLUGIN / "plugin.json").read_text())
        self.assertEqual(manifest["capabilities"], ["control-center"])
        settings = json.loads((ROOT / ".config/dms/settings.json").read_text())
        self.assertNotIn(manifest["id"], json.dumps(settings["barConfigs"]))
        self.assertEqual([x["id"] for x in settings["controlCenterWidgets"]].count("plugin_" + manifest["id"]), 1)


if __name__ == "__main__":
    unittest.main()
