from unittest import TestCase
from unittest.mock import Mock, patch

import app
import management as mg
import network_setup as setup
from settings import STATUS

HOST = "192.168.31.1"
MESH = {
    "graph": {
        "hardware": "RN02",
        "onlines": 0,
        "leafs": [
            {
                "ip": "192.168.31.2",
                "locale": "Hall",
                "link_type": "wired",
                "leafs": [{"ip": "192.168.31.3", "link_type": "wireless", "signal": 2}],
            },
            {"locale": "Office", "link_type": "unknown", "signal": -62},
        ],
    }
}
AP = {
    "ssid": "Home &amp; office",
    "encryption": "WPA2",
    "enctype": "AES",
    "bandwidth": 80,
    "channel": 36,
    "band": "5G",
    "signal": 80,
}
SCAN = {"list": [dict(AP, band="2.4G", signal=44, channel=6), AP, {"ssid": ""}]}


def router():
    r = Mock(prefix="/test")
    r.request.return_value = '<input value="0" id="currentnetmode">'
    responses = {
        STATUS: {"hardware": {"platform": "RN02", "version": "1.0.64"}},
        mg.MULTI: {"multiwan": {"enable": 0}},
        mg.N + "wifi_list": SCAN,
    }
    r.api.side_effect = lambda path, *args: responses.get(path, {})
    return r


class NetworkSetup(TestCase):
    def test_mesh(self):
        nodes = setup.topology(MESH, HOST)
        self.assertEqual([x["parent"] for x in nodes], [None, 0, 1, 0])
        self.assertEqual(nodes[0]["ip"], HOST)
        self.assertEqual(nodes[0]["clients"], 0)
        self.assertEqual(nodes[1]["link"], "Ethernet")
        self.assertIn("Strong", nodes[2]["link"])
        self.assertIn("-62", nodes[3]["link"])
        self.assertFalse(setup.topology(dict(MESH, show="0"), HOST))

    def test_picker_preserves_radio(self):
        r = router()
        rows = mg.nearby_networks(r)
        self.assertEqual([x["channel"] for x in rows], [36, 6])
        mg.change_mode(
            r,
            0,
            1,
            "Home & office",
            "test-key",
            rows[0],
            ("Other", "psk2", "more-test"),
        )
        r.api.assert_called_with(
            "xqnetwork/set_wifi_ap",
            {
                "ssid": "Home & office",
                "password": "test-key",
                "encryption": "WPA2",
                "enctype": "AES",
                "channel": 36,
                "bandwidth": 80,
                "band": "5G",
                "nssid": "Other",
                "nencryption": "psk2",
                "npassword": "more-test",
            },
        )

    def test_dual_blocks_picker(self):
        r = router()
        r.api.side_effect = [{"multiwan": {"enable": 1}}]
        with self.assertRaises(ValueError):
            mg.nearby_networks(r)
        r.api.assert_called_once_with(mg.MULTI)

    def test_open_and_manual(self):
        self.assertEqual(
            setup.wifi_payload("Hidden", "test-pass"),
            {"ssid": "Hidden", "password": "test-pass"},
        )
        result = setup.wifi_payload(
            "Public", "", open_network=True, local=("Guest", "none", "discarded")
        )
        self.assertEqual(result["encryption"], "NONE")
        self.assertNotIn("npassword", result)
        for args in [
            ("Public", "test-pass", {"ssid": "Public", "encryption": "NONE"}),
            ("Hidden", ""),
            ("a" * 33, "test-key"),
            ("different", "test-key", AP),
            ("Hidden", "test-pass", None, ("", "psk2", "test-key")),
        ]:
            with self.assertRaises(ValueError):
                setup.wifi_payload(*args)


class Forms(TestCase):
    def setUp(self):
        self.ui = app.App()
        self.ui.withdraw()
        self.addCleanup(self.ui.destroy)
        self.ui.r = router()
        self.ui.run = lambda job, done, *_: done(job())
        self.errors = []
        self.ui.report_callback_exception = lambda *e: self.errors.append(e[1])
        self.box = app.panel(self.ui)

    def controls(self, kind):
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, kind):
                    yield c
                yield from walk(c)

        return list(walk(self.box))

    def click(self, title):
        next(
            b for b in self.controls(app.tk.Button) if b.cget("text") == title
        ).invoke()
        self.ui.update()
        self.assertFalse(self.errors)

    @patch("profiles.device_names", return_value={"AA:BB:CC:DD:EE:FF": "Office"})
    def test_connected_nodes(self, _):
        self.ui.card = lambda name: self.box
        self.ui.body = self.box
        self.ui.canvas = app.tk.Canvas(self.ui)
        self.ui.edit_device_name = Mock()
        device = {"name": "PC", "mac": "AA:BB:CC:DD:EE:FF", "type": 3, "online": 1}
        self.ui.data = {app.DEV: {"list": [device]}}
        app.connections.diagram(self.ui)
        self.click("5 GHz (1)")
        self.click("Office\nNo address\n5 GHz")
        self.click("Edit device name")
        self.ui.edit_device_name.assert_called_once_with(device)

    def test_map(self):
        self.ui.draw_topology(self.box, setup.topology(MESH, HOST))
        canvas = self.controls(app.tk.Canvas)[0]
        self.assertTrue(canvas.find_withtag("router3"))
        self.click("Collapse")
        self.assertFalse(canvas.find_withtag("router3"))
        self.click("Expand")
        self.assertTrue(canvas.find_withtag("router3"))
        self.ui.draw_topology(self.box, [])
        self.assertFalse(self.controls(app.tk.Canvas))

    @patch("app.messagebox.showwarning")
    @patch("app.messagebox.askokcancel", return_value=False)
    def test_form(self, confirm, warn):
        self.ui.mode_form(self.box, 0)
        self.click("Find networks")
        table = self.controls(app.ttk.Treeview)[0]
        self.assertEqual(len(table.get_children()), 2)
        table.selection_set("1")
        self.ui.update()
        combos = self.controls(app.ttk.Combobox)
        entries = [w for w in self.controls(app.ttk.Entry) if type(w) == app.ttk.Entry]
        entries[1].insert(0, "test-key")
        self.click("Change operating mode")
        warn.assert_not_called()
        confirm.assert_called_once()
        self.assertIn("Home & office", confirm.call_args.args[1])
        combos[1].set("Enter manually")
        self.assertEqual(entries[1].get(), "")
        combos[2].set("Open")
        self.assertFalse(entries[1].master.winfo_manager())
        combos[2].set("Password")
        self.assertTrue(entries[1].master.winfo_manager())
        combos[3].set("Customize")
        combos[4].set("Open")
        self.assertFalse(entries[3].master.winfo_manager())
        self.assertTrue(entries[2].master.master.winfo_manager())
        combos[0].set("Wired access point")
        self.ui.update()
        self.assertFalse(self.controls(app.ttk.Treeview))
        self.assertFalse(self.errors)
        self.assertFalse(
            any("set_wifi_ap" in str(call) for call in self.ui.r.api.call_args_list)
        )
