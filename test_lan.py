import re
import sys
import unittest
from unittest.mock import Mock, patch

import lan
import settings as s

HOST = "192.168.31.50"
IP = "192.168.31.1"
URL = "https://" + HOST + ":8443"


class LauncherTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows launcher")
    def test_copy_pairing_code(self):
        import tkinter as tk
        from tkinter import ttk

        server = Mock(bind_addr=(HOST, 8443))
        server.wsgi_app.shutdown.return_value = []
        server.wsgi_app.printer_watches = {}

        def check(root):
            root.withdraw()
            self.addCleanup(root.destroy)
            # The mocked event loop exits before the clipboard reset callback.
            self.addCleanup(lambda: [root.after_cancel(job) for job in root.tk.call("after", "info")])

            def buttons(widget):
                for child in widget.winfo_children():
                    if isinstance(child, ttk.Button):
                        yield child
                    yield from buttons(child)

            controls = {b.cget("text"): b for b in buttons(root)}
            copy = controls["Copy pairing code"]
            toggle = controls["Start HTTPS sharing"]
            with (
                patch.object(root, "clipboard_clear") as clear,
                patch.object(root, "clipboard_append") as append,
            ):
                copy.invoke()
                append.assert_not_called()
                toggle.invoke()
                copy.invoke()
                clear.assert_called_once()
                append.assert_called_once_with("test-code")
                self.assertEqual(copy.cget("text"), "Copied!")
                toggle.invoke()
                self.assertFalse(copy.master.master.winfo_manager())

        with (
            patch.object(tk.Tk, "mainloop", check),
            patch.object(lan, "lan_addresses", return_value=[HOST]),
            patch.object(
                lan, "start_service", return_value=(server, "test-code", "00" * 32)
            ),
        ):
            lan.main()

    def test_qr_only_encodes_selected_url(self):
        with patch.object(lan.segno, "make_qr", wraps=lan.segno.make_qr) as make:
            url, data = lan.pairing_qr(HOST)
            self.assertEqual(url, URL)
            make.assert_called_once_with(URL, error="m")
            self.assertTrue(data.startswith("iVBOR"))
            self.assertNotEqual(data, lan.pairing_qr(IP)[1])
        with self.assertRaises(ValueError):
            lan.pairing_qr(HOST + "/?code=example")

    def test_windowed_server_survives_certificate_rejection(self):
        with patch("sys.stderr", None):
            lan.self_test()


class Browser(unittest.TestCase):
    def setUp(self):
        self.app = lan.create_app(HOST, "sample")
        self.app.testing = True
        self.c = self.app.test_client()
        self.enterContext(
            patch.object(lan, "routers", return_value={IP: ("Home", True)})
        )
        self.enterContext(patch("printer_mdns.discover", return_value={}))
        self.r = Mock(host=IP, _known_printers={}, client_mac="AA:AA:AA:AA:AA:AA")
        self.data = {
            s.STATUS: {"hardware": {"platform": "RN02", "version": "1.0.64"}},
            s.NAME: {"name": "Home", "locale": "zh"},
            s.DEV: {"list": []},
            s.WIFI: {"info": [{"ssid": "<unsafe>", "password": "neverdisplay"}]},
        }
        self.r.api.side_effect = lambda path: self.data.get(path, {})
        self.factory = self.enterContext(
            patch.object(lan.router, "Router", return_value=self.r)
        )

    def get(self):
        return self.c.get("/", base_url=URL).get_data(as_text=True)

    def post(self, action, **data):
        return self.c.post(
            "/", base_url=URL, headers={"Origin": URL}, data={"action": action, **data}
        )

    def login(self):
        self.assertEqual(self.post("pair", code="sample").status_code, 303)
        self.assertIn("Home", self.get())
        response = self.post("connect", host=IP, password="dummy")
        self.assertEqual(response.status_code, 303)
        self.assertIn("HttpOnly", response.headers["Set-Cookie"])
        return re.search('name="csrf" value="([^"]+)"', self.get())[1]

    def test_sync_dashboard_requires_login_and_csrf(self):
        import tempfile, profiles
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td, patch.object(profiles,"location",return_value=Path(td)/"routers.json"):
            self.assertEqual(self.c.get("/names",base_url=URL).status_code,303)
            csrf = self.login()
            self.app.sync_identity=("A"*64,b"dummy",b"dummy")
            def send(token):
                return self.c.post("/names",base_url=URL,headers={"Origin":URL},data={"csrf":token,"action":"host"})
            self.assertEqual(send("bad").status_code,403)
            with patch.object(lan.segno, "make_qr", wraps=lan.segno.make_qr) as make:
                response = send(csrf)
                page = response.get_data(as_text=True)
                self.assertIn("MX1|", page)
                self.assertIn("<svg", page)
                self.assertIn("viewBox=", page)
                self.assertIn('value="' + make.call_args.args[0] + '"', page)
                self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertNotIn("MX1|",self.c.get("/names",base_url=URL).get_data(as_text=True))

    def test_custom_account(self):
        self.assertEqual(self.post("pair",code="sample").status_code,303)
        self.assertIn('name="username"',self.get())
        self.assertEqual(self.post("connect",host=IP,username="lab",password="dummy").status_code,303)
        self.r.login.assert_called_once_with("dummy","lab")

    def redeem(self, link):
        return self.c.post(
            "/signin",
            base_url=URL,
            headers={"Origin": URL},
            data={"ticket": link.split("#")[1]},
        )

    def test_update_defers_active_or_pending_login(self):
        self.app.issue_login(IP, "dummy")
        self.assertFalse(self.app.prepare_update())
        self.app.cancel_login()
        self.post("pair", code="sample")
        self.assertFalse(self.app.prepare_update())
        self.post("connect", host=IP, password="dummy")
        self.assertFalse(self.app.prepare_update())

    def test_update_reservation_expires(self):
        self.assertTrue(self.app.prepare_update())
        self.assertEqual(self.post("pair", code="sample").status_code, 503)
        with patch("lan.time.monotonic", return_value=lan.time.monotonic() + 181):
            self.assertEqual(self.post("pair", code="sample").status_code, 303)

    def test_login_qr(self):
        link = self.app.issue_login(IP, "dummy")
        self.assertTrue(link.startswith(URL + "/signin#"))
        self.assertNotIn("dummy", link)
        page = self.c.get("/signin", base_url=URL)
        self.assertIn(b"history.replaceState", page.data)
        self.assertEqual(self.redeem(link).status_code, 303)
        self.assertIn('name="csrf"', self.get())
        self.assertEqual(self.redeem(link).status_code, 403)

    def test_login_qr_expiry(self):
        link = self.app.issue_login(IP, "dummy")
        with patch("lan.time.monotonic", return_value=lan.time.monotonic() + 91):
            self.assertEqual(self.redeem(link).status_code, 403)
        self.r.session.close.assert_called_once()

    def test_login_qr_cancel(self):
        link = self.app.issue_login(IP, "dummy")
        self.app.cancel_login()
        self.assertEqual(self.redeem(link).status_code, 403)

    def test_form_origin_and_resubmission(self):
        self.assertEqual(
            self.c.get("/", base_url=URL).headers["Referrer-Policy"], "same-origin"
        )
        self.assertEqual(
            self.c.post(
                "/",
                base_url=URL,
                headers={"Origin": "null"},
                data={"action": "pair", "code": "sample"},
            ).status_code,
            403,
        )
        for _ in range(2):
            self.assertEqual(self.post("pair", code="sample").status_code, 303)
        self.assertIn("Router administrator password", self.get())

    @patch("discovery.find_routers", return_value=[("192.168.1.1", "UPnP gateway")])
    def test_discovery_only_after_pairing(self, scan):
        def discover():
            return self.c.post("/discover", base_url=URL, headers={"Origin": URL})
        self.assertEqual(discover().status_code, 403)
        scan.assert_not_called()
        self.post("pair", code="sample")
        self.assertIn(b"UPnP gateway", discover().data)
        self.factory.assert_not_called()

    def test_pairing(self):
        self.assertNotIn(IP, self.get())
        self.assertEqual(self.post("pair", code="bad").status_code, 403)
        self.assertEqual(self.c.post("/", base_url=URL).status_code, 403)
        self.assertEqual(self.post("pair", code="sample").status_code, 303)
        self.assertEqual(self.post("connect", host="10.1.1.2").status_code, 403)
        self.factory.assert_not_called()

    def test_session(self):
        csrf = self.login()
        html = self.get()
        self.assertIn("&lt;unsafe&gt;", html)
        self.assertNotIn("neverdisplay", html)
        self.assertEqual(self.post("rename", name="Test").status_code, 403)
        self.assertEqual(self.post("logout", csrf=csrf).status_code, 303)
        self.r.session.close.assert_called_once()
        self.assertNotIn(IP, self.get())

    def test_switch_router_requires_fresh_login(self):
        csrf = self.login()
        self.assertEqual(self.post("switch-router", csrf=csrf).status_code, 303)
        self.r.session.close.assert_called_once()
        self.assertIn("Router administrator password", self.get())
        self.assertNotIn('name="csrf"', self.get())

    def test_ticket_does_not_grant_router_picker(self):
        self.redeem(self.app.issue_login(IP, "dummy"))
        csrf = re.search('name="csrf" value="([^"]+)"', self.get())[1]
        self.assertEqual(self.post("switch-router", csrf=csrf).status_code, 403)

    def test_readonly(self):
        self.data[s.STATUS]["hardware"]["version"] = "1.0.65"
        csrf = self.login()
        self.assertNotIn("Rename router", self.get())
        with patch.object(s, "save") as save:
            self.post("rename", name="Other", csrf=csrf)
            save.assert_not_called()
        self.assertIn("unconfirmed", self.get())

    def test_write(self):
        csrf = self.login()
        with patch.object(s, "save") as save:
            self.post("rename", name="Office", csrf=csrf)
            save.assert_called_once()
            self.assertTrue(save.call_args.args[4]({"name": "Office"}))
        self.assertIn("Change verified", self.get())

    def test_expiry(self):
        self.login()
        with patch.object(lan.time, "monotonic", return_value=10**12):
            self.app.expire()
        self.r.session.close.assert_called_once()
        self.assertNotIn(IP, self.get())

    def test_device_control(self):
        mac = "AA:BB:CC:DD:EE:10"
        row = {"mac": mac, "ip": [{"ip": "192.168.31.44"}], "authority": {"wan": 1}}
        self.data[s.DEV]["list"] = [row]
        csrf = self.login()
        with patch.object(s, "save") as save:
            self.post("access", mac=mac, target="0", csrf=csrf)
            save.assert_called_once()
            row["ip"] = [{"ip": "127.0.0.1"}]
            self.post("access", mac=mac, target="0", csrf=csrf)
            save.assert_called_once()

    def test_https(self):
        lan.self_test()

    def test_lan_route_precedes_virtual_adapter(self):
        with (
            patch.object(lan.socket, "socket") as sock,
            patch.object(
                lan.socket,
                "gethostbyname_ex",
                return_value=("pc", [], ["172.20.0.1", HOST, "127.0.0.1"]),
            ),
        ):
            sock.return_value.__enter__.return_value.getsockname.return_value = (
                HOST,
                5000,
            )
            self.assertEqual(lan.lan_addresses(), [HOST, "172.20.0.1"])

    def test_launcher_handles_no_hostname_resolution(self):
        with (
            patch.object(lan.socket, "socket", side_effect=OSError()),
            patch.object(lan.socket, "gethostbyname_ex", side_effect=OSError()),
        ):
            self.assertEqual(lan.lan_addresses(), [])
