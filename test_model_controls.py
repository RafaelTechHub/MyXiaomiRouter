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


class Extended(AX3000):
    def __init__(self):
        super().__init__()
        import management as mg
        from copy import deepcopy
        self.responses[mg.WAN2] = deepcopy(self.responses[s.WAN])
        self.responses[mg.MULTI] = dict(multiwan=dict(enable=1,
            port_map=[dict(name="WAN1",port=1),dict(name="WAN2",port=2)],
            policy=dict(mode=1,bandwidth_wan1=700,bandwidth_wan2=500)))
        self.responses[mg.DIAG] = dict(info=[dict(disabled=0,error=0,name=n) for n in ("wan","wan_2")])
        self.responses[mg.PROGRESS] = dict(status=5,hardware="AX3000",version="1.0.10")

    def request(self, path, html):
        return super().request(path,html) + (
            " '/api/xqsystem/flash_permission'" if path.endswith("upgrade") else
            " staticIp staticMask staticGateway pppoeName pppoePwd mtu special service multiwan '/api/misystem/set_ps_service'")

    def api(self,path,data=None):
        import management as mg
        if path in self.responses:
            return self.responses[path]
        if path == "xqsystem/flash_permission":
            self.posts.append(path)
            return {}
        if path == mg.SET_PS:
            self.posts.append(path)
            self.responses[mg.MULTI]["multiwan"]["policy"]["mode"] = data["policy[mode]"]
            return {}
        if path == m.FORMS[s.WAN][2]:
            self.posts.append(path)
            d=dict(wanType=data["wanType"],dns=[data["dns1"]],peerdns=0)
            if d["wanType"]=="static":
                d.update(ipaddr=data["staticIp"],netmask=data["staticMask"],gateway=data["staticGateway"])
            else:
                d.update(username=data["pppoeName"],service=data["service"])
            self.responses[s.WAN]=dict(info=dict(details=d,status=1,mtu=data.get("mtu",1500)))
            return {}
        return super().api(path,data)


class ExtendedTests(unittest.TestCase):
    @patch("model_controls.time.sleep")
    def test_wan_choices(self, sleep):
        import advanced
        for mode in ("PPPoE","Static IPv4"):
            r=Extended()
            data=s.snapshot(r)
            self.assertIn(mode,data["wan_choices"])
            v=dict(dns1="8.8.8.8",dns2="",ip="192.168.15.3",mask="255.255.255.0",
                   gateway="192.168.15.1",username="sample",password="example",service="",special="No",mtu="1480")
            p=advanced.wan_payload(mode,v,data["wan_lan"])
            m.apply_form(r,data,s.WAN,m.FORMS[s.WAN][2],p,lambda reply:advanced.wan_matches(reply,p),False)
            self.assertEqual(len(r.posts),1)
            self.assertEqual(s.snapshot(r)["forms"]["Internet"]["kind"],p["wanType"])

    @patch("model_controls.time.sleep")
    def test_policy(self,sleep):
        r=Extended()
        before=s.snapshot(r)
        self.assertTrue(m.change_policy(r,before,0,700,500))
        with self.assertRaises(ValueError):
            m.change_policy(r,before,2,700,500)
        self.assertTrue(m.change_policy(r,s.snapshot(r),1,0,0))
        self.assertEqual(len(r.posts),2)

    def test_install(self):
        import management as mg
        r=Extended()
        d=s.snapshot(r)
        self.assertFalse(r.posts)
        for wrong in [dict(version="1.0.8"),dict(status=3),dict(hardware="Other")]:
            with patch.dict(r.responses[mg.PROGRESS],wrong),self.assertRaises(ValueError):
                m.approve(r,d,"1.0.10")
        self.assertFalse(r.posts)
        m.approve(r,d,"1.0.10")
        self.assertEqual(r.posts,["xqsystem/flash_permission"])
