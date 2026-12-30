import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import health_history
import health_monitor as hm
import management as mg
import settings as s
from test_health_history import HOST, data



class Sampler(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("profiles.location", return_value=folder / "routers.json"))
        self.enterContext(patch("health_history.automatic",return_value=False))
        self.responses = data(1, 0)
        self.responses[s.STATUS] = {"hardware": {"platform": "RN02", "version": "1.0.64"}}
        self.client = Mock(host=HOST)
        self.client.api.side_effect = self.responses.get

    def test_periodic_reads_only_and_progression(self):
        monitor = hm.Monitor(self.client, lambda: True)
        monitor.stop.wait = Mock(side_effect=[False, True])
        monitor.run()
        self.assertEqual(health_history.report(HOST)["scores"],
                         {"Network": 50, "WAN1": 100, "WAN2": 0})
        self.assertEqual([c.args for c in self.client.api.call_args_list],
                         [(s.STATUS,), (s.WAN,), (s.NET+"get_wan_status",), (mg.MULTI,), (mg.WAN2,)])

    def test_common_model_and_signout_during_sample(self):
        self.responses[s.STATUS] = {"hardware": {"platform": "Other"}}
        self.assertEqual(set(hm.sample(self.client, lambda: True)), {s.STATUS, s.WAN})
        self.client.api.reset_mock()
        self.assertIsNone(hm.sample(self.client, Mock(side_effect=[True,False])))
        self.client.api.assert_called_once_with(s.STATUS)

    def test_timeout_not_outage_or_disabled(self):
        self.client.api.side_effect = RuntimeError()
        hm.save(HOST, hm.sample(self.client, lambda: True))
        report = health_history.report(HOST)
        self.assertIsNone(report["scores"]["Network"])
        self.assertFalse(any("down" in event[1] for event in report["timeline"]))

    def test_lan_session_owns_sampler(self):
        from test_lan import Browser
        t = Browser()
        t.setUp()
        self.addCleanup(t.doCleanups)
        t.app.testing = False
        with patch.object(hm.Monitor, "start", autospec=True, side_effect=lambda m, d: m) as start:
            csrf = t.login()
            t.get()
            start.assert_called_once()
            monitor = start.call_args.args[0]
            self.assertTrue(monitor.allowed())
            t.post("logout", csrf=csrf)
            self.assertTrue(monitor.stop.is_set())
            self.assertFalse(monitor.allowed())
