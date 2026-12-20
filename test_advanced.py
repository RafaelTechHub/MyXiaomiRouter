import tempfile, unittest
from unittest.mock import Mock, patch
from pathlib import Path
import advanced as a
from router import Router
from settings import STATUS, WAN

LAN = dict(ip="192.168.31.1", mask="255.255.255.0")
HW = {"hardware": dict(platform="RN02", version="1.0.64")}
STATIC = dict(
    ip="10.0.0.2", mask="255.255.255.0", gateway="10.0.0.1", dns1="10.0.0.1", dns2=""
)
RULE = dict(name="Sample", proto=1, srcport=8080, destip="192.168.31.10", destport=80)
PROFILE = dict(
    oname="Office",
    server="vpn.example.org",
    username="sample",
    proto="l2tp",
    id="example",
)
CLIENT = dict(
    mac="02:00:00:00:00:01", qos=dict(upmax=10, downmax=15), port=1, name="Work PC"
)


class Network(unittest.TestCase):
    def test_static(self):
        p = a.wan_payload("Static IPv4", STATIC, LAN)
        details = dict(
            wanType="static",
            ipaddr=STATIC["ip"],
            netmask=STATIC["mask"],
            gateway=STATIC["gateway"],
            dns=[STATIC["dns1"]],
        )
        self.assertTrue(a.wan_matches(dict(info=dict(details=details)), p))
        details["dns"] = []
        self.assertFalse(a.wan_matches(dict(info=dict(details=details)), p))

    def test_static_validation(self):
        for changes in (
            dict(ip="10.0.0.0"),
            dict(gateway="10.0.1.1"),
            dict(ip="192.168.31.4", gateway="192.168.31.1"),
            dict(mask="0.0.0.255"),
            dict(dns1=""),
        ):
            with self.assertRaises(ValueError):
                a.wan_payload("Static IPv4", STATIC | changes, LAN)

    def test_pppoe(self):
        v = STATIC | dict(
            username="isp", password="example", mtu="1492", service="", special="No"
        )
        self.assertEqual(a.wan_payload("PPPoE", v, LAN)["mtu"], 1492)
        with self.assertRaises(ValueError):
            a.wan_payload("PPPoE", v | dict(mtu="1500"), LAN)

    def test_dhcp(self):
        p = a.wan_payload("DHCP", dict(dns1="", dns2=""), LAN)
        self.assertEqual(p["autoset"], 1)
        self.assertTrue(
            a.wan_matches(dict(info=dict(details=dict(wanType="dhcp", peerdns="1"))), p)
        )

    def test_speed(self):
        self.assertEqual(
            a.speed(
                '<select id="speedselect"><option value="0" selected="selected">Auto</option></select>'
            ),
            "0",
        )
        with self.assertRaises(RuntimeError):
            a.speed("")

    def test_firewall_state(self):
        r = Router(LAN["ip"])
        r.prefix = "/;stok=example"
        r.session.request = Mock(
            return_value=Mock(status_code=200, json=lambda: {"code": 1})
        )
        self.assertEqual(r.api(a.FIREWALL)["code"], 1)
        r.session.request.return_value.json = lambda: {"code": "1"}
        self.assertEqual(r.api(a.FIREWALL)["code"], 1)
        with self.assertRaises(RuntimeError):
            r.api(a.N + "set_ipv6_firewall", dict(mode=1))
        with self.assertRaises(RuntimeError):
            r.api(a.QOS)

    def test_ipv6(self):
        v = dict(
            ip6addr="2001:db8::1",
            ip6gw="fe80::1",
            ip6prefix="2001:db8:abcd::",
            ip6prefixlen="56",
            dns1="2001:db8::53",
            dns2="",
        )
        p = a.ipv6_payload("static", v, "dhcp")
        self.assertTrue(a.match6(dict(wan6_cfg=p | dict(dns=[v["dns1"]])), p))
        with self.assertRaises(ValueError):
            a.ipv6_payload("static", v | dict(ip6prefixlen="96"), "dhcp")
        with self.assertRaises(ValueError):
            a.ipv6_payload("pi_relay", {}, "pppoe")

    def test_v6_dns(self):
        p = a.ipv6_payload("dhcpv6", dict(dns1="", dns2="", nat="Disabled"), "dhcp")
        self.assertEqual(p["autosetipv6"], 0)
        self.assertFalse(a.match6(dict(wan6_cfg=p | dict(peerdns=0)), p))

    def test_vpn(self):
        p = a.profile("Office", "L2TP", "vpn.example.org", "user", "sample")
        self.assertNotIn("id", p)
        self.assertEqual(
            a.profile("Office", "PPTP", "10.0.0.1", "user", "sample", "x")["id"], "x"
        )
        for host in [
            "https://example.org",
            "127.0.0.1",
            "999.1.1.1",
            "invalid host",
            "",
        ]:
            with self.assertRaises(ValueError):
                a.profile("Office", "L2TP", host, "user", "sample")

    def test_secret_filter(self):
        d = {WAN: {"info": {"details": {"password": "private"}}}}
        r = Mock()
        r.api.side_effect = lambda k: {
            a.VPN: dict(
                current=dict(password="private"), list=[dict(password="private")]
            ),
            a.V6: dict(wan6_cfg=dict(password="private")),
        }[k]
        a.read_extra(r, d)
        self.assertNotIn("private", str(d))

    def test_port(self):
        p = a.redirect(LAN, [], "Sample", "TCP", RULE["destip"], "8080", "", "80")
        self.assertTrue(a.rule_matches(RULE, p))
        self.assertFalse(a.rule_matches(RULE | dict(destport=90), p))

    def test_range(self):
        p = a.redirect(LAN, [RULE], "Sample", "UDP", RULE["destip"], "8000", "9000", "")
        self.assertTrue(
            a.rule_matches(RULE | dict(proto=2, srcport=dict(f=8000, t=9000)), p)
        )

    def test_bad_rules(self):
        for ip, start, end in [
            (LAN["ip"], "1", ""),
            ("10.0.0.1", "1", ""),
            (RULE["destip"], "0", ""),
            (RULE["destip"], "65536", ""),
            (RULE["destip"], "8000", "8080"),
            (RULE["destip"], "12", "10"),
        ]:
            with self.assertRaises(ValueError):
                a.redirect(LAN, [RULE], "Sample", "TCP + UDP", ip, start, end, "")

    def test_qos(self):
        self.assertEqual(a.amount("8.25", 8), 8.25)
        for s in ["NaN", "-1", "1.000", "10001", "0"]:
            with self.assertRaises(ValueError):
                a.amount(s, 0.01)

    def test_limits(self):
        p = a.limits(
            [CLIENT, CLIENT | dict(mac="other"), CLIENT | dict(port=3)],
            CLIENT["mac"],
            2,
            3,
        )
        x = a.json.loads(p["data"])
        self.assertEqual([v["maxdown"] for v in x], [3, 15])


class Firmware(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path("miwifi_rn02_firmware_10c85_1.0.64.bin")
        if cls.path.exists():
            cls.data = cls.path.read_bytes()

    def test_bad_image(self):
        with self.assertRaises(ValueError):
            a.inspect_image(b"HDR1")

    def test_original(self):
        if not self.path.exists():
            self.skipTest("Original ROM absent")
        version, digest = a.inspect_image(self.data)
        self.assertEqual(version, "1.0.64")
        self.assertEqual(
            digest, "eb83af46983b7e24fe12cffa6c2b8b4b6d214337615ad29aee3c0b3fb37d6d97"
        )
        for b in [self.data[:-1], self.data.replace(b"RN02", b"RN03", 1)]:
            with self.assertRaises(ValueError):
                a.inspect_image(b)

    @patch("advanced.transfer")
    @patch("advanced.inspect_image", return_value=("1.0.65", "digest"))
    @patch("advanced.read_file", return_value=b"data")
    def test_install_sequence(self, read, inspect, upload):
        r = Mock()
        r.prefix = "/;stok=example"
        r.api.return_value = HW
        r.request.return_value = 'xqsystem/upload_rom "infileupload":"1"'
        upload.return_value = {"code": 0}
        self.assertEqual(a.install(r, "sample.bin", "digest"), "1.0.65")
        r.api.assert_called_with("xqsystem/flash_rom?custom=1")
        self.assertTrue(upload.call_args.args[-1])
        r.api.reset_mock()
        upload.return_value = {"downgrade": 1}
        with self.assertRaises(ValueError):
            a.install(r, "sample.bin", "digest")
        r.api.assert_called_once_with(STATUS)
        upload.reset_mock()
        with self.assertRaises(ValueError):
            a.install(r, "sample.bin", "changed")
        inspect.return_value = ("1.0.63", "digest")
        with self.assertRaises(ValueError):
            a.install(r, "sample.bin", "digest")
        upload.assert_not_called()

    @patch("advanced.transfer")
    def test_backup(self, transfer):
        r = Mock()
        r.api.side_effect = [HW, dict(file="config.tar.gz"), HW, HW, {"code": 0}]
        transfer.return_value = b"\x1f\x8barchive"
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "settings.gz"
            a.backup(r, path)
            self.assertEqual(path.read_bytes(), transfer.return_value)
            transfer.return_value = {
                "des": {"keys": {"mi_wifi_info": "Wi-Fi", "unknown": "other"}}
            }
            keys = a.stage_restore(r, path)
            self.assertEqual(keys, ["mi_wifi_info"])
            a.restore(r, keys)
            r.api.assert_called_with("misystem/c_restore?keys=mi_wifi_info")

    def test_transfer(self):
        r = Router(LAN["ip"])
        r.prefix = "/;stok=example"
        from unittest.mock import MagicMock

        r.session.request = MagicMock()
        res = r.session.request.return_value.__enter__.return_value
        res.status_code = 200
        res.json.return_value = {"code": 0}
        a.transfer(r, "xqsystem/upload_rom", ("sample.bin", b"data"), True)
        self.assertEqual(
            r.session.request.call_args.args[1],
            "http://192.168.31.1/uploadfile/cgi-bin/luci/;stok=example/api/xqsystem/upload_rom",
        )
        res.status_code = 302
        with self.assertRaises(ValueError):
            a.transfer(r, "misystem/c_download/config.gz")


class Desktop(unittest.TestCase):
    def test_populated_views(self):
        import app

        ui = app.App()
        ui.withdraw()
        self.addCleanup(ui.destroy)
        ui.report_callback_exception = lambda *e: self.fail(str(e[1]))
        ui.dashboard((Mock(host=LAN["ip"]), {STATUS: HW}))
        ui.data.update(
            {
                a.VPN: dict(current=dict(id="example", auto="0"), list=[PROFILE]),
                a.STATE: dict(status=0),
                a.QOS: dict(
                    status=dict(on=1, mode=3),
                    band=dict(upload=100, download=500),
                    guest=dict(percent=0, percent_up=0),
                    list=[CLIENT],
                ),
                a.PORT: dict(list=[RULE]),
                a.RANGE: dict(list=[]),
                WAN: dict(info=dict(details=dict(wanType="dhcp"))),
                a.V6: dict(wan6_cfg=dict(ipv6_mode="native")),
                a.LAN6: dict(lan6_cfg=dict(mode="0", ip6assign=64)),
                a.FIREWALL: dict(code=1),
                a.SPEED: "0",
            }
        )

        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)

        for title, button in [
            ("WAN settings", "Save LAN IPv6"),
            ("VPN", "Disconnect VPN"),
            ("QoS", "Save device limits"),
            ("Port forwarding", "Add rule"),
            ("Firmware", "Inspect firmware file"),
        ]:
            ui.show(title)
            ui.update()
            controls = list(walk(ui.body))
            self.assertIn(
                button,
                [w.cget("text") for w in controls if isinstance(w, app.tk.Button)],
            )
            if title == "WAN settings":
                for w in controls:
                    if (
                        isinstance(w, app.ttk.Combobox)
                        and w.winfo_exists()
                        and w.get()
                        in (
                            "DHCP",
                            "Native",
                        )
                    ):
                        for value in w.cget("values"):
                            w.set(value)
            if title == "Port forwarding":
                tree = next(w for w in controls if isinstance(w, app.ttk.Treeview))
                tree.selection_set(tree.get_children()[0])
                ui.apply = Mock()
                next(
                    w
                    for w in controls
                    if isinstance(w, app.tk.Button)
                    and w.cget("text") == "Remove selected"
                ).invoke()
                self.assertEqual(ui.apply.call_args.args[3], dict(port=8080, proto=1))
