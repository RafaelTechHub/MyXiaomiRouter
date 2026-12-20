import unittest
from unittest.mock import Mock, patch
from router import Router, address, requests
from settings import *

HOST = "192.168.31.1"
LAN = dict(ip=HOST, mask="255.255.255.0")
D = dict(
    info=dict(
        lanIp=[LAN],
        ignore="0",
        start="20",
        limit="21",
        leasetimeNum="2",
        leasetimeUnit="h",
    )
)
HW = dict(hardware=dict(platform="RN02", version="1.0.64"))
RADIO = dict(
    ssid="Sample",
    password="test-only",
    ssid_len_limit="28",
    channel="0",
    channelInfo=dict(channel=6),
    status="1",
    bandwidth="0",
    hidden=0,
    encryption="psk2",
    txpwr="mid",
)
W = dict(info=[RADIO.copy(), RADIO.copy()], bsd=1)
VALUES = ["Sample", "test-only", "WPA2", "No", "Standard"]


class Tests(unittest.TestCase):
    def test_host(self):
        self.assertEqual(address(HOST), HOST)
        for h in [
            "8.8.8.8",
            "localhost",
            "127.0.0.1",
            "192.168.1.1/abc",
            "169.254.1.2",
            "::1",
        ]:
            with self.assertRaises(ValueError):
                address(h)

    def test_login(self):
        r = Router(HOST)
        page = (
            "var deviceId = '11:22:33:44:55:66'; newEncryptMode = parseInt('1'); var Encrypt = { key: '"
            + "a" * 32
            + "'"
        )
        r.request = Mock(side_effect=[page, dict(token="abc123")])
        r.login("test-only")
        data = r.request.call_args.args[1]
        self.assertEqual(len(data["password"]), 64)
        self.assertNotIn("test-only", str(data))
        self.assertEqual(r.prefix, "/;stok=abc123")

    def test_unsupported_login(self):
        r = Router(HOST)
        r.request = Mock(return_value="")
        with self.assertRaises(RuntimeError):
            r.login("sample")
        r.request.assert_called_once()

    def test_redirect(self):
        r = Router(HOST)
        r.session.request = Mock(return_value=Mock(status_code=302))
        with self.assertRaises(RuntimeError):
            r.request("/web")
        self.assertFalse(r.session.request.call_args.kwargs["allow_redirects"])
        self.assertFalse(r.session.trust_env)

    def test_timeout_redaction(self):
        r = Router(HOST)
        r.session.request = Mock(side_effect=requests.Timeout("sensitive"))
        with self.assertRaises(RuntimeError) as e:
            r.request("/web")
        self.assertNotIn("sensitive", str(e.exception))

    def test_auth_required(self):
        with self.assertRaises(RuntimeError):
            Router(HOST).api(STATUS)

    def test_pool(self):
        self.assertEqual(dhcp_values(D), ["20", "40", "120", "", "", ""])
        self.assertEqual(dhcp_payload(D, dhcp_values(D))["limit"], 21)

    def test_bad_pool(self):
        for i, x in enumerate(["1", "19", "3000", "bad", "8.8.8.8", "10.0.0.1"]):
            v = dhcp_values(D)
            v[i] = x
            with self.assertRaises(ValueError):
                dhcp_payload(D, v)

    def test_wireless(self):
        p = wifi_payload(W, [VALUES] * 2)
        self.assertTrue(wifi_matches(W, p))
        self.assertEqual(p["channel1"], 0)
        p["pwd2"] = "different"
        self.assertFalse(wifi_matches(W, p))

    def test_wifi_validation(self):
        for i, v in [(0, "字" * 11), (1, "short")]:
            x = VALUES.copy()
            x[i] = v
            with self.assertRaises(ValueError):
                wifi_payload(W, [x] * 2)

    def test_bind(self):
        d = dict(devicelist=[dict(mac="a")], list=[])
        self.assertIn("data", reservation(d, LAN, "a", "192.168.31.4", "sample"))
        for ip in [HOST, "10.0.0.1", "192.168.31.255"]:
            with self.assertRaises(ValueError):
                reservation(d, LAN, "a", ip, "sample")

    def test_firmware_gate(self):
        r = Mock()
        r.api.return_value = dict(hardware=dict(platform="other", version="0"))
        with self.assertRaises(ValueError):
            save(r, "read", "write", {}, bool)
        r.api.assert_called_once_with(STATUS)

    @patch("time.sleep")
    def test_verify(self, _):
        r = Mock()
        r.api.side_effect = [HW, {}, False, True]
        save(r, "read", "write", dict(on=1), bool)
        self.assertEqual(r.api.call_count, 4)

    @patch("time.sleep")
    def test_mismatch(self, _):
        r = Mock()
        r.api.side_effect = [HW, {}, False, False, False]
        with self.assertRaises(RuntimeError):
            save(r, "read", "write", {}, bool)
        self.assertEqual(sum(c.args[0] == "write" for c in r.api.call_args_list), 1)

    def test_partial_features(self):
        r = Mock()
        r.api.side_effect = lambda path: (
            HW if path == STATUS else (_ for _ in ()).throw(RuntimeError())
        )
        self.assertEqual(snapshot(r), {STATUS: HW})


class LanParity(unittest.TestCase):
    def test_wide_pool(self):
        d = dict(
            info=dict(
                D["info"],
                lanIp=[dict(ip="10.2.0.1", mask="255.255.0.0")],
                startip="10.2.1.20",
                endip="10.2.2.20",
            )
        )
        v = dhcp_values(d)
        payload = dhcp_payload(d, v)
        self.assertEqual(payload["limit"], 257)
        self.assertNotIn("start", payload)
        self.assertEqual(dhcp_values(dict(info=dict(d["info"], **payload))), v)
        for end in ["10.2.0.2", "10.3.2.1", "10.2.9.1"]:
            with self.assertRaises(ValueError):
                dhcp_payload(d, [v[0], end, *v[2:]])

    def test_bulk(self):
        clients = [
            dict(mac=f"02:11:22:33:44:0{i}", ip=f"192.168.31.{i}") for i in (2, 3)
        ]
        d = dict(list=[], devicelist=clients)
        self.assertEqual(len(json.loads(bulk_reservations(d, LAN, clients)["data"])), 2)
        with self.assertRaises(ValueError):
            bulk_reservations(d, LAN, clients * 2)
