import unittest
from unittest.mock import patch

import printer_watch as pw
import test_lan as tl


class Background(unittest.TestCase):
    def setUp(self):
        self.w = pw.Watch(tl.IP)
        self.enterContext(patch("printer_snmp.remember"))
        self.enterContext(
            patch(
                "printers.request",
                side_effect=AssertionError("Unexpected print interface call"),
            )
        )

    def update(self, percent=18, alerts=()):
        self.w.update(
            "192.168.1.6",
            "Lab",
            dict(percent=percent, state="Idle", alerts=alerts),
            True,
        )
        return {a["kind"]: a["id"] for a in self.w.alerts()}

    def test_suppress_until_recovered(self):
        first = self.update()
        self.assertEqual(first, self.update(17))
        both = self.update(17, ["Out of paper"])
        self.assertEqual(both["low"], first["low"])
        self.assertIn("paper", both)
        self.assertFalse(self.update(90))
        self.assertNotEqual(self.update(), first)

    def test_offline_and_recovery(self):
        first = self.update()
        for i in range(2):
            self.w.update("192.168.1.6", "Lab", {}, False)
            self.assertEqual(len(self.w.alerts()), i + 1)
        self.assertEqual(first, self.update())

    def test_poll_uses_only_snmp(self):
        host = "192.168.1.4"
        with (
            patch("printer_mdns.discover", return_value={host: dict(name="Office")}),
            patch(
                "printer_snmp.read", return_value={"alerts": ["Paper tray empty"]}
            ) as read,
        ):
            self.w.poll()
            read.assert_called_once_with(host)
            self.assertEqual(self.w.alerts()[0]["kind"], "paper")

    def test_browser_auth(self):
        b = tl.Browser()
        b.setUp()
        self.addCleanup(b.doCleanups)
        self.addCleanup(b.app.shutdown)

        def get(token):
            return b.c.post(
                "/printer-alerts",
                base_url=tl.URL,
                headers={"Origin": tl.URL},
                data={"csrf": token},
            )

        self.assertEqual(get("bad").status_code, 403)
        csrf = b.login()
        self.assertEqual(get("bad").status_code, 403)
        self.update()
        b.app.printer_watches[tl.IP] = self.w
        self.assertEqual(get(csrf).json, self.w.alerts())
        self.assertIn("Enable browser notifications", b.get())
        b.app.shutdown()
        self.assertTrue(self.w.stop.is_set())
        self.assertEqual(get(csrf).status_code, 403)
