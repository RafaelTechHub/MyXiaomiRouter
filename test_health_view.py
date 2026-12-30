import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import health_history
import profiles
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
