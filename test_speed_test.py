import unittest
from threading import Event
from unittest.mock import MagicMock, patch

import speed_test as speed


class Speed(unittest.TestCase):
    def test_html_and_partial(self):
        client = MagicMock()
        r = client.request.return_value.__enter__.return_value
        r.status_code = 200
        r.headers = {"Content-Type": "text/html"}
        r.iter_content.return_value = [b"x"]
        with self.assertRaises(ValueError):
            speed.transfer(client, False, 1, Event())
        r.headers = {"Content-Type": "application/octet-stream"}
        with self.assertRaises(ValueError):
            speed.transfer(client, False, 9, Event())
        self.assertEqual(speed.transfer(client, False, 1, Event()), 1)

    def test_cancel(self):
        stop = Event()
        stop.set()
        with patch.object(speed.requests.Session, "request") as request:
            report = speed.measure(stop, lambda _: None)
            self.assertIn("stopped", report["error"])
            request.assert_not_called()

    @patch.object(speed, "transfer")
    def test_aggregate(self, transfer):
        transfer.side_effect = lambda client, upload, n, stop: n
        result = speed.measure(Event(), lambda _: None, limits=(1000, 500))
        for key, expected in [("Download", 4000), ("Upload", 2000)]:
            rate, size, elapsed = result[key]
            self.assertEqual(size, expected)
            self.assertAlmostEqual(rate * elapsed, expected * 8 / 1e6)

    @patch.object(speed, "transfer")
    def test_partial_failure(self, transfer):
        def reply(client, upload, n, stop):
            if upload:
                raise ValueError
            return n

        transfer.side_effect = reply
        report = speed.measure(Event(), lambda _: None, limits=(1000, 500))
        self.assertIn("Download", report)
        self.assertNotIn("Upload", report)
        self.assertIn("error", report)
