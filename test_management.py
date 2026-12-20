import unittest, threading, json
from unittest.mock import Mock, call, patch
import management as m
from settings import save, STATUS
from test_advanced import HW

PORTS = dict(
    ports=[
        dict(port=str(n), service=s)
        for n, s in enumerate(("WAN", "WAN2", "LAN", "game"), 1)
    ]
)
STATE = dict(
    enable=1,
    policy=dict(mode=0, bandwidth_wan1="100", bandwidth_wan2="50"),
    port_map=[dict(name="WAN1", port="1"), dict(name="WAN2", port="2")],
)
MAC = "02:11:22:33:44:55"
RULE = dict(mac=MAC, oname="Office", manual="1", wan="WAN1")
DMZ = dict(status=0, lanip="192.168.31.1", lanmask="255.255.255.0")
OFFER = dict(needUpdate=1, fileSize=33000000, version="1.0.65")


class Services(unittest.TestCase):
    def profile(
        self, provider="Cloudflare", host="vpn.example.org", family="IPv4", wan="WAN1"
    ):
        return m.ddns(provider, host, "admin", "example", wan, family, "5", "1")

    def test_providers(self):
        for title, ident in m.PROVIDERS.items():
            p = self.profile(title)
            self.assertEqual(p["id"], ident)
            self.assertEqual(p["username"], "Bearer" if ident == 8 else "admin")

    def test_hostname(self):
        for host in (
            "http://domain.test",
            "localhost",
            "bad host.example",
            "127.0.0.1",
            "-bad.test",
            "a..org",
        ):
            with self.assertRaises(ValueError):
                self.profile(host=host)
        self.assertEqual(self.profile(host="Example.COM.")["domain"], "example.com")

    def test_ipv6(self):
        with self.assertRaises(ValueError):
            self.profile(wan="WAN2", family="IPv6")
        self.assertEqual(self.profile(family="IPv4 and IPv6")["iptype"], 2)

    def test_readback(self):
        r = Mock()
        p = self.profile()
        r.api.return_value = p | dict(password="masked")
        reply = dict(list=[dict(id="8", enabled=1)])
        self.assertTrue(m.ddns_matches(r, reply, p))
        r.api.return_value["forceinterval"] = 2
        self.assertFalse(m.ddns_matches(r, reply, p))

    def test_redact(self):
        d = {}
        r = Mock()
        r.api.side_effect = lambda path: {
            m.DDNS: dict(list=[dict(username="private", password="private")]),
            m.WAN2: dict(info=dict(details=dict(password="private"))),
        }[path]
        m.read(r, d)
        self.assertNotIn("private", str(d))

    def test_dmz(self):
        for ip in (
            "192.168.31.1",
            "192.168.31.0",
            "192.168.31.255",
            "10.0.0.1",
            "0.0.0.0",
        ):
            with self.assertRaises(ValueError):
                m.target(DMZ, ip)
        self.assertEqual(m.target(DMZ, "192.168.31.8")["ip"], "192.168.31.8")
        with self.assertRaises(ValueError):
            m.target(DMZ | dict(status=2), "192.168.31.8")

    def test_conflict(self):
        r = Mock()
        r.api.side_effect = [DMZ, dict(list=[]), dict(list=[{}])]
        with self.assertRaises(ValueError):
            m.preflight(r, m.DMZ, "xqsystem/set_dmz", dict(ip="192.168.31.9"), DMZ)

    @patch("time.sleep")
    def test_off(self, _):
        r = Mock()
        r.api.side_effect = [HW, {}, {}, DMZ]
        save(r, m.DMZ, "xqsystem/dmz_off", {}, lambda y: y["status"] == 0, True)
        self.assertEqual(
            r.api.call_args_list,
            [
                call(STATUS),
                call("xqsystem/dmz_off"),
                call("xqsystem/dmz_reload"),
                call(m.DMZ),
            ],
        )

    def test_policy(self):
        p = m.policy([RULE], MAC, "WAN2")
        self.assertEqual(p["oname"], "Office")
        self.assertEqual(p["opt"], 0)
        self.assertEqual(m.policy([RULE], MAC, "WAN2", delete=True)["wan"], "WAN1")
        with self.assertRaises(ValueError):
            m.policy([], MAC, "WAN1", delete=True)

    def test_stale(self):
        r = Mock()
        r.api.return_value = dict(info=dict(dev_policies=[RULE]))
        with self.assertRaises(ValueError):
            m.preflight(r, m.RULES, "", {}, dict(info={}))

    def test_bad_mac(self):
        for s in ("01:11:22:33:44:55", "ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00", "123"):
            with self.assertRaises(ValueError):
                m.mac(s)

    def test_dual(self):
        p = m.dual(STATE, PORTS, True, "Load balancing", "2", "100", "50")
        self.assertEqual(p["port_map[1][name]"], "WAN2")
        self.assertTrue(m.dual_matches(dict(multiwan=STATE), p))
        for port in ("1", "4", "9"):
            with self.assertRaises(ValueError):
                m.dual(STATE, PORTS, True, "Load balancing", port, "100", "50")

    def test_ethernet(self):
        p = m.service_config("iptv", {}, PORTS, True, ["3"], False, "100", "4")
        self.assertTrue(m.service_matches(dict(iptv=p), p))
        with self.assertRaises(ValueError):
            m.service_config("iptv", {}, PORTS, True, ["3"], False, "4095", "4")
        with self.assertRaises(ValueError):
            m.service_config("lag", {}, PORTS, True, ["3", "3"])

    def test_led(self):
        self.assertEqual(m.led('<a id="ledswitch" class="on" data-on="1">'), 1)

    def test_schedule(self):
        obj = json.loads(
            m.scene_payload(30010, "scene_setting", "03:30", [1, 2], True)["payload"]
        )
        self.assertEqual(obj["launch"]["timer"]["repeat"], "1,2")
        for clock in ("25:00", "04:90", "x"):
            with self.assertRaises(ValueError):
                m.scene_payload(30010, "scene_update", clock, [1], True)

    def test_password_form(self):
        page = (
            "var deviceId = '02:11:22:33:44:55'; newEncryptMode = parseInt('1'); var Encrypt = {key: '"
            + "f" * 32
            + "', iv: '"
            + "0" * 32
            + "'}"
        )
        p = m.password_form(page, "sample-before", "sample-after")
        self.assertNotIn("sample", str(p))
        self.assertEqual(set(p), {"newPwd", "newPwd256", "nonce", "oldPwd"})


class Cloud(unittest.TestCase):
    def test_offer(self):
        r = Mock()
        r.api.return_value = dict(needUpdate=0)
        self.assertIsNone(m.offer(r))
        r.api.return_value = OFFER | dict(version="1.0.63")
        with self.assertRaises(ValueError):
            m.offer(r)

    def test_changed(self):
        r = Mock()
        r.api.side_effect = [HW, OFFER]
        with self.assertRaises(ValueError):
            m.start_update(r, ("1.0.66", 1))
        self.assertEqual(r.api.call_count, 2)

    def test_success(self):
        r = Mock()
        r.api.side_effect = [
            HW,
            OFFER,
            {},
            dict(status=3, percent=41),
            dict(status=5),
            {},
        ]
        m.start_update(r, ("1.0.65", 33000000))
        self.assertEqual(
            m.poll_update(r, threading.Event(), Mock(), Mock()), "installing"
        )
        self.assertEqual(r.api.call_args_list[-1], call("xqsystem/flash_permission"))

    def test_cancel(self):
        r = Mock()
        event = threading.Event()
        event.set()
        r.api.side_effect = [dict(status=3, percent=42), {}]
        self.assertEqual(m.poll_update(r, event, Mock(), Mock()), "cancelled")
        r.api.assert_called_with("xqsystem/cancel")

    def test_fail_closed(self):
        for status in (6, 7, 8, 9, 10, 0):
            r = Mock()
            r.api.return_value = dict(status=status)
            with self.assertRaises(RuntimeError):
                m.poll_update(r, threading.Event(), Mock(), Mock())
            self.assertTrue(all(c == call(m.PROGRESS) for c in r.api.call_args_list))


class DesktopControls(unittest.TestCase):
    def test_radio_width(self):
        radio = {"available_channels": [dict(c=36, b=["20", "40"])]}
        m.check_channel(radio, "36", "40")
        with self.assertRaises(ValueError):
            m.check_channel(radio, "36", "160")

    def test_bandwidth_ratio(self):
        with self.assertRaises(ValueError):
            m.dual(STATE, PORTS, True, "Load balancing", "2", "501", "5")

    def test_views(self):
        import app

        ui = app.App()
        ui.withdraw()
        self.addCleanup(ui.destroy)
        errors = []
        ui.report_callback_exception = lambda *e: errors.append(str(e[1]))
        data = {
            STATUS: HW,
            m.DDNS: dict(
                list=[
                    dict(
                        domain="example.test",
                        enabled=1,
                        id="8",
                        status=1,
                        wanname="WAN1",
                        iptype="0",
                        checkinterval=5,
                    )
                ]
            ),
            m.MULTI: dict(multiwan=STATE),
            m.PORTS: PORTS,
            m.DMZ: DMZ,
            m.RULES: dict(info=dict(dev_policies=[RULE])),
            m.PS + "game": dict(game=dict(enable=1, ports="4")),
            m.PS + "lag": dict(lag=dict(enable=0, ports="", mode=2)),
            m.PS + "iptv": dict(
                iptv=dict(enable=0, ports="", profile=0, priority=0, vid=0)
            ),
            m.WAN2: dict(info=dict(details=dict(wanType="dhcp"), status=1)),
            m.FILTER: dict(model=0, enable=0, macfilter=[]),
            m.WEB: dict(open=False),
            m.TIME: dict(
                time=dict(
                    year=2026, month=12, day=1, hour=4, min=3, sec=2, timezone="UTC"
                )
            ),
            app.DHCP: dict(
                info=dict(lanIp=[dict(ip="192.168.31.1", mask="255.255.255.0")])
            ),
            app.WIFI: dict(info=[dict(channel="0", bandwidth="0", status=1)] * 2),
        }
        ui.dashboard((Mock(host="192.168.31.1"), data))

        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)

        for title, expected in [
            ("Dynamic DNS", "Save profile"),
            ("Multi-WAN", "Save preference"),
            ("WAN2 settings", "Save IPv4"),
            ("Ethernet ports", "Apply assignment"),
            ("DMZ", "Set DMZ host"),
            ("Access control", "Add device"),
            ("System", "Change password"),
            ("Cloud updates", "Check for updates"),
            ("Maintenance", "Load restart schedules"),
            ("Wi-Fi radios", "Save radios"),
        ]:
            ui.show(title)
            ui.update()
            buttons = [
                w.cget("text") for w in walk(ui.body) if isinstance(w, app.tk.Button)
            ]
            self.assertIn(expected, buttons)
            if title in ("Dynamic DNS", "Ethernet ports"):
                choice = next(
                    w for w in walk(ui.body) if isinstance(w, app.ttk.Combobox)
                )
                for value in choice.cget("values"):
                    choice.set(value)
        self.assertEqual(errors, [])
        ui.r.api.assert_not_called()


class DualSafety(unittest.TestCase):
    def setUp(self):
        self.r = Mock()
        self.previous = dict(multiwan=STATE)
        self.live = dict(
            STATE,
            policy=dict(STATE["policy"], currwan="wan_2"),
            port_map=STATE["port_map"][::-1],
        )
        self.request = m.dual(
            STATE, PORTS, True, "Prefer WAN1, WAN2 backup", "2", "700", "500"
        )
        self.error = 0
        self.posts = []

        def api(path, data=None):
            if path == m.SET_PS:
                self.posts.append(data)
                self.live["policy"]["mode"] = 1
                raise RuntimeError("Timeout")
            return {
                STATUS: HW,
                m.PORTS: PORTS,
                m.MULTI: dict(multiwan=self.live),
                m.WAN: dict(info=dict(details=dict(wanType="dhcp", peerdns="1"))),
                m.WAN2: dict(info=dict(details=dict(wanType="dhcp", peerdns="1"))),
                m.DIAG: dict(info=[dict(name="wan", disabled=0, error=self.error)]),
            }[path]

        self.r.api.side_effect = api

    @patch("time.sleep")
    def test_policy_only_lost_response(self, _):
        self.assertTrue(m.save_dual(self.r, self.request, self.previous))
        self.assertFalse(m.save_dual(self.r, self.request, self.previous))
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(
            self.posts[0],
            {
                "service": "multiwan",
                "enable": 1,
                "policy[mode]": 1,
                "policy[bandwidth_wan1]": "100",
                "policy[bandwidth_wan2]": "50",
            },
        )

    def test_dns_failure(self):
        self.error = 6
        with self.assertRaisesRegex(RuntimeError, "No changes sent.*DNS"):
            m.save_dual(self.r, self.request, self.previous)
        self.assertFalse(self.posts)

    def test_changed_mode(self):
        self.live["policy"]["mode"] = 2
        with self.assertRaisesRegex(RuntimeError, "Refresh"):
            m.save_dual(self.r, self.request, self.previous)
        self.assertFalse(self.posts)

    @patch("time.sleep")
    def test_save_dual_restores_google_dns_on_both(self, _):
        from settings import DHCP

        wans = {
            m.WAN: dict(
                info=dict(details=dict(wanType="dhcp", peerdns="1", dns=[]))
            ),
            m.WAN2: dict(
                info=dict(details=dict(wanType="dhcp", peerdns="1", dns=[]))
            ),
        }
        set_wan_calls = []

        def api(path, data=None):
            if path == m.SET_PS:
                self.posts.append(data)
                self.live["policy"]["mode"] = data["policy[mode]"]
                self.live["policy"]["currwan"] = "wan"
                return {}
            if path == m.N + "set_wan":
                set_wan_calls.append(data)
                target = m.WAN2 if data.get("wan_name") == "WAN2" else m.WAN
                wans[target]["info"]["details"] = dict(
                    wanType="dhcp",
                    peerdns="0",
                    dns=[data["dns1"], data["dns2"]],
                )
                return {}
            return {
                STATUS: HW,
                m.PORTS: PORTS,
                m.MULTI: dict(multiwan=self.live),
                m.DIAG: dict(info=[dict(name="wan", disabled=0, error=0)]),
                DHCP: dict(
                    info=dict(lanIp=[dict(ip="192.168.31.1", mask="255.255.255.0")])
                ),
                **wans,
            }[path]

        self.r.api.side_effect = api
        self.assertTrue(m.save_dual(self.r, self.request, self.previous, both=True))
        self.assertEqual(len(set_wan_calls), 2)
        # Standby (WAN2) is repaired before active (WAN1).
        self.assertEqual(set_wan_calls[0].get("wan_name"), "WAN2")
        self.assertIsNone(set_wan_calls[1].get("wan_name"))
        for call in set_wan_calls:
            self.assertEqual(call["wanType"], "dhcp")
            self.assertEqual(call["autoset"], 0)
            self.assertEqual((call["dns1"], call["dns2"]), m.GOOGLE_DNS)

    def test_save_dual_both_rejects_non_dhcp(self):
        def api(path, data=None):
            return {
                STATUS: HW,
                m.PORTS: PORTS,
                m.MULTI: dict(multiwan=self.live),
                m.WAN: dict(info=dict(details=dict(wanType="pppoe", peerdns="0"))),
                m.WAN2: dict(info=dict(details=dict(wanType="dhcp", peerdns="0"))),
                m.DIAG: dict(info=[dict(name="wan", disabled=0, error=0)]),
            }[path]

        self.r.api.side_effect = api
        with self.assertRaisesRegex(RuntimeError, "No changes sent.*WAN1"):
            m.save_dual(self.r, self.request, self.previous, both=True)
        self.assertFalse(self.posts)


class ScreenParity(unittest.TestCase):
    def test_device_permission(self):
        entry = dict(mac=MAC, authority=dict(wan=1))
        reply = dict(list=[entry])
        other = "02:11:22:33:44:66"
        self.assertEqual(m.device_permission(reply, MAC, other), 1)
        with self.assertRaises(ValueError):
            m.device_permission(reply, MAC, MAC)
        entry["pctlv2"] = 1
        with self.assertRaises(ValueError):
            m.device_permission(reply, MAC, other)

    def test_modes(self):
        r = Mock(prefix="/test")
        r.request.return_value = '<input type="hidden" value="0" id="currentnetmode" />'
        values = {
            STATUS: HW,
            m.MULTI: dict(multiwan=STATE),
            m.N + "wan_link": dict(link=1),
        }
        r.api.side_effect = lambda path, *args: values.get(path, {})
        with self.assertRaisesRegex(ValueError, "dual WAN"):
            m.change_mode(r, 0, 2, "Home", "test-only")
        values[m.MULTI] = dict(multiwan=dict(enable=0))
        m.change_mode(r, 0, 2, "Home", "test-only")
        r.api.assert_called_with(
            m.N + "set_lan_ap", dict(ssid="Home", password="test-only")
        )

    def test_smart_mode_guard(self):
        r = Mock()
        r.api.side_effect = [
            dict(multiwan=dict(enable=0)),
            dict(info=dict(switch=1, mode=1)),
        ]
        with self.assertRaisesRegex(ValueError, "mode changed"):
            m.preflight(r, m.SMART, m.MI + "smartvpn_mac", dict(macs=MAC), None)

    @patch("advanced.transfer")
    def test_plugin(self, transfer):
        import advanced, tempfile
        from pathlib import Path

        r = Mock(prefix="/test")
        r.api.return_value = HW
        r.request.return_value = (
            'btnUpload_plug xqsystem/upload_plug "infileupload":"1"'
        )
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "test.mpk"
            p.write_bytes(b"sample")
            digest = advanced.plugin_file(p)[1]
            advanced.install_plugin(r, p, digest)
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                advanced.install_plugin(r, p, digest)
            transfer.assert_called_once_with(
                r,
                "xqsystem/upload_plug",
                (p.name, b"sample", "application/octet-stream"),
                True,
            )
