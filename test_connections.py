import gzip
import io
import tarfile
import unittest
from unittest.mock import Mock, patch
import connections as c
import management as mg


def archive():
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name, lines in [
            (
                "logs/messages",
                [
                    'wifi_log: [Class 1 - SEND DEAUTH] - if="wl1", sta_mac="AA:BB:CC:DD:EE:FF", secret',
                    "wl1: [aa:bb:cc:dd:ee:ff]station kicked out due to excessive retries",
                    "wl0: IEEE 802.11 driver had channel switch: freq=5220",
                ],
            ),
            ("messages.1.gz", ["mwan3track[123]: Interface wan_2 (eth1) is offline"]),
            ("../messages", ["00-netstate: run because of wan connected"]),
            ("config", ["00-netstate: run because of wan disconnected"]),
        ]:
            block = "".join(
                "2026-12-21T22:15:08-03:00 router " + x + "\n" for x in lines
            ).encode()
            if name.endswith(".gz"):
                block = gzip.compress(block)
            entry = tarfile.TarInfo(name)
            entry.size = len(block)
            tar.addfile(entry, io.BytesIO(block))
    return data.getvalue()


class Logs(unittest.TestCase):
    def test_private(self):
        rows = c.events(archive())
        self.assertEqual(len(rows), 3)
        self.assertEqual(
            {r[3] for r in rows},
            {"Excessive retries", "Channel 44 (5220 MHz)", "Offline"},
        )
        self.assertNotIn("secret", str(rows))
        with self.assertRaises(ValueError):
            c.inflate(gzip.compress(b"a" * 256), 100)

    @patch("advanced.transfer")
    def test_filename(self, transfer):
        r = Mock()
        r.api.return_value = {"file": "2026-12-21--22:35:12.tar.gz"}
        mg.system_log_data(r)
        r.api.return_value = {"file": "../messages.gz"}
        with self.assertRaises(ValueError):
            mg.system_log_data(r)
        transfer.assert_called_once()
