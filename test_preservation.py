"""Simulate RN02 dropping an IP protocol or resetting DNS after a policy change."""

from unittest import TestCase
from unittest.mock import patch

import dns_benchmark as bench
import management as mg
import settings as s
from test_dns_benchmark import Simulated
from test_management import PORTS


class ReloadingRouter(Simulated):
    def __init__(self):
        super().__init__()
        self.reset = []
        self.refuse = False
        self.lost_reply = False
        for row in self.wans.values():
            row["info"]["details"].update(peerdns="0", dns=list(mg.GOOGLE_DNS))

    def api(self, path, data=None):
        if path == mg.SET_PS:
            result = super().api(path, data)
            self.multi["enable"] = data["enable"]
            for key in self.reset:
                self.wans[key]["info"]["details"] = {"dns": [], "peerdns": "1"}
            return result
        if path == mg.N + "set_wan":
            if self.refuse:
                self.posts.append((path, data))
                raise RuntimeError("No response")
            key = mg.WAN2 if data.get("wan_name") == "WAN2" else s.WAN
            self.wans[key]["info"]["details"]["wanType"] = data["wanType"]
            result = super().api(path, data)
            if self.lost_reply:
                raise RuntimeError("Router reloading")
            return result
        return super().api(path, data)


class Preservation(TestCase):
    def setUp(self):
        self.enterContext(patch("time.sleep"))
        self.enterContext(patch.object(bench, "sleep"))
        self.r = ReloadingRouter()

    def plan(self, mode):
        return mg.dual(self.r.multi, PORTS, True, mode, "2", "100", "50")

    def switch(self, mode="Load balancing", both=True):
        return mg.save_dual(self.r, self.plan(mode), self.r.api(mg.MULTI), both=both)

    def verified(self):
        for path in (s.WAN, mg.WAN2):
            self.assertTrue(mg.google_dhcp(mg.wan_details(self.r, path)))

    def test_enable_repairs_both_and_targets_ports(self):
        self.r.multi["enable"] = 0
        self.r.reset = [s.WAN, mg.WAN2]
        self.switch("Prefer WAN1, WAN2 backup")
        self.verified()
        self.assertEqual(len(self.r.posts), 3)
        common = {"wanType": "dhcp", "dns1": "8.8.8.8", "dns2": "8.8.4.4", "autoset": 0}
        self.assertEqual(
            self.r.posts[1],
            (mg.N + "set_wan", {**common, "wan_name": "WAN2", "wanMode": "2.5G"}),
        )
        self.assertEqual(self.r.posts[2], (mg.N + "set_wan", common))

    def test_preserved_without_extra_writes(self):
        self.switch()
        self.switch("Prefer WAN2, WAN1 backup")
        self.verified()
        self.assertEqual([p for p, _ in self.r.posts], [mg.SET_PS] * 2)

    def test_automatic_protection_and_lost_reply(self):
        self.r.reset = [s.WAN]
        self.r.lost_reply = True
        self.switch(both=False)
        self.verified()
        self.assertEqual(len(self.r.posts), 2)
        self.assertNotIn("wan_name", self.r.posts[1][1])

    def test_same_policy_repair(self):
        self.r.wans[mg.WAN2]["info"]["details"]["peerdns"] = "1"
        self.switch("Prefer WAN1, WAN2 backup")
        self.verified()
        self.assertEqual(len(self.r.posts), 1)
        self.assertEqual(self.r.posts[0][1]["wan_name"], "WAN2")

    def test_failed_repair_not_repeated(self):
        self.r.reset = [s.WAN]
        self.r.refuse = True
        with self.assertRaisesRegex(RuntimeError, "WAN1 did not retain"):
            self.switch()
        self.assertEqual(len(self.r.posts), 2)

    def test_non_dhcp_is_not_overwritten(self):
        for mode in ("pppoe", "static"):
            self.r.wans[s.WAN]["info"]["details"]["wanType"] = mode
            with self.assertRaisesRegex(RuntimeError, "different protocol"):
                self.switch()
        self.assertFalse(self.r.posts)

    def test_stale_policy(self):
        self.r.wans[s.WAN]["info"]["details"] = {}
        with self.assertRaisesRegex(RuntimeError, "Routing policy changed"):
            mg.verify_google(self.r, self.plan("Load balancing"), ("WAN1",))
        self.assertFalse(self.r.posts)

    def test_temporary_test_and_restore(self):
        self.r.reset = [s.WAN, mg.WAN2]
        with (
            patch.object(bench, "probe", return_value=10),
            patch.object(bench, "check_gateway"),
        ):
            bench.benchmark(self.r, list(mg.GOOGLE_DNS), 1, True)
        self.verified()
        self.assertEqual(self.r.multi["policy"]["mode"], 1)
        self.assertEqual(sum(p == mg.N + "set_wan" for p, _ in self.r.posts), 4)
