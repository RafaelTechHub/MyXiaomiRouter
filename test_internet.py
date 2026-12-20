"""Internet page regression. A partial response cannot hide the second uplink."""

import unittest
from unittest.mock import Mock
import app
import management as m
import settings as s
from web_screens import BrowserScreens
from web_controls import Renderer


def partial():
    return {
        s.STATUS: {"hardware": {"platform": "RN02", "version": "1.0.64"}},
        m.MULTI: {"multiwan": {"enable": 1}},
        s.WAN: {"info": {"ipv4": "192.0.2.9", "details": None, "ipv6_info": []}},
        m.WAN2: {
            "info": {
                "status": "1",
                "details": {"wanType": "dhcp", "dns": ["8.8.8.8", "8.8.4.4"]},
                "ipv4": [{"ip": "198.51.100.9"}],
                "ipv6_info": {"up": "0"},
            }
        },
    }


class Internet(unittest.TestCase):
    def check_page(self, text):
        for value in (
            "WAN1 connection",
            "192.0.2.9",
            "WAN2 connection",
            "198.51.100.9",
            "8.8.8.8, 8.8.4.4",
            "Offline",
        ):
            self.assertIn(value, text)
        self.assertNotIn("Some settings are unavailable", text)

    def test_desktop(self):
        ui = app.App()
        self.addCleanup(ui.destroy)
        ui.withdraw()
        ui.dashboard((Mock(host="192.168.31.1"), partial()))
        ui.show("Internet")

        def labels(parent):
            for child in parent.winfo_children():
                if isinstance(child, app.tk.Label):
                    yield child.cget("text")
                yield from labels(child)

        self.check_page(" ".join(labels(ui.body)))

    def test_browser(self):
        ui = BrowserScreens(Mock(host="192.168.31.1"), "192.168.31.50")
        self.addCleanup(ui.close)
        ui.loaded(partial())
        ui.show("Internet")
        self.check_page(Renderer(False).node(ui.body))

    def test_variants(self):
        for raw in (
            None,
            {},
            [],
            {"info": None},
            {"info": {"ipv4": [None], "ipv6_info": None, "status": "pending"}},
        ):
            self.assertEqual(s.wan_summary(raw)["Link"], "Unknown")
        reply = {
            "info": {"ipv4": {"ip": "192.0.2.11", "gateway": "192.0.2.1"}, "status": 0}
        }
        self.assertEqual(s.wan_summary(reply)["Gateway"], "192.0.2.1")
        self.assertEqual(s.wan_summary(reply)["Link"], "Disconnected")
