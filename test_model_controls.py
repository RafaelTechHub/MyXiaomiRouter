import unittest
from unittest.mock import patch
import model_controls as m
import settings as s


class Device:
    host = "192.168.31.1"
    https = False
    prefix = "/session"
    version = "2"
    state = 0
    page = "'/api/xqnetwork/set_twt'"

    def __init__(self):
        self.posts = []

    def request(self, path, html):
        return self.page if path.endswith("/wifi") else ""

    def api(self, path, data=None):
        if path == s.STATUS:
            return {"hardware": {"model": "Redmi", "version": self.version}}
        if path == "xqnetwork/get_twt":
            return {"status": self.state}
        if data:
            self.posts.append((path, data))
            self.state = data["on"]
            return {}
        raise RuntimeError("Unavailable")


class Detection(unittest.TestCase):
    def test_unknown(self):
        r = Device()
        r.page += "other"
        r.page = r.page.replace("twt'", "twt_more'")
        self.assertNotIn("detected", s.snapshot(r))
        r.page = Device.page
        r.state = 3
        self.assertNotIn("detected", s.snapshot(r))
        self.assertFalse(r.posts)

    def test_stale(self):
        for field, changed in (("state", 1), ("version", "3"), ("page", "")):
            r = Device()
            data = s.snapshot(r)
            setattr(r, field, changed)
            with self.assertRaises(RuntimeError):
                m.save(r, data, "Target wake time", "1")
            self.assertFalse(r.posts)

    @patch("model_controls.time.sleep")
    def test_verify(self, sleep):
        r = Device()
        data = s.snapshot(r)
        self.assertFalse(r.posts)
        self.assertEqual(data["detected"], {"Target wake time": ("0", "")})
        m.save(r, data, "Target wake time", "1")
        self.assertEqual(r.posts, [("xqnetwork/set_twt", {"on": 1})])
        self.assertTrue(sleep.called)


class AX3000(Device):
    version = "1.0.9"

    def __init__(self):
        import test_router as fixture
        from copy import deepcopy
        super().__init__()
        self.responses = {
            s.STATUS: {"hardware": {"model": "AX3000", "version": self.version}},
            s.WIFI: deepcopy(fixture.W), s.DHCP: deepcopy(fixture.D),
            s.WAN: {"info": {"details": {"wanType": "dhcp", "peerdns": "1"}}},
            "xqsystem/upgrade_status": {"status": 3, "percent": 47},
        }

    def request(self, path, html):
        if path.endswith("/upgrade"):
            return "'/api/xqsystem/check_rom_update' '/api/xqsystem/upload_rom'"
        return " ".join("'/api/" + endpoint + "'" for _, page, endpoint in m.FORMS.values()
                        if path.endswith("/" + page))

    def api(self, path, data=None):
        from urllib.parse import parse_qs
        if data or "?" in path:
            self.posts.append(path)
            if path.endswith("set_wan"):
                self.responses[s.WAN]["info"]["details"].update(peerdns=0, dns=[data["dns1"]])
            elif path.endswith("set_all_wifi"):
                for row in self.responses[s.WIFI]["info"]:
                    row["ssid"] = data["ssid1"]
            else:
                values = parse_qs(path.split("?")[1])
                self.responses[s.DHCP]["info"].update(start=values["start"][0],limit=values["limit"][0])
            return {}
        if path in self.responses:
            return self.responses[path]
        raise RuntimeError("Unknown read")


class NetworkForms(unittest.TestCase):
    @patch("model_controls.time.sleep")
    def test_three_writes(self, sleep):
        import advanced
        import test_router as fixture
        import compatibility
        r = AX3000()
        data = s.snapshot(r)
        self.assertTrue(compatibility.can_check(data))
        self.assertEqual(data["update_status"], "Downloading · 47%")
        self.assertTrue(data["firmware_upload"])
        self.assertNotIn("test-only", repr(data))
        self.assertFalse(r.posts)
        v = ["30", "50", "120", "", "", ""]
        payload = s.dhcp_payload(data[s.DHCP], v)
        m.apply_form(r, data, s.DHCP, m.FORMS[s.DHCP][2], payload,
                     lambda reply: s.dhcp_values(reply) == v, True)
        p = advanced.wan_payload("DHCP", dict(dns1="8.8.8.8", dns2=""), None)
        m.apply_form(r, data, s.WAN, m.FORMS[s.WAN][2], p,
                     lambda reply: advanced.wan_matches(reply, p), False)
        p = s.wifi_payload(data[s.WIFI], [["New", *fixture.VALUES[1:]]] * 2)
        m.apply_form(r, data, s.WIFI, m.FORMS[s.WIFI][2], p,
                     lambda reply: s.wifi_matches(reply, p), False)
        self.assertEqual(len(r.posts), 3)

    def test_reject(self):
        r = AX3000()
        before = s.snapshot(r)
        r.responses[s.WAN]["info"]["details"]["wanType"] = "pppoe"
        r.responses[s.WIFI]["info"].pop()
        r.responses[s.DHCP]["info"]["ignore"] = 1
        self.assertNotIn("forms", s.snapshot(r))
        for read, (_, _, write) in m.FORMS.items():
            with self.assertRaises(ValueError):
                m.apply_form(r, before, read, write, {}, lambda _: True, read == s.DHCP)
        self.assertFalse(r.posts)
