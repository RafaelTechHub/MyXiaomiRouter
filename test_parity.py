from unittest import TestCase
from unittest.mock import Mock, patch
from datetime import datetime
import uuid, json
import router, management as m
from settings import WAN
from test_advanced import HW


class Credentials(TestCase):
    def test_unicode_windows_roundtrip(self):
        # Route a unique temporary target through the actual Windows API.
        with patch.object(router, "address", side_effect=lambda k: k):
            key = "test-" + uuid.uuid4().hex
            try:
                self.assertEqual(router.vault(key), "")
                for value in ("temporary", "Ünicode测试💡"):
                    router.vault(key, value)
                    self.assertTrue(router.vault(key) == value)
            finally:
                router.vault(key, "")
            self.assertEqual(router.vault(key), "")

    def test_failed_read_after_write(self):
        for reply in ({"CredentialBlob": "different"}, ModuleNotFoundError("private")):
            with (
                patch.object(router.win32cred, "CredWrite"),
                patch.object(router.win32cred, "CredRead", side_effect=[reply]),
                self.assertRaisesRegex(RuntimeError, "could not verify") as ctx,
            ):
                router.vault("192.168.31.1", "private")
            self.assertNotIn("private", str(ctx.exception))

    def test_access_error(self):
        e = OSError("private detail")
        e.winerror = 5
        with patch.object(router.win32cred, "CredWrite", side_effect=e):
            with self.assertRaisesRegex(RuntimeError, "Windows error 5") as ctx:
                router.vault("192.168.31.1", "private")
            self.assertNotIn("private", str(ctx.exception))

    def test_login_without_saving(self):
        import app

        ui = app.App()
        ui.withdraw()
        self.addCleanup(ui.destroy)
        ui.pw.set("example")
        ui.remember.set(True)
        ui.dashboard = Mock()
        ui.run = lambda job, done, message: done(job())
        with (
            patch("app.Router"),
            patch("app.snapshot", return_value={}),
            patch("app.vault", side_effect=RuntimeError("save failed")) as vault,
            patch("app.messagebox.showwarning") as warn,
        ):
            ui.connect()
            warn.assert_called_once()
            ui.dashboard.assert_called_once()
            vault.reset_mock()
            ui.remember.set(False)
            ui.pw.set("temporary")
            ui.connect()
            vault.assert_not_called()

    def test_sidebar(self):
        import app

        titles = [name for _, pages in app.App.sections for name in pages]
        self.assertCountEqual(titles, app.App.pages)
        self.assertEqual(len(set(titles)), len(titles))

    @patch("router.fingerprint", return_value="changed")
    def test_pin_mismatch(self, fingerprint):
        with self.assertRaisesRegex(RuntimeError, "certificate changed"):
            router.RouterTLS("sample", "old")


class Features(TestCase):
    def test_nfc(self):
        page = """{"nfc":"1"}<a id="nfcSwitch"> if('true' == 'true'){ $('#nfcSwitch')"""
        self.assertEqual(m.nfc_state(page), 1)
        self.assertEqual(m.nfc_state(page.replace("if('true'", "if('false'")), 0)
        self.assertIsNone(m.nfc_state(page.replace('"1"', '"0"')))

    def test_defaults(self):
        page = "#btnMacRecover mac: '02:00:00:00:00:01'; #wan2_btnMacRecover mac: '02:00:00:00:00:02'"
        self.assertEqual(m.factory_macs(page)["WAN2"], "02:00:00:00:00:02")

    def test_both_wans(self):
        d = {
            WAN: {"info": {"mac": "02:00:00:00:00:01"}},
            m.WAN2: {"info": {"mac": "02:00:00:00:00:02"}},
        }
        for key in d:
            with self.assertRaises(ValueError):
                m.clone_payload(d, "WAN2", d[key]["info"]["mac"])
        self.assertEqual(
            m.clone_payload(d, "WAN2", "02-00-00-00-00-03")["wan_name"], "WAN2"
        )
        self.assertNotIn("wan_name", m.clone_payload(d, "WAN1", "02-00-00-00-00-03"))

    def test_country_allowlist(self):
        r = Mock()
        reply = dict(current="CN", list=[dict(code="CN"), dict(code="BR")])
        self.assertIn("Brazil  ·  BR", m.region_options(reply))
        for code in ("CN", "XX"):
            r.api.side_effect = [HW, reply]
            with self.assertRaises(ValueError):
                m.set_region(r, code)
        r.prefix = "/test"
        r.request.return_value = """<select id="countrycode"></select>
        $.pub( 'countrycode' );"""
        r.api.side_effect = [HW, reply, {}]
        m.set_region(r, "BR")
        r.api.assert_called_with("xqsystem/set_country_code", {"country": "BR"})

    def test_country_list_does_not_authorize_writes(self):
        for page in (
            "<select id='countrycode'></select>\n// $.pub('countrycode');",
            "$.pub('countrycode');",
            "<select id='countrycode'></select>\n/* $.pub('countrycode'); */",
        ):
            r = Mock(prefix="/test")
            r.request.return_value = page
            r.api.side_effect = [HW, dict(current="CN", list=[dict(code="BR")])]
            with self.assertRaisesRegex(ValueError, "read-only"):
                m.set_region(r, "BR")
            self.assertEqual(r.api.call_count, 2)

    def test_region_request_declined(self):
        r = router.Router("192.168.31.1")
        r.prefix = "/test"
        r.session = Mock()
        reply = r.session.request.return_value
        reply.status_code = 200
        reply.json.return_value = dict(code=1606)
        with self.assertRaisesRegex(RuntimeError, "wireless region .*1606"):
            r.api("xqsystem/set_country_code", dict(country="BR"))

    def test_https(self):
        r = Mock(https=False)
        with self.assertRaises(ValueError):
            m.set_https(r, 1)
        r.api.assert_not_called()
        r.https = True
        r.api.side_effect = [HW, {}, dict(on="1")]
        self.assertTrue(m.set_https(r, 1))

    def test_diagnostics(self):
        r = Mock()
        r.api.side_effect = [HW, {}]
        m.upload_diagnostics(r)
        r.api.assert_called_with("xqsystem/upload_log")

    def test_next_day(self):
        clock = datetime(2026, 12, 31, 23, 58, 30)
        self.assertEqual(m.next_restart("00:01", clock, 1000), 1150000)
        self.assertEqual(m.next_restart("23:59", clock, 1000), 1030000)

    def test_once(self):
        p = m.scene_payload(30011, "scene_setting", "12:45", [], True, 1234567890000)
        timer = json.loads(p["payload"])["launch"]["timer"]
        self.assertEqual(timer["utc_time"], 1234567890000)
        self.assertEqual(timer["repeat"], m.ONCE)
        with self.assertRaises(ValueError):
            m.scene_payload(30011, "scene_setting", "12:45", [], True)
