from unittest import TestCase
from unittest.mock import patch
import tempfile
from pathlib import Path

import adaptive
import quality_probe as q
import test_dns_benchmark as fixtures
import test_web_screens as web


class Quality(TestCase):
    def setUp(self):
        self.r = fixtures.Simulated()
        for target in ("dns_benchmark.check_gateway", "dns_benchmark.sleep", "time.sleep"):
            self.enterContext(patch(target))
        self.ping = self.enterContext(patch("adaptive.ping", return_value=adaptive.Sample(10, 10, 12, 2)))
        self.https = self.enterContext(patch("quality_probe.reachable", return_value=True))

    def test_active_read_only(self):
        result = q.measure_routes(self.r, "active")
        self.assertEqual(list(result), ["WAN1"])
        self.assertTrue(result["WAN1"]["available"])
        self.assertEqual(result["WAN1"]["loss"], 0)
        self.assertFalse(self.r.posts)

    def test_restore(self):
        result = q.measure_routes(self.r, "switch")
        self.assertEqual(set(result), {"WAN1","WAN2"})
        self.assertEqual(self.r.multi["policy"]["mode"],1)

    def test_failed_second_test_restores(self):
        with patch("quality_probe.measure",side_effect=[{},RuntimeError("lost")]):
            with self.assertRaisesRegex(RuntimeError,"lost"):
                q.measure_routes(self.r,"switch")
        self.assertEqual(self.r.multi["policy"]["mode"],1)

    def test_filtering_not_outage(self):
        samples = [adaptive.Sample(10,0,0,0)]*2
        self.assertIsNone(q.aggregate(samples,False,"Online")["available"])
        self.assertFalse(q.aggregate(samples,False,"Gateway unreachable")["available"])
        self.assertIsNone(q.aggregate(samples,True,None)["latency"])
        self.assertEqual(q.aggregate([adaptive.Sample(10,9,3,1),adaptive.Sample(10,10,6,2)],True,None)["loss"],5)

    def test_lan_loss_rejected(self):
        self.ping.return_value = adaptive.Sample(10,9,3,1)
        with self.assertRaisesRegex(ValueError,"Local router"):
            q.measure_routes(self.r,"active")

    def auto(self,mode=1,active="wan",statuses=None):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("profiles.location",return_value=Path(tmp)/"routers.json"))
        self.r.multi["policy"].update(mode=mode,currwan=active)
        d={k:self.r.api(k) for k in (q.s.STATUS,q.mg.MULTI,q.s.WAN,q.mg.WAN2)}
        for path in (q.s.WAN,q.mg.WAN2):
            d[path]["info"]["link"]=1
        with patch("management.diagnose",return_value=statuses or {"WAN1":"Online","WAN2":"Online"}):
            q.automatic(self.r,d,lambda:True)
        self.assertFalse(self.r.posts)
        return d

    def test_complete_native_skips_external_checks(self):
        row = dict(status="online", running=True, age=1, track_ip=[
            dict(status="up", ip="1.1.1.1", packetloss=0, latency=12, jitter=1)])
        with patch.object(self.r,"api",wraps=self.r.api) as api:
            d={k:self.r.api(k) for k in (q.s.STATUS,q.mg.MULTI,q.s.WAN,q.mg.WAN2)}
            d[q.s.STATUS]=dict(d[q.s.STATUS],interfaces={"wan":row,"wan_2":row})
            api.reset_mock()
            with patch("health_history.automatic",return_value=True):
                q.automatic(self.r,d,lambda:True)
            api.assert_not_called()
            self.https.assert_not_called()

    def test_auto_never_switches(self):
        d=self.auto()
        self.assertEqual(d["_quality"]["WAN1"]["loss"],0)
        self.assertTrue(d["_quality"]["WAN2"]["router_only"])
        q.health_history.record(self.r.host,d)
        self.assertTrue(q.health_history.report(self.r.host)["quality"]["WAN2"]["router_only"])
        self.assertFalse(q.health_history.automatic(self.r.host,claim=True))
        q.health_history.automatic(self.r.host,False)
        self.assertFalse(q.health_history.automatic(self.r.host))

    def test_auto_follows_real_failover(self):
        d=self.auto(active="wan_2")
        self.assertEqual(d["_quality"]["WAN2"]["loss"],0)
        self.assertTrue(d["_quality"]["WAN1"]["router_only"])

    def test_balanced_does_not_guess(self):
        d=self.auto(mode=0)
        self.https.assert_not_called()
        self.assertTrue(all(v["router_only"] for v in d["_quality"].values()))

    def test_router_reports_down(self):
        d=self.auto(statuses={"WAN1":"Online","WAN2":"Gateway unreachable"})
        q.health_history.record(self.r.host,d)
        self.assertEqual(q.health_history.report(self.r.host)["scores"]["WAN2"],0)

    def test_browser_confirmation_and_persistence(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("profiles.location",return_value=Path(tmp)/"routers.json"))
        page=web.Screens()
        page.setUp()
        self.addCleanup(page.doCleanups)
        page.r.multi["policy"].update(mode=1,currwan="wan")
        page.w.data[q.mg.MULTI]=page.r.api(q.mg.MULTI)
        page.w.show("Network health")
        with patch("health_monitor.sample",return_value=page.w.data):
            page.click("Measure active WAN")
            self.https.assert_not_called()
            page.confirm()
            self.assertIn("Internet reachable",page.draw())
        self.assertFalse(page.r.posts)
