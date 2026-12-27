from unittest import TestCase
from unittest.mock import patch
from threading import Event
from types import SimpleNamespace

import performance as p
from test_dns_benchmark import Simulated
from test_adaptive import Fixture
from web_controls import Node, Renderer, UI
import app


def report():
    return {phase: ((500, 100, 1), [p.stats([delay]*12)]*3)
            for phase, delay in zip(p.PHASES, (5, 35, 7))}


class Performance(TestCase):
    def setUp(self):
        self.r = Simulated()
        self.stop = Event()
        for path in ("dns_benchmark.check_gateway", "dns_benchmark.sleep", "adaptive.sleep", "time.sleep"):
            self.enterContext(patch(path))
        self.enterContext(patch("adaptive.ping", return_value=p.adaptive.Sample(1, 1, 1, 0)))
        self.measure = self.enterContext(patch("performance.measure", return_value=report()))

    def run_test(self, mode):
        return p.assess(self.r, mode, self.stop, lambda _: None)

    def test_active_no_writes(self):
        self.assertEqual(list(self.run_test("active")), ["WAN1"])
        self.assertEqual(self.r.posts, [])

    def test_switch_and_restore(self):
        self.assertEqual(list(self.run_test("switch")), ["WAN1", "WAN2"])
        self.assertEqual(self.r.multi["policy"]["mode"], 1)
        self.assertEqual(len(self.r.posts), 2)

    def test_restore_after_failure(self):
        self.measure.side_effect = [report(), RuntimeError("transfer failed")]
        with self.assertRaisesRegex(RuntimeError, "transfer failed"):
            self.run_test("switch")
        self.assertEqual(self.r.multi["policy"]["mode"], 1)
        self.assertFalse(p.speed_test.RUNNING.locked())

    def test_cancel_before_switch(self):
        self.measure.side_effect = lambda *args: self.stop.set()
        with self.assertRaises(InterruptedError):
            self.run_test("switch")
        self.assertFalse(self.r.posts)

    def test_route_change(self):
        self.measure.side_effect = lambda *args: self.r.multi["policy"].update(currwan="wan_2")
        with self.assertRaisesRegex(ValueError, "Route changed"):
            self.run_test("active")

    @patch("adaptive.exit_ip", side_effect=["a", "a", "b", "b"])
    def test_host_rules(self, exit_ip):
        self.r = Fixture()
        self.assertEqual(len(self.run_test("rules")), 2)
        self.assertEqual(self.r.rules, [])

    @patch("adaptive.exit_ip", side_effect=["a","a","b"])
    def test_rule_cleanup(self, exit_ip):
        self.r = Fixture()
        self.measure.side_effect = [report(), InterruptedError]
        with self.assertRaises(InterruptedError):
            self.run_test("rules")
        self.assertFalse(self.r.rules)

    def test_statistics(self):
        x = p.stats([3, 7, None, 20, 22])
        self.assertEqual((x.typical, x.p95, x.jitter, x.loss), (13.5, 22, 3, 20))
        self.assertIsNone(p.stats([]).loss)
        self.assertIsNone(p.stats([None]).typical)
        self.assertEqual(p.delta(report(), "Download", 0), 30)
        self.assertIn("queue management", " ".join(p.advice(report())))

    def test_web_charts(self):
        root = Node()
        screen = SimpleNamespace(ui=UI(None))
        screen.table = lambda *a, **kw: app.App.table(screen,*a,**kw)
        p.display(screen, root, {"WAN1":report(), "WAN2":report()})
        markup = Renderer(False).node(root)
        self.assertEqual(markup.count("<svg"), 7)
        for text in ("WAN2", "WAN1", "+30.0", "Jitter", "500.0 Mbps"):
            self.assertIn(text, markup)
