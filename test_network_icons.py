import base64
import json
from pathlib import Path
import unittest

import network_icons as icons


class NetworkIconsTest(unittest.TestCase):
    def test_android_vectors_and_matching_order(self):
        path = Path(__file__).parent / "android/app/src/main/assets/nodes.json"
        data = json.loads(path.read_text(encoding="utf8"))
        self.assertEqual(data["art"], icons.ART)
        self.assertEqual(list(data["rules"].items()), list(icons.RULES.items()))

    def test_fallback_and_rendering(self):
        for link, expected in enumerate(("device", "ethernet", "wifi", "wifi")):
            self.assertEqual(icons.kind("<script>", link), expected)
        for icon in icons.ART:
            self.assertIn("<polyline", icons.svg(icon))
            raw = base64.b64decode(icons.png(icon, "#336699"))
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
