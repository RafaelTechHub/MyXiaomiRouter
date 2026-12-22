import re
import time
import unittest
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import monitoring
import settings as s
import test_lan


class Monitor(unittest.TestCase):
    def test_rates(self):
        samples = deque(maxlen=60)
        status = {"wan": {"downspeed": "300", "upspeed": 10}}
        self.assertFalse(monitoring.record(samples, {}, 1))
        for i in range(70):
            self.assertTrue(monitoring.record(samples, status, i))
        self.assertEqual(len(samples), 60)
        monitoring.record(samples, status, 200)
        self.assertEqual(len(samples), 1)

    @unittest.skipUnless(monitoring.sys.platform.startswith("linux"), "Linux service")
    def test_linux_usage(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(
                monitoring.profiles,
                "location",
                return_value=Path(folder) / "routers.json",
            ),
        ):
            (Path(folder) / "routers.json").write_text("test")
            (Path(folder) / "outside").symlink_to("/proc")
            rows = dict(monitoring.resource_rows())
            self.assertIn("Service RAM (RSS)", rows)
            self.assertIn("Free on shared disk", rows)
            self.assertLess(monitoring.disk_usage(Path(folder)), 2**20)

    def test_traffic_endpoint(self):
        client = test_lan.Browser()
        client.setUp()
        self.addCleanup(client.doCleanups)
        self.addCleanup(client.app.shutdown)
        client.data[s.STATUS]["hardware"]["version"] = "other"
        client.data[s.STATUS]["wan"] = {"downspeed": 125000, "upspeed": 50}
        csrf = client.login()
        for _ in range(30):
            page = client.c.get("/settings", base_url=test_lan.URL).get_data(
                as_text=True
            )
            if 'class="traffic"' in page:
                break
            time.sleep(0.05)
        self.assertIn('class="traffic"', page)
        revision = re.search('name="revision" value="([^"]+)"', page)[1]

        def sample(token):
            return client.c.post(
                "/traffic",
                base_url=test_lan.URL,
                headers={"Origin": test_lan.URL},
                data=dict(csrf=token, revision=revision),
            )

        self.assertEqual(sample("invalid").status_code, 403)
        reply = sample(csrf)
        self.assertEqual(reply.status_code, 200)
        self.assertIn(b"1.00 Mbps", reply.data)
        self.assertEqual(reply.headers["Cache-Control"], "no-store")
        self.assertNotIn(b"neverdisplay", reply.data)
        client.post("logout", csrf=csrf)
        self.assertEqual(sample(csrf).status_code, 403)
