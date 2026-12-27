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

    def test_band_choice(self):
        wifi = {"bsd": 0, "info": [RADIO, dict(RADIO, ssid="Fast")]}
        self.assertEqual(qr.band(wifi, 0), "2.4 GHz")
        self.assertEqual(qr.band(wifi, 1), "5 GHz")
        self.assertEqual(qr.band(dict(wifi, bsd=1), 1), "Shared 2.4 + 5 GHz")
        self.assertEqual(qr.band({"info": [RADIO]}, 0), "Wi-Fi")
        self.assertEqual(qr.band({"info": [dict(RADIO, status=0), RADIO]}, 1), "5 GHz")
        router = Mock()
        router.api.return_value = {"info": [RADIO, RADIO]}
        with self.assertRaisesRegex(ValueError, "Network changed"):
            qr.fetch(router, 0, qr.network(RADIO), "2.4 GHz")

    def test_join_5ghz(self):
        root = Node(None)
        ui = UI(Mock())
        wifi = {"bsd": 0, "info": [RADIO, dict(RADIO, ssid="Fast")]}
        app = SimpleNamespace(
            ui=ui,
            r=Mock(),
            card=lambda title: root,
            data={s.STATUS: HW, s.WIFI: wifi},
            run=lambda job, done, msg: done(job()),
        )
        app.r.api.return_value = wifi
        qr.render(app)
        view = Renderer(False)
        markup = view.node(root)
        self.assertIn("Show Wi-Fi QR · 2.4 GHz", markup)
        self.assertIn("Show Wi-Fi QR · 5 GHz", markup)
        list(view.actions.values())[1].props["command"]()
        app.r.api.assert_called_once_with(s.WIFI)
        self.assertIn("5 GHz · Fast", Renderer(False).node(root))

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
        markup = view.node(root)
        self.assertEqual(markup.count("Show Wi-Fi QR"), 1)
        self.assertIn("Shared 2.4 + 5 GHz", markup)
        self.assertIn("use separate names", markup)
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
