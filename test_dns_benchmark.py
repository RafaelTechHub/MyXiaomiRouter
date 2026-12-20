from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import app
import dns_benchmark as b
import management as mg
from settings import DHCP, STATUS, WAN
from test_management import HW, MAC, PORTS, STATE

IPS = ["8.8.8.8", "1.1.1.1"]


class Simulated:
    host = "192.168.31.1"
    client_mac = MAC

    def __init__(self):
        self.multi = deepcopy(STATE)
        self.multi["policy"].update(mode=1, currwan="wan")
        self.wans = {
            k: {
                "info": {
                    "status": 1,
                    "mac": k,
                    "details": {"wanType": "dhcp", "peerdns": "1", "dns": []},
                }
            }
            for k in (WAN, mg.WAN2)
        }
        self.rules = []
        self.posts = []
        self.error = 0

    def api(self, path, data=None):
        if data is not None:
            self.posts.append((path, data))
        if path == mg.SET_PS:
            mode = data["policy[mode]"]
            self.multi["policy"].update(
                mode=mode, currwan="wan" if mode == 1 else "wan_2"
            )
            return {}
        if path == mg.N + "set_wan":
            target = mg.WAN2 if data.get("wan_name") == "WAN2" else WAN
            self.wans[target]["info"]["details"].update(
                peerdns="0", dns=[data["dns1"], data["dns2"]]
            )
            return {}
        return deepcopy(
            {
                mg.MULTI: {"multiwan": self.multi},
                mg.RULES: {"info": {"dev_policies": self.rules}},
                mg.PORTS: PORTS,
                STATUS: HW,
                mg.DIAG: {
                    "info": [
                        {"name": name, "disabled": 0, "error": self.error}
                        for name in ("wan", "wan_2")
                    ]
                },
                DHCP: {"info": {"lanIp": [{"ip": self.host, "mask": "255.255.255.0"}]}},
                **self.wans,
            }[path]
        )


class Bench(TestCase):
    def setUp(self):
        self.r = Simulated()
        self.enterContext(patch.object(b, "check_gateway"))
        self.enterContext(patch.object(b, "sleep"))
        self.enterContext(patch("time.sleep"))
        self.probe = self.enterContext(patch.object(b, "probe", return_value=12.3))

    def test_rank(self):
        self.probe.side_effect = lambda ip, host: (
            (None if host == b.HOSTS[1] else 1) if ip == IPS[0] else 15
        )
        scores = b.measure(IPS, 2)
        self.assertEqual(scores[0].ip, IPS[1])
        self.assertEqual(scores[1].passed, 8)
        self.assertEqual(scores[0].tail, 15)
        self.assertEqual(b.usable(scores), [IPS[1]])
        self.assertEqual(self.probe.call_count, 20)

    def test_candidates(self):
        self.assertEqual(b.candidates("8.8.8.8, 8.8.8.8"), IPS[:1])
        for entry in ("", "127.0.0.1", "bad", "0.0.0.0"):
            with self.assertRaises(ValueError):
                b.candidates(entry)
        self.assertFalse(b.usable(b.measure(["192.168.10.1"])))

    def test_saved_rule_in_failover(self):
        self.r.rules = [{"mac": MAC, "wan": "WAN2", "manual": 0}]
        data = {key: self.r.api(key) for key in (mg.MULTI, mg.RULES)}
        self.assertIn("Active • WAN1", b.router_policy(data[mg.MULTI]))
        data[mg.MULTI]["multiwan"]["policy"]["currwan"] = "wan_2"
        self.assertIn("Active • WAN2", b.router_policy(data[mg.MULTI]))
        self.assertEqual(list(b.benchmark(self.r, IPS, 1)), ["WAN1"])
        self.assertFalse(self.r.posts)
        self.assertEqual(list(b.benchmark(self.r, IPS, 1, True)), ["WAN1", "WAN2"])
        self.assertTrue(all(path == mg.SET_PS for path, _ in self.r.posts))
        self.assertEqual(self.r.rules[0]["wan"], "WAN2")

    def test_read_only(self):
        self.assertEqual(list(b.benchmark(self.r, IPS, 1)), ["WAN1"])
        self.assertFalse(self.r.posts)

    def test_restore_and_apply_backup(self):
        result = b.benchmark(self.r, IPS, 1, True)
        self.assertEqual(list(result), ["WAN1", "WAN2"])
        self.assertEqual([x["policy[mode]"] for _, x in self.r.posts], [2, 1])
        self.assertTrue(b.apply_pair(self.r, "WAN2", result["WAN2"], IPS))
        self.assertEqual(
            self.r.posts[-1][1],
            {
                "wan_name": "WAN2",
                "wanMode": "2.5G",
                "dns1": IPS[0],
                "dns2": IPS[1],
                "autoset": 0,
                "wanType": "dhcp",
            },
        )
        self.assertFalse(self.r.wans[WAN]["info"]["details"]["dns"])

    def test_failure_restores(self):
        def probe(*_):
            if self.r.multi["policy"]["mode"] == 2:
                raise RuntimeError("Interrupted")
            return 1

        self.probe.side_effect = probe
        with self.assertRaisesRegex(RuntimeError, "Interrupted"):
            b.benchmark(self.r, IPS, 1, True)
        self.assertEqual(self.r.multi["policy"]["mode"], 1)

    def test_restore_despite_dns_failure(self):
        def outage(*_):
            if self.r.multi["policy"]["mode"] == 2:
                self.r.error = 6
            return 8

        self.probe.side_effect = outage
        b.benchmark(self.r, IPS, 1, True)
        self.assertEqual(len(self.r.posts), 2)
        self.assertEqual(self.r.multi["policy"]["mode"], 1)
        self.assertFalse(any(k.startswith("port_map") for k in self.r.posts[-1][1]))

    def test_restore_conflict_warning(self):
        def conflict(*_):
            if self.r.multi["policy"]["mode"] == 2:
                self.r.multi["policy"]["bandwidth_wan1"] = "999"
            return 8

        self.probe.side_effect = conflict
        with self.assertRaisesRegex(RuntimeError, "RESTORE UNCONFIRMED.*WAN1"):
            b.benchmark(self.r, IPS, 1, True)
        self.assertEqual(len(self.r.posts), 1)

    def test_route_changed(self):
        def change(*_):
            self.r.multi["policy"]["currwan"] = "wan_2"
            return 5

        self.probe.side_effect = change
        with self.assertRaisesRegex(ValueError, "Route changed"):
            b.benchmark(self.r, IPS, 1)
        self.assertFalse(self.r.posts)

    def test_health_gate(self):
        self.r.error = 6
        with self.assertRaisesRegex(ValueError, "diagnostics"):
            b.benchmark(self.r, IPS, 1, True)
        self.assertFalse(self.r.posts)

    def test_block_wrong_path(self):
        self.r.multi["policy"]["mode"] = 0
        with self.assertRaisesRegex(ValueError, "Load balancing"):
            b.benchmark(self.r, IPS, 1)
        self.assertFalse(self.probe.called)

    def test_failed_final(self):
        report = b.benchmark(self.r, IPS, 1)["WAN1"]
        self.probe.return_value = None
        with self.assertRaisesRegex(ValueError, "Final DNS"):
            b.apply_pair(self.r, "WAN1", report, IPS)
        self.assertFalse(self.r.posts)

    def test_aged_or_changed(self):
        report = b.benchmark(self.r, IPS, 1)["WAN1"]
        with (
            patch.object(b, "monotonic", return_value=report[2] + 301),
            self.assertRaisesRegex(ValueError, "expired"),
        ):
            b.apply_pair(self.r, "WAN1", report, IPS)
        self.r.wans[WAN]["info"]["details"]["peerdns"] = "0"
        with self.assertRaisesRegex(ValueError, "changed"):
            b.apply_pair(self.r, "WAN1", report, IPS)
        self.assertFalse(self.r.posts)

    def test_form(self):
        ui = app.App()
        self.addCleanup(ui.destroy)
        ui.withdraw()
        ui.body = app.panel(ui)
        ui.r = self.r
        ui.data = {mg.MULTI: self.r.api(mg.MULTI), WAN: self.r.api(WAN)}
        ui.run = lambda work, done, *_: done(work())
        ui.dns_benchmark()

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def click(name):
            next(
                x
                for x in widgets(ui.body)
                if isinstance(x, app.tk.Button) and x.cget("text") == name
            ).invoke()

        with patch.object(app.messagebox, "askokcancel", return_value=False):
            click("Test both WANs…")
            self.assertFalse(self.probe.called)
            click("Test active WAN")
            click("Review WAN1 DNS…")
            self.assertFalse(self.r.posts)
