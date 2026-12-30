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

    def test_native_tracker_partial_complete_then_fallback(self):
        d = data(1, 1)
        target = dict(status="up", ip="8.8.4.4", packetloss=4, latency=60)
        row = dict(status="online", running=True, age=3, track_ip=[target])
        d[s.STATUS] = {"mwan3":{"interfaces":{"wan_2":row}}}
        d["_quality"] = {"WAN1":dict(available=True,loss=0,latency=8,jitter=1)}
        report = self.current(d)
        self.assertIsNone(report["native"]["WAN2"]["jitter"])
        self.assertNotIn("WAN2", report["quality"])
        self.assertEqual(report["scores"]["WAN2"],100)
        target["jitter"] = 9
        report = self.current(d)
        self.assertTrue(report["quality"]["WAN2"]["native"])
        self.assertEqual(report["scores"]["WAN2"],71)
        self.assertNotIn(b"8.8.4.4",h.file().read_bytes())
        row["age"] = 61
        report = self.current(d)
        self.assertFalse(report["native"])
        self.assertNotIn("WAN2",report["quality"])
        self.assertIn("WAN1",report["quality"])

    def test_native_ignores_unusable_targets(self):
        d = data(1, 1)
        target = dict(status="up", ip="1.1.1.1", packetloss=0, latency=12)
        row = dict(status="online", running=True, age=1, track_ip=[target])
        d[s.STATUS] = {"interfaces":{"wan":row}}
        for key,value in (("running",False),("age",-1),("age",None),("status","offline")):
            d[s.STATUS]["interfaces"]["wan"] = dict(row, **{key:value})
            self.assertFalse(self.current(d)["native"])
        d[s.STATUS]["interfaces"]["wan"]=row
        for key,value in (("packetloss",101),("latency",0),("latency",999999),
                          ("ip","192.168.1.1"),("status","skipped"),("latency",True)):
            row["track_ip"]=[dict(target,**{key:value})]
            self.assertFalse(self.current(d)["native"])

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

    def test_quality_per_wan_and_graph(self):
        d = data(1, 1)
        d["_quality"] = {
            "WAN1": dict(available=True, loss=0, latency=10, jitter=1),
            "WAN2": dict(available=True, loss=4, latency=60, jitter=9, extra="secret-probe-response")}
        report = self.current(d)
        self.assertEqual(report["readiness"], {"WAN1":100, "WAN2":100})
        self.assertEqual(report["scores"], {"WAN1":100, "WAN2":71, "Network":86})
        self.assertEqual(report["buckets"][-1][1:], (86,100,71))
        self.assertIn("WAN2 missed replies", str(report["diagnoses"]))
        self.assertIn("WAN2 elevated latency", str(report["diagnoses"]))
        self.assertNotIn("signature", str(report["quality"]))
        for value in (b"secret-probe-response", b"10.10.20.9", b"must-never-save"):
            self.assertNotIn(value, h.file().read_bytes())

    def test_quality_expires_from_probe_time_and_preserves_history(self):
        d = data()
        d["_quality"] = {"WAN1": dict(available=True, loss=2, latency=32, jitter=2, stamp=NOW-180)}
        self.current(d)
        h.record(HOST, data(), now=NOW+90)
        self.assertEqual(h.report(HOST, now=NOW+120)["scores"]["Network"],90)
        expired = h.report(HOST, now=NOW+121)
        self.assertEqual(expired["quality"], {})
        self.assertEqual(expired["scores"]["Network"], 100)
        self.assertEqual(expired["buckets"][-1][1], 90)
        self.assertNotIn("missed replies",str(expired["diagnoses"]))
        self.assertFalse(h.report(SECOND,now=NOW)["quality"])

    def test_quality_invalidation_and_ambiguity(self):
        d = data(1, 1)
        d["_quality"] = {
            "WAN1": dict(available=True, loss=0, latency=12, jitter=1),
            "WAN2": dict(available=None, loss=100, latency=None, jitter=None)}
        report = self.current(d)
        self.assertFalse(report["quality"]["WAN2"]["measured"])
        self.assertIn("incomplete", str(report["diagnoses"]))
        h.record(HOST, data(1, 0), now=NOW+60)
        self.assertEqual(list(h.report(HOST, now=NOW+60)["quality"]),["WAN1"])
        changed = data(1, 1)
        changed[s.WAN]["info"]["dns"] = ["9.9.9.9"]
        h.record(HOST, changed, now=NOW+120)
        self.assertEqual(h.report(HOST,now=NOW+120)["quality"],{})

    def test_probe_failures_do_not_fabricate_a_physical_outage(self):
        d = data()
        d["_quality"] = {"WAN1": dict(available=False, loss=100)}
        report = self.current(d)
        self.assertEqual(report["scores"]["Network"],0)
        self.assertEqual(report["readiness"]["WAN1"],100)
        self.assertIn("internet probes failed", str(report["diagnoses"]))
        self.assertNotIn("link down", str(report["timeline"]))
        h.record(HOST, data(), now=NOW+360)
        self.assertNotIn("link restored",str(h.report(HOST, now=NOW+360)["timeline"]))
        h.set_retention(HOST, 1, now=NOW+2*h.DAY)
        with h._store() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM quality").fetchone()[0],0)

    def test_quality_validation_and_penalty_limits(self):
        d = data()
        for value in (True, None, "0", -1, 100, 200, float("nan")):
            d["_quality"] = {"WAN1":dict(available=True,loss=value,latency=32,jitter=0)}
            report = self.current(d)
            self.assertFalse(report["quality"]["WAN1"]["measured"])
        d["_quality"] = {"WAN1":dict(available=True,loss=99,latency=500,jitter=200)}
        self.assertEqual(self.current(d)["scores"]["WAN1"],1)
