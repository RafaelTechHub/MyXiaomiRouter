import unittest
from unittest.mock import patch
import os
import failover
import settings as s
import management as mg
from router_health import findings


class Health(unittest.TestCase):
    def test_missing(self):
        self.assertTrue(findings({}))
        self.assertTrue(findings({s.WIFI: {"info": [None]}}))

    def test_diagnostics(self):
        rows = findings(
            {
                s.DHCP: {
                    "info": {
                        "lanIp": [{"ip": "192.168.31.1", "mask": "255.255.255.0"}],
                        "ignore": 0,
                        "start": 1,
                        "limit": 5,
                    }
                },
                s.WAN: {
                    "info": {
                        "link": 1,
                        "ipv4": [{"ip": "192.168.31.2", "mask": "255.255.255.0"}],
                    }
                },
                mg.MULTI: {
                    "multiwan": {"enable": 1, "policy": {"mode": 1, "currwan": "wan_2"}}
                },
                mg.WAN2: {"info": {"link": 0}},
                s.WIFI: {"info": [{"encryption": "none", "status": 1}, {"status": 0}]},
            }
        )
        titles = [row[1] for row in rows]
        for title in (
            "WAN2 disconnected",
            "LAN and WAN1 overlap",
            "Backup WAN is active",
            "DHCP pool conflict",
            "WAN1 DNS not reported",
            "Wi-Fi radio 1 is open",
            "Wi-Fi radio 2 disabled",
        ):
            self.assertIn(title, titles)

    @patch("failover.subprocess.run")
    def test_platform_sink(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = b"200"
        self.assertTrue(failover.web_check())
        self.assertIn(os.devnull, run.call_args.args[0])
