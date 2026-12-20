from threading import Event
from unittest import TestCase
from unittest.mock import patch

import adaptive as a
import app
import management as m
from test_dns_benchmark import Simulated

GOOD = a.Sample(50, 50, 10, 1)
LOSS = a.Sample(50, 47, 10, 1)
ONE = a.Sample(50, 49, 10, 1)
CLEAN = [GOOD] * 4
REPORT = {"WAN1": CLEAN, "WAN2": [LOSS, LOSS, GOOD, GOOD]}
HEALTHY = {"WAN1": CLEAN, "WAN2": CLEAN}


class Fixture(Simulated):
    def __init__(self):
        super().__init__()
        self.multi["policy"].update(mode=0, bandwidth_wan1="700", bandwidth_wan2="500")

    def api(self, path, data=None):
        if path == m.CLIENTS:
            return {"info": [{"mac": self.client_mac}]}
        if path == a.WRITE:
            self.posts.append((path, data))
            self.rules = [x for x in self.rules if x["mac"] != data["mac"]]
            if not data["opt"]:
                self.rules.append(data.copy())
            return {}
        if path == m.SET_PS:
            self.posts.append((path, data))
            for n in ("1", "2"):
                self.multi["policy"]["bandwidth_wan" + n] = str(
                    data["policy[bandwidth_wan" + n + "]"]
                )
            return {}
        return super().api(path, data)


class Adaptive(TestCase):
    def setUp(self):
        self.r = Fixture()
        self.cfg = a.configuration(self.r)
        self.c = a.Controller(self.cfg)
        self.enterContext(patch("adaptive.sleep"))
        self.enterContext(patch("time.sleep"))
        self.enterContext(patch("dns_benchmark.check_gateway"))
        self.public = self.enterContext(
            patch(
                "adaptive.exit_ip", side_effect=["first", "first", "second", "second"]
            )
        )
        self.ping = self.enterContext(patch("adaptive.ping", return_value=GOOD))

    def test_windows_output(self):
        sample = a.parse_ping(
            b"Reply: bytes=32 time=15ms TTL=53\nRequest timed out\nResposta: tempo=5ms TTL=51",
            3,
        )
        self.assertEqual(sample, a.Sample(3, 2, 10, 10))
        self.assertEqual(a.parse_ping(b"reply time<1ms TTL=63", 1).latency, 0.5)
        self.assertEqual(a.parse_ping(b"timeout", 2).loss, 100)

    def test_isolation(self):
        other = {"mac": "02:00:00:00:00:02", "wan": "WAN2"}
        self.r.rules = [other]
        self.assertEqual(a.compare(self.r, self.cfg), HEALTHY)
        self.assertEqual(self.r.rules, [other])
        self.assertEqual([x["opt"] for _, x in self.r.posts], [0, 0, 1])
        self.assertTrue(all(p == a.WRITE for p, _ in self.r.posts))

    def test_conflict(self):
        self.r.rules = [{"mac": self.r.client_mac, "wan": "WAN1"}]
        with self.assertRaisesRegex(ValueError, "already"):
            a.compare(self.r, self.cfg)
        self.assertFalse(self.r.posts)

    def test_same_exit(self):
        self.public.side_effect = ["ip"] * 4
        with self.assertRaisesRegex(ValueError, "same public"):
            a.compare(self.r, self.cfg)
        self.assertFalse(self.r.rules)

    def test_cancel_cleanup(self):
        self.ping.side_effect = InterruptedError("cancel")
        with self.assertRaises(InterruptedError):
            a.compare(self.r, self.cfg, stop=Event())
        self.assertFalse(self.r.rules)

    def test_interrupted_cleanup(self):
        self.public.side_effect = RuntimeError("lookup failed")
        with self.assertRaisesRegex(RuntimeError, "lookup failed"):
            a.compare(self.r, self.cfg)
        self.assertFalse(self.r.rules)

    def test_hold(self):
        for items in (
            [GOOD, GOOD, ONE, GOOD],
            [LOSS, LOSS, GOOD, ONE],
            [LOSS, LOSS, a.Sample(50, 0, 0, 0), GOOD],
        ):
            report = {"WAN1": CLEAN, "WAN2": items}
            self.assertEqual(a.assessment(report), "hold")
            self.assertIsNone(self.c.decide(report, 0))
        self.assertAlmostEqual(a.combined([GOOD, GOOD, ONE, GOOD]), 100 / 150)

    def test_persistence_and_recovery(self):
        self.assertIsNone(self.c.decide(REPORT, 0))
        choice = self.c.decide(REPORT, 900)
        self.assertEqual(choice, "WAN2")
        self.c.apply(self.r, choice, 900)
        self.assertEqual(a.configuration(self.r)[3], ("700", "250"))
        self.assertIsNone(self.c.decide(HEALTHY, 1000))
        self.assertIsNone(self.c.decide(HEALTHY, 1200))
        self.assertIsNone(self.c.decide(HEALTHY, 1400))
        self.assertEqual(self.c.decide(HEALTHY, 1800), "")
        self.c.apply(self.r, "", 1800)
        self.assertEqual(a.configuration(self.r), self.cfg)
        for p, d in self.r.posts:
            self.assertEqual(p, m.SET_PS)
            self.assertFalse(any(k.startswith("port_map") for k in d))

    def test_latency_jitter_and_reverse(self):
        for sample in (a.Sample(50, 50, 150, 1), a.Sample(50, 50, 25, 50), LOSS):
            self.assertEqual(
                a.assessment({"WAN1": [sample, sample, GOOD, GOOD], "WAN2": CLEAN}),
                "WAN1",
            )
        self.assertEqual(self.c.weights("WAN1"), ("350", "500"))
        self.assertEqual(a.assessment(REPORT, 10), "hold")

    def test_stale(self):
        self.r.multi["policy"]["bandwidth_wan1"] = "800"
        with self.assertRaisesRegex(ValueError, "externally"):
            self.c.apply(self.r, "WAN1", 900)
        self.assertFalse(self.r.posts)

    def test_ui(self):
        ui = app.App()
        self.addCleanup(ui.destroy)
        ui.withdraw()
        app.clear(ui)
        ui.body = app.panel(ui)
        ui.toolbar = app.panel(ui)
        ui.note = app.label(ui, "Ready")
        ui.current = "Adaptive balancing"
        ui.data = {m.MULTI: self.r.api(m.MULTI)}
        ui.r = self.r
        ui.show = lambda _: None
        ui.run = lambda job, done, *_: done(job())
        with patch.object(app.tk.Canvas, "winfo_width", return_value=650):
            ui.adaptive_view()
            ui.balance_cycle(self.c, False)
            self.assertEqual(len(ui.balance_log), 1)
            self.assertIsNone(ui.balance)
            app.clear(ui.body)
            ui.adaptive_view()
            app.charts.loss_history(ui.body, ui.balance_log)()
            app.charts.weights(ui.body, self.cfg[3])()
            ui.balance = self.c
            ui.balance_interval = 15
            self.c.apply(self.r, "WAN1", 0)
            ui.stop_balance()
            self.assertEqual(a.configuration(self.r), self.cfg)
            self.assertIsNone(ui.balance)
