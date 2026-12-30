import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import health_history
import management as mg
import profiles
import settings as s
import test_web_screens
from web_controls import Renderer


class HealthUI(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("profiles.location", return_value=folder / "profiles.json"))
        self.screen = test_web_screens.Screens()
        self.screen.setUp()
        self.addCleanup(self.screen.doCleanups)
        self.view = self.screen.w
        self.host = self.view.r.host
        self.view.show("Network health")

    def test_no_samples_and_database_error(self):
        self.assertIn("Waiting for the first sample", self.screen.draw())
        with patch("health_history.report", side_effect=sqlite3.OperationalError):
            self.view.show("Network health")
            self.assertIn("History unavailable", self.screen.draw())

    def test_windows_and_retention(self):
        for days in ("7 days", "30 days", "24 hours"):
            self.screen.click(days)
            self.assertIn(days + " ago", self.screen.draw())
        field = next(iter(self.view.renderer.fields.values()))
        field.var.set("7 days")
        self.screen.click("Save retention")
        self.assertTrue(self.view.modal)
        self.assertEqual(health_history.report(self.host)["retention"], 30)
        self.screen.confirm()
        self.assertEqual(health_history.report(self.host)["retention"], 7)
        self.assertFalse(self.screen.r.posts)

    def test_scores_and_named_wan(self):
        health_history.record(self.host, self.view.data)
        profiles.name_wan(self.host, "WAN1", "Office & Home")
        self.view.show("Network health")
        html = Renderer(False, profiles.wan_formatter(self.host)).node(self.view.body)
        self.assertIn("<svg", html)
        self.assertIn("WAN1 · Office &amp; Home", html)
        self.assertIn("confidence", html)
        self.assertIn("Outage timeline", html)

    def test_test_buttons_respect_mode_and_require_an_explicit_click(self):
        probe = Mock()
        self.enterContext(patch.dict(sys.modules, {"quality_probe": probe}))
        state = self.view.data[mg.MULTI]["multiwan"]
        state["policy"]["mode"] = 0
        self.view.show("Network health")
        self.assertNotIn("Measure active WAN", self.screen.draw())
        probe.run_ui.assert_not_called()
        self.screen.click("Measure both WANs")
        self.screen.draw()
        probe.run_ui.assert_called_once_with(self.view, both=True)
        state["policy"]["mode"] = 1
        self.view.show("Network health")
        self.screen.click("Measure active WAN")
        self.screen.draw()
        probe.run_ui.assert_called_with(self.view, both=False)
        state["enable"] = 0
        self.view.show("Network health")
        self.assertNotIn("Measure both WANs", self.screen.draw())
        self.view.data[s.STATUS] = {}
        self.view.show("Network health")
        self.assertNotIn("Measure active WAN", self.screen.draw())
        self.assertFalse(self.screen.r.posts)

    def test_quality_mixed_and_inconclusive_labels(self):
        report = health_history.report(self.host)
        report.update(dual=True, scores={"Network": 95, "WAN1": 90, "WAN2": 100}, quality={})
        with patch("health_history.report", return_value=report):
            self.view.show("Network health")
            self.assertIn("Internet unmeasured", self.screen.draw())
            self.assertIn("IPv4 readiness only", self.screen.draw())
            report["quality"]["WAN1"] = dict(available=True, loss=2, latency=22,
                                             jitter=4, stamp=1_800_000_000, measured=True)
            report["quality"]["WAN2"] = dict(available=None, loss=None, latency=None,
                                             jitter=None, stamp=1_800_000_000, measured=False)
            self.view.show("Network health")
            html = self.screen.draw()
            for text in ("Mixed · one measured link", "Internet reachable", "Packet loss 2.0%",
                         "Latency 22.0 ms", "Jitter 4.0 ms", "Inconclusive", "Jitter —"):
                self.assertIn(text, html)
            report["quality"]["WAN2"].update(available=False, measured=True, loss=100)
            report["scores"].update(Network=45, WAN2=0)
            self.view.show("Network health")
            html = self.screen.draw()
            self.assertIn("Internet unreachable", html)
            self.assertIn("Packet loss 100.0%", html)
            self.assertNotIn("Mixed · one measured link", html)
