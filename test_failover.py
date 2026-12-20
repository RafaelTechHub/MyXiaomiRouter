from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

import app
import dns_benchmark as bench
import failover as ft
import management as mg
from test_dns_benchmark import Simulated

OK = ft.Point(3, "Outage", True, True, True, True)
BAD = replace(OK, dns=False, web=False)
OUTAGE = {"WAN1": mg.ERRORS[5], "WAN2": "Online"}


class Guide(TestCase):
    def setUp(self):
        self.r = Simulated()
        self.c = ft.Controls()
        self.enterContext(patch.object(bench, "sleep"))
        self.enterContext(patch("time.sleep"))
        self.enterContext(
            patch.object(
                self.c.stop, "wait", side_effect=lambda _: self.c.stop.is_set()
            )
        )
        self.sample = self.enterContext(patch.object(ft, "sample", return_value=OK))
        self.health = self.enterContext(
            patch.object(
                mg,
                "diagnose",
                side_effect=[{"WAN1": "Online", "WAN2": "Online"}, OUTAGE],
            )
        )
        self.n = 0

    def emit(self, kind, value):
        if kind == "pause":
            self.c.paused.set()
        if kind == "point" and self.c.paused.is_set():
            self.n += 1
            if self.n == 5:
                self.c.resumed.set()
        if kind == "resume":
            self.c.resumed.set()

    def observe(self, emit=None):
        return ft.run(
            self.r, mg.dual_configuration(self.r.multi), self.c, emit or self.emit
        )

    def test_confirmed(self):
        self.assertIn("stayed available", self.observe())
        self.assertEqual([d["policy[mode]"] for _, d in self.r.posts], [0, 1])
        for path, data in self.r.posts:
            self.assertEqual(path, mg.SET_PS)
            self.assertFalse(any(k.startswith("port_map") for k in data))

    def test_existing_balancing(self):
        self.r.multi["policy"]["mode"] = 0
        self.assertIn("stayed available", self.observe())
        self.assertFalse(self.r.posts)

    def test_stop_after_switch(self):
        def stop(kind, value):
            if kind == "pause":
                self.c.stop.set()

        self.observe(stop)
        self.assertEqual(self.r.multi["policy"]["mode"], 1)
        self.assertEqual(len(self.r.posts), 2)

    def test_stale(self):
        with self.assertRaisesRegex(ValueError, "changed"):
            ft.run(self.r, (0,), self.c, self.emit)
        self.assertFalse(self.r.posts)

    def test_baseline_failure(self):
        self.sample.return_value = BAD
        with self.assertRaisesRegex(ValueError, "Baseline"):
            self.observe()
        self.assertFalse(self.r.posts)

    def test_diagnostics_error(self):
        self.health.side_effect = [
            {"WAN1": "Online", "WAN2": "Online"},
            RuntimeError("Timeout"),
        ]
        with self.assertRaisesRegex(RuntimeError, "Timeout"):
            self.observe()
        self.assertEqual(self.r.multi["policy"]["mode"], 1)

    def test_rule_conflict(self):
        self.r.rules = [{"mac": self.r.client_mac, "wan": "WAN1"}]
        with self.assertRaisesRegex(ValueError, "routing rule"):
            self.observe()
        self.assertFalse(self.r.posts)

    def test_evidence(self):
        for points, health in (
            ([OK] * 3, {}),
            ([OK] * 3, {"WAN1": mg.ERRORS[6], "WAN2": "Online"}),
            ([OK], OUTAGE),
            ([replace(OK, wan1=False)] * 4, OUTAGE),
        ):
            self.assertIn("Inconclusive", ft.verdict(points, health))
        self.assertIn("recovered", ft.verdict([BAD, OK, OK, OK], OUTAGE))
        self.assertIn("No web", ft.verdict([BAD] * 3, OUTAGE))
        self.assertIn("Intermittent", ft.verdict([OK, BAD, OK], OUTAGE))

    def test_canvas_render(self):
        ui = app.App()
        self.addCleanup(ui.destroy)
        ui.withdraw()
        host = app.panel(ui)
        with patch.object(app.tk.Canvas, "winfo_width", return_value=780):
            app.charts.timeline(host, [OK, BAD])()
            app.charts.latency(host, [bench.Score("1.1.1.1", 4, 5, 10, 14)])()
            app.charts.uplinks(
                host, [("WAN1", True, "Active"), ("WAN2", None, "Standby")]
            )()
            for chart in host.winfo_children():
                self.assertTrue(chart.find_all())

    def test_guided_screen(self):
        ui = app.App()
        self.addCleanup(ui.destroy)
        ui.withdraw()
        app.clear(ui)
        ui.body = app.panel(ui)
        ui.note = app.label(ui, "Ready")
        ui.r = self.r
        ui.data = {mg.MULTI: self.r.api(mg.MULTI), **self.r.wans}
        ui.uplink_summary()
        ui.failover_view()
        errors = []
        ui.report_callback_exception = lambda *args: errors.append(args[1])

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def button(name):
            return next(
                w
                for w in widgets(ui)
                if isinstance(w, app.tk.Button) and w.cget("text") == name
            )

        def simulated(r, expected, control, emit):
            emit("point", OK)
            emit("health", OUTAGE)
            return "Simulated success"

        ui.run = lambda job, done, *args: done(job())
        with (
            patch.object(ft, "run", side_effect=simulated) as workflow,
            patch.object(app.messagebox, "askokcancel", side_effect=[False, True]),
        ):
            button("Start guided test").invoke()
            workflow.assert_not_called()
            button("Start guided test").invoke()
            workflow.assert_called_once()
            self.assertTrue(button("Run again"))
        ui.update()
        self.assertFalse(errors)
        self.assertFalse(self.r.posts)
