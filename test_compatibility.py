import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import app
import compatibility as c
import management as mg
import settings as s
from web_controls import UI, Node, Renderer


def snapshot(version="1.0.64"):
    return {
        s.STATUS: {"hardware": {"platform": "RN02", "version": version}},
        s.DEV: {"list": []},
        s.WAN: {"info": {}},
        mg.MULTI: {"multiwan": {"enable": 1, "policy": {"mode": "1"}}},
        mg.PORTS: {},
        mg.WAN2: {},
        mg.RULES: {},
    }


class Compatibility(unittest.TestCase):
    def render(self, data):
        root = Node()
        ui = UI(None)
        self.router = Mock()
        client = SimpleNamespace(
            data=data,
            sections=app.App.sections,
            ui=ui,
            busy=False,
            r=self.router,
            run=lambda job, done, _: done(job()),
            card=lambda _: ui.panel(root),
        )
        client.table = lambda *args, **kwargs: app.App.table(client, *args, **kwargs)
        c.render(client)
        self.root = root
        self.draw()

    def draw(self):
        self.renderer = Renderer(False)
        self.html = self.renderer.node(self.root)

    def click(self, title):
        action = next(
            a for a in self.renderer.actions.values() if a.props["text"] == title
        )
        action.props["command"]()
        self.draw()

    def test_unknown_firmware(self):
        self.render(snapshot("1.0.65"))
        self.assertIn("Check Xiaomi for firmware", self.html)
        self.click("Show feature table")
        self.assertIn("Model or version unverified", self.html)
        self.assertIn("Read only", self.html)
        self.click("Hide feature table")
        self.assertNotIn("<table>", self.html)
        self.router.api.assert_not_called()

    def test_unverified_model_manual_check_never_installs(self):
        data = snapshot("2.0.9")
        data[s.STATUS]["hardware"]["platform"] = "AX01"
        self.render(data)
        self.router.api.assert_not_called()
        self.router.api.return_value = {"needUpdate": 1, "version": "2.0.10"}
        self.click("Check Xiaomi for firmware")
        self.router.api.assert_called_once_with(mg.CHECK)
        self.assertIn("2.0.10", self.html)
        self.assertIn("original Xiaomi interface", self.html)
        self.assertNotIn("Download and install", self.html)
        self.router.api.return_value = {"needUpdate": 1, "version": "2.0.8"}
        with self.assertRaises(ValueError):
            c.firmware_offer(self.router, data)

    def test_invalid_identity(self):
        for data in (
            {},
            snapshot("bad"),
            {s.STATUS: {"hardware": {"model": "RN02", "version": "1.0.64"}}},
        ):
            self.render(data)
            self.assertNotIn("Check Xiaomi for firmware", self.html)
            with self.assertRaises(ValueError):
                c.firmware_offer(self.router, data)
            self.router.api.assert_not_called()

    def test_policy_reasons(self):
        data = snapshot()

        def status():
            return {name: state for _, name, state in c.rows(data, app.App.sections)}

        self.assertEqual(status()["Adaptive balancing"], "Needs load balancing")
        data[mg.MULTI]["multiwan"]["policy"]["mode"] = 0
        self.assertEqual(status()["Adaptive balancing"], "Available")
        data[mg.MULTI]["multiwan"]["enable"] = 0
        self.assertEqual(status()["Failover test"], "Dual WAN is off")

    def test_explicit_check_only(self):
        self.render(snapshot())
        self.click("Show feature table")
        self.router.api.assert_not_called()
        self.router.api.return_value = {"needUpdate": 1, "version": "1.0.65"}
        self.click("Check Xiaomi for firmware")
        self.router.api.assert_called_once_with(mg.CHECK)
        self.assertIn("Firmware 1.0.65 is available", self.html)
        self.assertNotIn("Download and install", self.html)
        self.router.api.return_value = {"needUpdate": 0}
        self.click("Check Xiaomi for firmware")
        self.assertIn("no newer firmware", self.html)
        self.assertNotIn("1.0.65", self.html)
