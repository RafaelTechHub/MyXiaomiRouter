import unittest
from unittest.mock import patch

import printers as p


class Health(unittest.TestCase):
    def test_multiple_reasons(self):
        data = (
            b"\x01\x01\x00\x00\x00\x00\x00\x01\x04"
            + p.attr(68, "printer-state-reasons", "media-empty-error")
            + p.attr(68, "", "media-jam-warning")
            + p.attr(68, "", "toner-low-report")
            + b"\x03"
        )
        row = p.parse(data)[0]
        self.assertEqual(
            p.describe(row), "Out of paper · Paper jam · Toner low · Unknown"
        )
        self.assertTrue(p.blocked(row))

    def test_offline_and_recovery(self):
        ip = "192.168.1.24"
        old = {ip: {"name": "Lab", "services": {"_ipp"}}}
        missing = p.monitor({}, old)
        self.assertIn("Offline", missing[ip]["status"])
        with (
            patch("printers.health", return_value="Idle"),
            patch("printer_snmp.read", return_value={}),
        ):
            self.assertEqual(p.monitor(old, missing)[ip]["status"], "Idle")

    def test_stop_before_submission(self):
        for reason in (
            "media-empty",
            "media-needed",
            "media-jam-error",
            "offline",
            "cover-open",
        ):
            with patch(
                "printers.request", return_value=[{"printer-state-reasons": reason}]
            ) as request:
                with self.assertRaisesRegex(ValueError, "No page sent"):
                    p.test_page("host", "/ipp/print")
                request.assert_called_once_with("host", 11, "/ipp/print")

    @patch("time.sleep")
    def test_format_and_post_submission_check(self, _):
        for formats, prefix in [
            ("image/urf application/pdf text/plain", b"%PDF-"),
            ("text/plain", b"MyXiaomiRouter"),
        ]:
            rows = [
                [{"document-format-supported": formats}],
                [{"job-id": 18}],
                [],
                [{"printer-state-reasons": "media-jam-error"}],
            ]
            with patch("printers.request", side_effect=rows) as request:
                self.assertIn("Paper jam", p.test_page("host", "/ipp/print"))
                submits = [c for c in request.call_args_list if c.args[1] == 2]
                self.assertEqual(len(submits), 1)
                self.assertTrue(submits[0].args[3].startswith(prefix))

    def test_unsupported(self):
        with patch(
            "printers.request",
            return_value=[{"document-format-supported": "image/urf"}],
        ) as request:
            with self.assertRaisesRegex(ValueError, "No page sent"):
                p.test_page("host", "/ipp/print")
            self.assertEqual(request.call_count, 1)
