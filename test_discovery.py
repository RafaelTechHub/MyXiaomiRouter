import socket
import unittest
from unittest.mock import patch

import discovery


def reply(sender, server="Linux", version="1"):
    return (
        (
            "HTTP/1.1 200 OK\r\n"
            f"st: {discovery.TARGET}{version}\r\n"
            f"SERVER: {server}\r\n"
            "LOCATION: http://10.2.3.4:1234/device.xml\r\n\r\n"
        ).encode(),
        (sender, 1900),
    )


class Discovery(unittest.TestCase):
    def setUp(self):
        factory = patch("discovery.socket.socket")
        self.sock = factory.start().return_value.__enter__.return_value
        self.addCleanup(factory.stop)

    def test_one_multicast_trusts_only_source_address(self):
        self.sock.recvfrom.side_effect = [
            reply("10.0.0.10", "<unexpected>"),
            reply("192.168.31.1"),
            reply("10.0.0.2"),
            reply("192.168.31.1", "MiWiFi UPnP", "2"),
            reply("192.168.31.1"),
            socket.timeout(),
        ]
        self.assertEqual(
            discovery.find_routers(),
            [
                ("192.168.31.1", "Possible Xiaomi router"),
                ("10.0.0.2", "UPnP gateway"),
                ("10.0.0.10", "UPnP gateway"),
            ],
        )
        self.sock.setsockopt.assert_called_once_with(
            socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1
        )
        self.sock.sendto.assert_called_once_with(
            discovery.REQUEST, ("239.255.255.250", 1900)
        )
        self.sock.connect.assert_not_called()

    def test_unsuitable_responses(self):
        self.sock.recvfrom.side_effect = [
            reply("127.0.0.1"),
            reply("8.8.8.8"),
            reply("169.254.0.2"),
            reply("fe80::1"),
            reply("192.168.1.1", "Xiaomi", "unknown"),
            (b"HTTP/1.1 200 OK\r\nST: upnp:rootdevice\r\n", ("10.0.0.1", 1)),
            (b"not HTTP", ("10.0.0.1", 1)),
            socket.timeout(),
        ]
        self.assertEqual(discovery.find_routers(), [])

    def test_packet_bound(self):
        self.sock.recvfrom.return_value = reply("172.16.0.1", "Xiaomi")
        self.assertEqual(
            discovery.find_routers(), [("172.16.0.1", "Possible Xiaomi router")]
        )
        self.assertLessEqual(self.sock.recvfrom.call_count, 128)

    @patch("discovery.time.monotonic", side_effect=[10, 10.1, 12])
    def test_deadline(self, clock):
        self.sock.recvfrom.return_value = reply("10.0.0.1")
        discovery.find_routers()
        self.sock.recvfrom.assert_called_once()

    def test_unavailable(self):
        self.sock.sendto.side_effect = OSError()
        with self.assertRaisesRegex(ValueError, "manually"):
            discovery.find_routers()
