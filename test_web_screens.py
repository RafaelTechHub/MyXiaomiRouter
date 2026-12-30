import re
import unittest
from unittest.mock import patch

from werkzeug.datastructures import MultiDict

import advanced as a
import app
import dns_benchmark as b
import management as m
import settings as s
import test_adaptive as ad
import test_advanced as ta
import test_lan as tl
import test_management as tm
import test_router as tr
from web_controls import Renderer
from web_screens import BrowserScreens


def data(r):
    return {
        **r.wans,
        s.STATUS: dict(
            **tm.HW,
            count={"online": 1},
            wan={"downspeed": 0, "upspeed": 0},
            upTime=7000,
            cpu={"core": 4},
        ),
        s.NAME: {"name": "Sample", "locale": "zh"},
        s.DEV: {"list": []},
        s.WIFI: tr.W,
        s.DHCP: tr.D,
        s.BIND: {"list": [], "devicelist": []},
        **{v[0]: {v[1]: 0} for v in s.SWITCHES.values()},
        s.MESH: {
            "manual_roaming_setting": 0,
            "roaming_rssi_thr": {"2g": -65, "5g": -65},
        },
        "xqsystem/upnp": {"status": 0, "list": []},
        m.MULTI: r.api(m.MULTI),
        m.PORTS: tm.PORTS,
        m.DMZ: tm.DMZ,
        m.RULES: r.api(m.RULES),
        m.DDNS: {"list": []},
        m.PS + "game": {"game": {"enable": 1, "ports": "4"}},
        m.PS + "lag": {"lag": {"enable": 0, "ports": "", "mode": 2}},
        m.PS + "iptv": {
            "iptv": {"enable": 0, "ports": "", "profile": 0, "priority": 0, "vid": 0}
        },
        m.FILTER: {"model": 0, "enable": 0, "macfilter": []},
        m.WEB: {"open": False},
        m.TIME: {
            "time": {
                "year": 2026,
                "month": 12,
                "day": 1,
                "hour": 4,
                "min": 3,
                "sec": 2,
                "timezone": "UTC",
            }
        },
        a.VPN: {"current": {"id": "example", "auto": "0"}, "list": [ta.PROFILE]},
        a.STATE: {"status": 0},
        a.QOS: {
            "status": {"on": 1, "mode": 3},
            "band": {"upload": 100, "download": 500},
            "guest": {"percent": 0, "percent_up": 0},
            "list": [ta.CLIENT],
        },
        a.PORT: {"list": [ta.RULE]},
        a.RANGE: {"list": []},
        a.V6: {"wan6_cfg": {"ipv6_mode": "native"}},
        a.LAN6: {"lan6_cfg": {"mode": "0", "ip6assign": 64}},
        a.FIREWALL: {"code": 1},
        a.SPEED: "0",
    }


class Screens(unittest.TestCase):
    def setUp(self):
        self.r = ad.Fixture()
        self.w = BrowserScreens(self.r, "192.168.31.22")
        self.addCleanup(self.w.close)
        self.w.loaded(data(self.r))

    def test_named_graph_legends(self):
        import charts, performance, profiles, tempfile
        from pathlib import Path
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as td, patch("profiles.location", return_value=Path(td)/"routers.json"):
            host = self.w.r.host
            profiles.name_wan(host,"WAN1","Fiber")
            profiles.name_wan(host,"WAN2","ISP & B")
            render = Renderer(False, profiles.wan_formatter(host))
            samples = [SimpleNamespace(sent=10, received=9)]
            for plot, args in [
                (charts.weights, ([700,500],)),
                (charts.loss_history, ([("now", {"WAN1":samples,"WAN2":samples}, "ok")],)),
                (charts.timeline, ([],)),
                (performance.bars, ([("WAN1 down",100,"blue"),("WAN2 up",80,"blue")]," Mbps")),
            ]:
                parent = self.w.ui.panel(self.w.body)
                plot(parent,*args)
                output = render.node(parent)
                self.assertIn("WAN1 · Fiber",output)
                self.assertIn("WAN2 · ISP &amp;",output)

    def test_wan_presentation(self):
        import profiles, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td, patch("profiles.location", return_value=Path(td)/"routers.json"):
            for port, label in (("WAN1","Fiber"), ("WAN2","Cable")):
                profiles.name_wan(self.w.r.host, port, label)
            fmt = profiles.wan_formatter(self.w.r.host)
            for page in ("Multi-WAN", "DNS benchmark", "Failover test", "Internet"):
                self.w.show(page)
                self.draw()
                html = Renderer(False, fmt).node(self.w.body)
                self.assertIn("WAN1 · Fiber", html, page)
                if page == "Multi-WAN":
                    self.assertIn('value="Prefer WAN2, WAN1 backup"',html)
                    self.assertIn('Prefer WAN2 · Cable, WAN1 · Fiber backup',html)

    def test_local_wan_label(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td, patch("profiles.location",return_value=Path(td)/"routers.json"):
            self.w.show("Overview")
            self.click("Name WAN1")
            self.draw()
            self.assertEqual(self.w.modal[0],"text")
            self.w.dispatch(MultiDict({"revision":"fresh","cmd":"accept","answer":"ISP & Fiber"}))
            self.assertIn("WAN1 · ISP &amp;",self.draw())

    def draw(self):
        w = self.w
        with w.cv:
            self.assertTrue(
                w.cv.wait_for(lambda: w.modal or not (w.busy or w.executing), 3)
            )
            w.revision = "fresh"
            w.renderer = Renderer(w.busy)
            return w.renderer.node(w.body)

    def click(self, name):
        self.draw()
        key = next(
            k for k, v in self.w.renderer.actions.items() if v.props["text"] == name
        )
        self.w.dispatch(MultiDict({"revision": "fresh", "cmd": key}))

    def confirm(self):
        self.assertTrue(self.w.modal)
        self.draw()
        self.w.dispatch(MultiDict({"revision": "fresh", "cmd": "accept"}))
        self.draw()

    def test_device_branch(self):
        self.w.data[s.DEV]["list"] = [dict(name="BranchNode", online=1, type=1,
            mac="AA:BB:CC:DD:EE:FF", ip=[dict(ip="192.168.31.50")])]
        self.w.show("Overview")
        self.assertIn('aria-expanded="false"',self.draw())
        self.click("Toggle devices")
        html=self.draw()
        self.assertIn('aria-expanded="true"',html)
        self.assertEqual(html.count("BranchNode"),1)
        self.click("BranchNode\n192.168.31.50")
        self.assertIn("Edit device name",self.draw())
        self.click("Toggle devices")
        self.assertIn('aria-expanded="false"',self.draw())

    def test_toner_bar_and_history(self):
        self.w.data["_printers"] = {"192.168.31.51": {
            "name":"Office", "services":{"_ipp"}, "status":"Idle",
            "snmp":{"supply":"Black cartridge","percent":18,"alerts":["Low supply"]},
            "history":["Test timestamp UTC"]}}
        self.w.show("Overview")
        html=self.draw()
        self.assertIn("Supply remaining 18%",html)
        self.assertIn("Alert · Low supply",html)
        self.assertNotIn("Test timestamp",html)
        self.click("Status history")
        self.assertIn("Test timestamp",self.draw())
        self.click("Hide history")
        self.assertNotIn("Test timestamp",self.draw())

    def test_mdns_map(self):
        self.w.data[s.DEV]["list"] = [dict(name="NPI123", online=1, type=1,
            mac="AA:BB:CC:DD:EE:FF", ip=[dict(ip="192.168.31.50")])]
        self.w.data["_printers"] = {
            "192.168.31.50": {"name":"Test Jet","services":{"_ipp", "_printer"}},
            "192.168.31.51": {"name":"Extra Jet","services":{"_ipp"}}}
        self.w.show("Overview")
        html = self.draw()
        self.assertIn("All (2)", html)
        self.assertIn("Extra Jet", html)
        self.click("Test Jet\n192.168.31.50")
        self.assertIn("mDNS · IPP, PRINTER", self.draw())
        self.click("Extra Jet\n192.168.31.51")
        self.assertIn("Find printers on 192.168.31.51", self.draw())
        self.assertNotIn("Edit device name", self.draw())

    def test_printer_in_device_map(self):
        self.w.data[s.DEV]["list"] = [dict(name="LaserJet", online=1, type=1,
            mac="AA:BB:CC:DD:EE:FF", ip=[dict(ip="192.168.31.50")])]
        self.w.show("Overview")
        self.click("LaserJet\n192.168.31.50")
        with patch("printers.discover", return_value=[("/printers/Office",
                {"printer-name":"Office", "printer-state":3})]):
            self.click("Find printers on 192.168.31.50")
            self.assertIn("Office", self.draw())
        with patch("printers.jobs", return_value="#42 Pending"):
            self.click("View queue")
            self.assertIn("#42 Pending", self.draw())
        with patch("printers.test_page", return_value="Sent") as send:
            self.click("Print test page")
            self.draw()
            send.assert_not_called()
            self.confirm()
            send.assert_called_once_with("192.168.31.50", "/printers/Office")

    def test_device_rules(self):
        import copy
        mac = "AA:BB:CC:DD:EE:02"
        self.r.client_mac = "AA:BB:CC:DD:EE:04"
        device = dict(name="Tablet", online=1, type=2, mac=mac, isap=0, pctlv2=0,
                      authority={"wan":1}, ip=[{"ip":"192.168.31.30"}])
        self.w.data[s.DEV] = {"list":[device]}
        self.w.data[m.FILTER] = dict(model=0, enable=1, macfilter=[])
        self.w.show("Overview")
        self.click("Tablet\n192.168.31.30")
        self.assertIn("Block Wi-Fi", self.draw())
        self.click("Block internet")
        self.draw()
        self.assertTrue(self.w.modal)
        self.assertFalse(self.r.posts)
        live = copy.deepcopy(self.w.data)
        requests = []
        def api(path):
            if path.startswith("xqsystem/set_mac_filter?"):
                requests.append(path)
                live[s.DEV]["list"][0]["authority"]["wan"] = 0
                return {}
            return live[path]
        with patch.object(self.r, "api", side_effect=api), patch("app.network_snapshot",return_value=live):
            self.confirm()
        self.assertEqual(requests, ["xqsystem/set_mac_filter?mac=AA%3ABB%3ACC%3ADD%3AEE%3A02&wan=0"])
        self.click("Tablet\n192.168.31.30")
        self.assertIn("Allow internet", self.draw())
        self.w.peer = "192.168.31.30"
        self.w.show("Overview")
        self.click("Tablet\n192.168.31.30")
        self.assertNotIn("Allow internet",self.draw())

    def test_device_map(self):
        from test_connections import archive

        self.w.data[s.DEV]["list"] = [
            dict(name="<Tablet>", online="1", type=2, mac="AA:BB:CC:DD:EE:FF",
                 ip=[dict(ip="192.168.31.50")], statistics=dict(online="60")),
            dict(name="Sleeping", online=0),
        ]
        self.w.show("Overview")
        html = self.draw()
        self.assertIn("&lt;Tablet&gt;", html)
        self.assertNotIn("Sleeping", html)
        self.click("<Tablet>\n192.168.31.50")
        self.assertIn("Online 0h 1m", self.draw())
        with patch.object(m, "system_log_data", return_value=archive()):
            self.click("Show disconnect history")
            html = self.draw()
            self.assertIn("Excessive retries", html)
            self.assertNotIn("Channel 44 (5220 MHz)", html)

    @patch("profiles.device_names", return_value={"AA:BB:CC:DD:EE:FF": "Sam & Pat"})
    def test_device_spokes(self, _):
        first = {"name": "Tablet", "online": 1, "type": 2, "mac": "aa-bb-cc-dd-ee-ff"}
        self.w.data[s.DEV]["list"] = [first, dict(first, mac="AA:BB:CC:DD:EE:FF")]
        self.w.data[s.DEV]["list"].extend(
            {"name": f"Client {i}", "online": 1, "type": 3} for i in range(9)
        )
        self.w.show("Overview")
        html = self.draw()
        self.assertIn('class="spokes"', html)
        self.assertIn("All (10)", html)
        self.assertIn("Sam &amp; Pat", html)
        self.assertEqual(html.count('class="branch"'), 10)
        # Ten clients, the hub and two network path icons.
        self.assertEqual(html.count('class="node-icon"'), 13)
        self.assertNotIn("Next nodes", html)
        self.click("2.4 GHz (1)")
        self.assertEqual(self.draw().count('class="branch"'), 1)
        self.click("Sam & Pat\nNo address")
        self.assertIn("Router name: Tablet", self.draw())
        with patch.object(self.w, "edit_device_name") as edit:
            self.click("Edit device name")
            self.draw()
            edit.assert_called_once_with(first)

    def test_port_translations(self):
        ports = dict(ports=[
            dict(port="1", service="聚合口"),
            dict(port="2", service="游戏网口"),
            dict(port="3", service="Custom name"),
        ])
        self.w.data[m.PORTS] = ports
        self.w.show("Ethernet ports")
        html = self.draw()
        for label in ("Gaming port", "Link aggregation", "Custom name"):
            self.assertIn(f"<td>{label}</td>", html)
        self.assertNotIn("游戏网口", html)
        self.assertEqual(m.free_ports(ports, "game"), ["2"])
        self.assertEqual(m.free_ports(ports, "wan2"), [])

    def test_prefill_mask_and_hide(self):
        sample = dict(tr.W, info=[dict(x, password="test-only<&123") for x in tr.W["info"]])
        with patch.object(self.r, "api", return_value=sample):
            self.w.show("Wireless")
            html = self.draw()
            self.assertNotIn("test-only", html)
            self.assertIn("replace to change", html)
            self.click("Show")
            self.assertIn("test-only&lt;&amp;123", self.draw())
            self.click("Hide")
            self.assertNotIn("test-only", self.draw())
        self.assertFalse(self.r.posts)

    def test_pairing_view(self):
        self.w.show("Wireless")
        with patch("wifi_wps.detect", return_value=None):
            self.click("Pair devices · QR and WPS")
            html = self.draw()
        self.assertIn("Guest Wi-Fi QR", html)
        self.assertIn("Show Wi-Fi QR", html)
        self.assertIn("does not advertise", html)
        self.click("Back to Wireless")
        self.assertIn("Save wireless settings", self.draw())
        self.assertFalse(self.r.posts)

    def test_compatible_forms(self):
        from test_model_controls import AX3000
        self.r = AX3000()
        self.w = BrowserScreens(self.r, "192.168.31.22", compatibility=True)
        self.addCleanup(self.w.close)
        self.w.loaded(s.snapshot(self.r))
        for page, text in (("Overview", "Downloading"), ("DHCP", "Save DHCP"),
                           ("Internet", "Save WAN DNS"), ("Wireless", "Save wireless settings")):
            self.w.show(page)
            self.assertIn(text, self.draw())
        self.assertFalse(self.r.posts)

    def test_detected_control(self):
        from test_model_controls import Device
        self.r = Device()
        self.w = BrowserScreens(self.r, "192.168.31.22", compatibility=True)
        self.addCleanup(self.w.close)
        self.w.loaded(s.snapshot(self.r))
        self.assertIn("Target wake time", self.draw())
        with patch("app.network_snapshot", side_effect=s.snapshot):
            self.click("Enable")
            self.draw()
            self.assertFalse(self.r.posts)
            self.confirm()
            self.assertIn("Disable", self.draw())
            self.assertEqual(self.r.posts, [("xqnetwork/set_twt", {"on": 1})])

    def test_compatibility_pages(self):
        self.r.https = True
        view = BrowserScreens(self.r, "192.168.31.22", compatibility=True)
        self.addCleanup(view.close)
        snapshot = data(self.r)
        snapshot[s.STATUS] = {"hardware": {"platform": "Other", "version": "1"}}
        view.loaded(snapshot)
        self.assertEqual(set(view.links), {"Overview", "Network health", "Devices", "Wireless", "DHCP", "Internet", "Reservations"})
        for page in view.links:
            view.show(page)
            self.assertTrue(Renderer(False).node(view.body))
        view.show("Wireless")
        html = Renderer(False).node(view.body)
        self.assertIn("Pair devices", html)
        self.assertNotIn("Save wireless settings", html)
        self.assertFalse(self.r.posts)

    def test_speed_test_confirmation(self):
        self.w.show("Internet")
        result = {"Download": (80, 10000000, 1), "Upload": (16, 2000000, 1)}
        with patch("speed_test.measure", return_value=result) as measure:
            self.click("Run speed test")
            measure.assert_not_called()
            self.confirm()
            markup = self.draw()
            self.assertIn("80.00 Mbps", markup)
            self.assertIn("16.00 Mbps", markup)
            measure.assert_called_once()
        self.assertFalse(self.r.posts)

    def test_screens(self):
        self.assertCountEqual(self.w.links, app.App.pages)
        for title in self.w.pages:
            with self.subTest(title=title):
                if title in ("VPN", "QoS"):
                    self.w.data[m.MULTI]["multiwan"]["enable"] = 0
                else:
                    self.w.data[m.MULTI]["multiwan"]["enable"] = 1
                with self.w.cv:
                    self.w.show(title)
                html = self.draw()
                self.assertNotIn("Some settings are unavailable", html, title)
                self.assertTrue(html, title)
                self.assertNotIn("test-only", html)
        self.assertEqual(self.r.posts, [])

    def test_failover_disables_weights(self):
        self.w.show("Multi-WAN")
        self.assertIn("WAN1 capacity", self.draw())
        mode = next(
            v
            for v in self.w.renderer.fields.values()
            if v.props.get("text") == "Routing mode"
        )
        mode.var.set("Prefer WAN1, WAN2 backup")
        html = self.draw()
        self.assertIn("Weights disabled", html)
        self.assertNotIn("capacity (Mbps)", html)
        mode.var.set("Load balancing")
        self.assertIn("WAN1 capacity", self.draw())
        self.w.data[m.MULTI]["multiwan"]["policy"]["mode"] = 1
        self.w.show("Internet")
        html = self.draw()
        self.assertIn("Preferred", html)
        self.assertIn("Backup", html)
        self.assertNotIn("Configured shares", html)
        self.assertFalse(self.r.posts)

    def test_turn_off_uses_preferred_link(self):
        self.w.show("Multi-WAN")
        with patch.object(self.w, "apply") as save:
            for index in (1, 2):
                self.click("Prefer WAN" + str(index))
                plan = save.call_args.args[3]
                self.assertEqual(plan["enable"], 1)
                self.assertEqual(plan["policy[mode]"], index)
                self.assertEqual(plan["port_map[1][port]"], "2")
        self.assertIn(
            "Backup WAN2 is active",
            app.failover_status({"mode": 1, "currwan": "wan_2"}),
        )
        self.assertIn(
            "preferred and active", app.failover_status({"mode": 1, "currwan": "wan"})
        )

    def test_wan1_manual_dhcp(self):
        dns = ["8.8.8.8", "8.8.4.4"]
        self.w.data[s.WAN]["info"]["details"] = {
            "wanType": "dhcp",
            "dns": dns,
            "peerdns": "0",
        }
        self.w.show("WAN settings")
        html = self.draw()
        self.assertIn('value="DHCP" selected', html)
        self.assertIn('value="Manual" selected', html)
        self.assertNotIn("ISP username", html)
        with patch.object(self.w, "apply") as save:
            self.click("Save IPv4")
            args = save.call_args.args
            self.assertEqual(args[1], s.WAN)
            self.assertEqual(
                args[3],
                {"wanType": "dhcp", "dns1": dns[0], "dns2": dns[1], "autoset": 0},
            )
            self.assertTrue(args[4](self.w.data[s.WAN]))
            self.w.data[s.WAN]["info"]["details"]["peerdns"] = "1"
            self.assertFalse(args[4](self.w.data[s.WAN]))
            control = next(
                v
                for v in self.w.renderer.fields.values()
                if v.props.get("text") == "DNS configuration"
            )
            control.var.set("Automatic")
            self.click("Save IPv4")
            self.assertEqual(
                save.call_args.args[3],
                {"wanType": "dhcp", "dns1": "", "dns2": "", "autoset": 1},
            )

    def test_missing_protocol_recovery(self):
        reply = {"info": {"details": {"dns": ["8.8.8.8", "8.8.4.4"]}}}
        self.w.data[s.WAN] = reply
        self.w.show("WAN settings")
        self.assertIn("Choose…", self.draw())
        with patch.object(self.w, "apply") as save:
            self.click("Save IPv4")
            save.assert_not_called()
        with patch.object(
            self.r,
            "api",
            return_value={
                "ipv4": {
                    "code": 0,
                    "proto": "dhcp",
                    "ip": {"address": "192.0.2.5", "mask": "255.255.255.0"},
                    "gw": "192.0.2.1",
                }
            },
        ):
            self.w.data[s.WAN] = s.primary_status(self.r, reply)
        self.w.show("WAN settings")
        html = self.draw()
        self.assertIn('value="DHCP" selected', html)
        self.assertIn("255.255.255.0", html)
        self.assertNotIn("ISP password", html)
        self.assertNotIn("wanType", reply["info"]["details"])

    def test_adaptive(self):
        self.w.show("Adaptive balancing")
        with patch("adaptive.compare", return_value=ad.REPORT):
            self.click("Enable automatic…")
            self.confirm()
            self.assertIn("Stop and restore baseline", self.draw())
            self.click("Stop and restore baseline")
            self.assertIsNone(self.w.balance)
            self.assertIn("Recent loss", self.draw())

    def test_assess_both_internet(self):
        from test_performance import report
        self.w.show("Internet")
        with patch("performance.assess", return_value={"WAN1": report(), "WAN2": report()}) as assess:
            self.click("Compare WAN1 and WAN2")
            self.draw()
            assess.assert_not_called()
            self.confirm()
            html = self.draw()
            self.assertIn("Original routing verified", html)
            self.assertIn("WAN2 · Bufferbloat", html)
            self.assertEqual(assess.call_args.args[1], "rules")
            self.assertFalse(self.r.posts)

    def test_dns(self):
        with self.w.cv:
            self.w.show("DNS benchmark")
        scores = [b.Score(ip, 10, 10, 3, 4) for ip in ["8.8.8.8", "1.1.1.1"]]
        with patch(
            "dns_benchmark.benchmark", return_value={"WAN1": (scores, {}, None)}
        ) as bench:
            self.click("Test active WAN")
            self.assertIn("DNS results", self.draw())
            bench.assert_called_once()
            self.assertFalse(self.r.posts)

    def test_replay(self):
        self.w.show("Multi-WAN")
        self.draw()
        self.w.dispatch(
            MultiDict({"revision": "expired", "cmd": "page", "page": "System"})
        )
        self.assertEqual(self.w.current, "Multi-WAN")

    def test_dialog_cancel(self):
        self.w.show("Adaptive balancing")
        self.click("Test once…")
        self.draw()
        self.w.dispatch(MultiDict({"revision": "fresh", "cmd": "cancel"}))
        self.draw()
        self.assertFalse(self.r.posts)

    def test_files(self):
        from io import BytesIO
        from pathlib import Path
        from werkzeug.datastructures import FileStorage

        self.w.show("Firmware")
        with patch(
            "advanced.inspect_image", return_value=("1.0.65", "a" * 64)
        ) as inspect:
            self.click("Inspect firmware file")
            self.draw()
            self.assertEqual(self.w.modal[0], "upload")
            self.w.dispatch(
                MultiDict({"revision": "fresh", "cmd": "accept"}),
                FileStorage(BytesIO(b"sample"), filename="../../outside.bin"),
            )
            self.draw()
            inspect.assert_called_once_with(b"sample")
            self.assertNotIn("outside", str(list(Path(self.w.files.name).iterdir())))
        self.w.show("Overview")
        self.assertFalse(list(Path(self.w.files.name).iterdir()))

    def test_browser_baseline_cleanup(self):
        self.w.show("Adaptive balancing")
        with (
            patch("adaptive.compare", return_value=ad.REPORT),
            patch("management.save_dual") as save,
        ):
            self.click("Enable automatic…")
            self.confirm()
            manager = self.w.balance
            with patch.object(manager, "apply") as apply:
                manager.adjusted = "WAN2"
                self.w.close()
                self.assertEqual(apply.call_args.args[1], "")
                save.assert_not_called()

    def test_download_lifetime(self):
        from pathlib import Path

        def export(r, path):
            with open(path, "xb") as output:
                output.write(b"example")

        self.w.show("Firmware")
        with patch("advanced.backup", side_effect=export):
            self.click("Create backup")
            self.draw()
        path, name = next(iter(self.w.downloads.values()))
        self.assertTrue(Path(path).is_file())
        self.assertTrue(name.endswith(".gz"))
        self.w.show("Overview")
        self.assertFalse(Path(path).exists())


class Routes(unittest.TestCase):
    def test_authenticated_navigation(self):
        browser = tl.Browser()
        browser.setUp()
        self.addCleanup(browser.doCleanups)
        self.addCleanup(browser.app.shutdown)
        csrf = browser.login()

        def get():
            return browser.c.get("/settings", base_url=tl.URL).text

        with patch("app.snapshot", return_value=data(ad.Fixture())), patch("printer_mdns.discover", return_value={}):
            get()
            html = get()
            revision = re.search('name="revision" value="([^"]+)"', html)[1]

            def post(key):
                return browser.c.post(
                    "/settings",
                    base_url=tl.URL,
                    headers={"Origin": tl.URL},
                    data={
                        "cmd": "page",
                        "page": "Adaptive balancing",
                        "csrf": key,
                        "revision": revision,
                    },
                )

            self.assertEqual(post("bad").status_code, 403)
            self.assertEqual(post(csrf).status_code, 303)
            self.assertIn("Test once", get())
