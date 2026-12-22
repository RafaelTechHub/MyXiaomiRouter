import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import settings as s
import wifi_qr as qr
from test_router import HW, RADIO
from web_controls import UI, Node, Renderer


class WifiQR(unittest.TestCase):
    def test_payload(self):
        self.assertEqual(
            qr.payload('a,b;:"\\', "password", "WPA", True),
            r"WIFI:T:WPA;S:a\,b\;\:\"\\;P:password;H:true;;",
        )
        self.assertEqual(
            qr.payload("Guest", "ignore", "nopass"), "WIFI:T:nopass;S:Guest;;"
        )
        with self.assertRaises(ValueError):
            qr.payload("Cafe", "short", "SAE")

    def test_live_recheck(self):
        router = Mock()
        for x in (
            dict(RADIO, password="********"),
            dict(RADIO, ssid="different"),
            dict(RADIO, status=0),
        ):
            router.api.return_value = {"info": [x]}
            with self.assertRaises(ValueError):
                qr.fetch(router, 0, qr.network(RADIO))

    def test_share_and_hide(self):
        root = Node(None)
        ui = UI(Mock())
        app = SimpleNamespace(
            ui=ui,
            r=Mock(),
            card=lambda title: root,
            data={s.STATUS: HW, s.WIFI: {"info": [RADIO, RADIO]}},
            run=lambda job, done, msg: done(job()),
        )
        app.r.api.return_value = app.data[s.WIFI]
        qr.render(app)
        view = Renderer(False)
        self.assertEqual(view.node(root).count("Show Wi-Fi QR"), 1)
        app.r.api.assert_not_called()
        next(iter(view.actions.values())).props["command"]()
        view = Renderer(False)
        markup = view.node(root)
        self.assertIn("<svg", markup)
        self.assertNotIn(RADIO["password"], markup)
        next(iter(view.actions.values())).props["command"]()
        self.assertNotIn("<svg", Renderer(False).node(root))

    def test_guest(self):
        root = Node(None)
        ui = UI(Mock())
        ui.owner.dialog.return_value = "guest123"
        app = SimpleNamespace(
            ui=ui,
            r=Mock(),
            card=lambda title: root,
            data={},
            submit=lambda p, t, f: ui.button(p, t, f),
        )
        qr.render(app)
        view = Renderer(False)
        view.node(root)
        next(iter(view.actions.values())).props["command"]()
        view = Renderer(False)
        view.node(root)
        next(iter(view.fields.values())).var.set("Visitor")
        next(iter(view.actions.values())).props["command"]()
        self.assertIn("<svg", Renderer(False).node(root))
        app.r.api.assert_not_called()
