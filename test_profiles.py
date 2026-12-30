import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import app
import management as m
import profiles as p
import settings as s

KNOWN = {s.STATUS: {"hardware": {"platform": "RN02", "version": "1.0.64"}}}
OTHER = {s.STATUS: {"hardware": {"platform": "Other", "version": "2.0"}}}
IP = "192.168.1.1"


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "routers.json"
        self.enterContext(patch.object(p, "location", return_value=self.path))

    def ui(self):
        ui = app.App()
        ui.withdraw()
        self.addCleanup(ui.destroy)
        return ui

    def test_local_wan_names(self):
        p.name_wan(IP,"WAN1"," Fiber ")
        p.name_wan(IP,"WAN2","Cable")
        self.assertEqual(p.wan_label(IP,"WAN1"), "WAN1 · Fiber")
        self.assertEqual(p.wan_label("192.168.2.1","WAN1"), "WAN1")
        with self.assertRaises(ValueError):
            p.name_wan(IP,"WAN1","x"*25)
        p.name_wan(IP,"WAN1","")
        self.assertEqual(p.wan_label(IP,"WAN1"), "WAN1")
        self.assertEqual(p.wan_label(IP,"WAN2"), "WAN2 · Cable")

    def test_roundtrip(self):
        p.update(IP, p.profile("Home", True))
        p.update("10.0.0.1", p.profile("Office", False))
        p.update(IP, p.profile("Casa", False))
        self.assertEqual(len(p.read()), 2)
        self.assertEqual(p.read()[IP], {"name": "Casa", "https": False})
        p.update(IP, None)
        self.assertEqual(list(p.read()), ["10.0.0.1"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            p.update("8.8.8.8", p.profile("Home", True))
        self.path.write_text("broken")
        with self.assertRaises(ValueError):
            p.update(IP, p.profile("Home", True))
        self.assertEqual(self.path.read_text(), "broken")

    def test_selection(self):
        p.update(IP, p.profile("Home", True))
        p.update("10.0.0.1", p.profile("Office", False))
        ui = self.ui()
        ui.selector.current(1)
        ui.select_profile()
        self.assertTrue(ui.secure.get())
        ui.pw.set("placeholder")
        ui.remember.set(True)
        ui.selector.current(2)
        ui.select_profile()
        self.assertFalse(ui.remember.get())
        self.assertEqual(ui.pw.get(), "")
        self.assertEqual(ui.host.get(), "10.0.0.1")
        self.assertNotIn("placeholder", self.path.read_text())

    def test_compatibility(self):
        r = Mock(host=IP)
        data = {
            **OTHER,
            s.WIFI: {"info": [{"ssid": "Sample", "password": "private"}]},
            s.DEV: {"list": []},
            s.WAN: {"info": {"ip": "1.2.3.4"}},
            s.BIND: {"list": []},
            s.DHCP: {"info": {"start": 1}},
        }
        r.api.side_effect = lambda path: data[path]
        d = s.snapshot(r)
        self.assertNotIn("private", repr(d))
        self.assertEqual(r.api.call_count, 7)
        ui = self.ui()
        ui.dashboard((r, d))
        self.assertEqual(
            set(ui.links),
            {"Overview", "Network health", "Devices", "Wireless", "Internet", "DHCP", "Reservations"},
        )
        for t in ui.links:
            ui.show(t)
        with patch.object(ui, "firmware") as firmware:
            ui.show("Firmware")
            firmware.assert_not_called()
        ui.loaded(OTHER)
        self.assertEqual(list(ui.links), ["Overview", "Network health"])
        ui.login()
        r.session.close.assert_called_once()
        self.assertEqual(ui.data, {})

    def test_versions(self):
        self.assertEqual(s.identity(OTHER), ("Other", "2.0"))
        for hw in (
            {},
            {"platform": "RN02", "version": "1.0.65"},
            {"model": "RN02", "version": "1.0.64"},
        ):
            data = {s.STATUS: {"hardware": hw}, m.MULTI: {}, m.PORTS: {}}
            self.assertFalse(s.validated(data))
            self.assertEqual(p.menu(data), {"Overview", "Network health"})

    def test_multilink(self):
        data = {
            **KNOWN,
            m.MULTI: {"multiwan": {"enable": 1, "policy": {"mode": 0}}},
            m.PORTS: {},
            s.WAN: {},
            m.WAN2: {},
            m.RULES: {},
        }
        self.assertIn("Adaptive balancing", p.menu(data))
        data[m.MULTI]["multiwan"]["policy"]["mode"] = 1
        self.assertNotIn("Adaptive balancing", p.menu(data))
        self.assertIn("Failover test", p.menu(data))
        data[m.MULTI]["multiwan"]["enable"] = 0
        self.assertNotIn("Failover test", p.menu(data))
        self.assertIn("Multi-WAN", p.menu(data))
