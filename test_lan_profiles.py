import tempfile
import unittest
from unittest.mock import patch

import lan_profiles as lp
import profiles
import router

IP = "192.168.31.2"


class Profiles(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict("os.environ", {"LOCALAPPDATA": folder}))

    def test_save_name_preserves_pin(self):
        lp.save(IP, "Home")
        self.assertFalse(profiles.read()[IP]["https"])
        router.pin_path(IP).write_text("old")
        with patch.object(router, "fingerprint", return_value="1" * 64):
            self.assertFalse(lp.review(IP, "pem", lambda message: False))
            self.assertEqual(router.pin_path(IP).read_text(), "old")
            self.assertTrue(lp.review(IP, "pem", lambda message: "changed" in message))
        lp.save(IP, "Office")
        self.assertEqual(profiles.read()[IP], {"name": "Office", "https": True})
        self.assertEqual(router.pin_path(IP).read_text(), "1" * 64)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            lp.save("1.1.1.1", "Home")
        with self.assertRaises(ValueError):
            lp.save(IP, "")
        self.assertFalse(profiles.read())
