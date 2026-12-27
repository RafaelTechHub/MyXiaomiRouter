from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import profiles


class Names(TestCase):
    def test_save_replace_clear(self):
        with TemporaryDirectory() as tmp, patch.object(profiles, "location", return_value=Path(tmp)/"routers.json"):
            host = "192.168.31.1"
            mac = "AA:BB:CC:00:11:22"
            profiles.name_device(host, "aa-bb-cc-00-11-22", "  TV  ")
            self.assertEqual(profiles.device_names(host)[mac], "TV")
            self.assertFalse(profiles.device_names("192.168.1.1"))
            profiles.name_device(host, mac, "Office TV")
            self.assertEqual(profiles.device_names(host)[mac], "Office TV")
            profiles.name_device(host, mac, "")
            self.assertFalse(profiles.device_names(host))
            for invalid in ("bad", "00:00:00:00:00:00"):
                with self.assertRaises(ValueError):
                    profiles.name_device(host, invalid, "TV")
            with self.assertRaises(ValueError):
                profiles.name_device(host, mac, "x"*49)
