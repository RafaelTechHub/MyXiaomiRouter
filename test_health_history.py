import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import health_history as h
import management as mg
import settings as s

HOST = "192.168.31.1"
SECOND = "192.168.2.1"
NOW = 1_800_000_000


def data(first=1, second=None):
    def wan(link):
        return {"info": {"link": link, "ip": "10.10.20.9", "gateway": "10.10.20.1",
                         "dns": ["1.1.1.1", "8.8.8.8"], "password": "must-never-save"}}
    result = {s.WAN: wan(first)}
    if second is not None:
        result[mg.WAN2] = wan(second)
        result[mg.MULTI] = {"multiwan": {"enable": 1, "policy": {"mode": 1, "currwan": "wan_2"}}}
    return result


class History(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("profiles.location", return_value=root / "routers.json"))

    def current(self, d):
        h.record(HOST, d, now=NOW)
        return h.report(HOST, now=NOW)

    def test_no_credentials_or_raw_snapshot(self):
        result = self.current(data())
        self.assertEqual(result["scores"], {"Network": 100, "WAN1": 100, "WAN2": None})
        for value in (b"must-never-save", b"10.10.20.9", b"1.1.1.1"):
            self.assertNotIn(value, h.file().read_bytes())

    def test_dual_backup_and_unknown(self):
        result = self.current(data(0, 1))
        self.assertEqual(result["scores"], {"Network": 50, "WAN1": 0, "WAN2": 100})
        self.assertIn("Backup WAN is active", str(result["diagnoses"]))
        d = data(1, 1)
        del d[mg.WAN2]
        self.assertIsNone(self.current(d)["scores"]["Network"])
        d[mg.MULTI]["multiwan"]["enable"] = 0
        self.assertEqual(self.current(d)["scores"]["Network"], 100)

    def test_partial_telemetry(self):
        d = data()
        d[s.WAN]["info"].update(dns="0.0.0.0", gateway=[], ip="169.254.0.1")
        result = self.current(d)
        self.assertEqual(result["scores"]["WAN1"], 40)
        names = str(result["diagnoses"])
        for field in ("IPv4 address", "DNS", "Gateway"):
            self.assertIn(field, names)
        d[s.WAN]["info"]["link"] = "?"
        self.assertIsNone(self.current(d)["scores"]["WAN1"])
        self.assertEqual(self.current({})["timeline"], [])

    def test_missing_dual_read_is_not_policy_change(self):
        h.record(HOST, data(1, 1), now=NOW - 60)
        d = data()
        d[s.STATUS] = {"hardware": {"platform": "RN02", "version": "1.0.64"}}
        result = self.current(d)
        self.assertIsNone(result["scores"]["Network"])
        self.assertNotIn("Single WAN", str(result["timeline"]))
        self.assertNotIn("link down", str(result["timeline"]))

    def test_unavailable_is_not_internet_failure(self):
        for minute, d in enumerate([data(1), data(0), data(0), data(1), {}, data(1)]):
            h.record(HOST, d, now=NOW + minute * 60)
        result = h.report(HOST, now=NOW + 601)
        self.assertEqual(list(result["scores"].values()), [None] * 3)
        events = str(result["timeline"])
        self.assertEqual(events.count("link down"), 1)
        self.assertEqual(events.count("link restored"), 1)
        self.assertIn("Monitoring gap", events)
        self.assertIn("status unknown", events)
        h.record(HOST, data(0), now=NOW + 700)
        self.assertIn("Monitoring resumed", str(h.report(HOST, now=NOW + 700)["timeline"]))

    def test_retention_and_isolation(self):
        for host in (HOST, SECOND):
            for back in (0, 2, 10):
                h.record(host, data(), now=NOW - back * h.DAY)
        for period, count in ((1, 1), (7, 2), (30, 3)):
            report = h.report(HOST, period, now=NOW)
            self.assertEqual(report["samples"], count)
            self.assertEqual(len(report["buckets"]), 24)
        h.set_retention(HOST, 1, now=NOW)
        h.set_retention(HOST, 30, now=NOW)
        self.assertEqual(h.report(HOST, 30, now=NOW)["samples"], 1)
        self.assertEqual(h.report(SECOND, 30, now=NOW)["samples"], 3)
        for invalid in (0, 2, 365, True):
            with self.assertRaises(ValueError):
                h.set_retention(HOST, invalid)

    def test_observed_values_only_latest_in_minute(self):
        for delta, d in [(0, data(0)), (31, data()), (19, data(0)), (60, {}), (120, data(0))]:
            h.record(HOST, d, now=NOW + delta)
        result = h.report(HOST, now=NOW + 120)
        self.assertEqual(result["samples"], 3)
        self.assertEqual(result["buckets"][-1][1:], (50, 50, None))
        self.assertEqual(result["buckets"][0][1:], (None, None, None))
        self.assertEqual(result["scores"]["Network"], 0)
        self.assertIn("No active uplink", str(result["diagnoses"]))

    def test_no_data(self):
        result = h.report(HOST)
        self.assertIsNone(result["latest"])
        self.assertEqual(result["samples"], 0)
        self.assertEqual(result["retention"], 30)
        self.assertTrue(result["diagnoses"])
