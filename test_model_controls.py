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
