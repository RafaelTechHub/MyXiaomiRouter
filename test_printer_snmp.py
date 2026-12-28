from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import printers
import printer_snmp as sn


class PrinterTelemetry(TestCase):
    def test_get_only_and_response_validation(self):
        keys = sn.STATUS
        self.assertEqual(sn.packet(keys, 123456789)[13], 160)
        zero = b"\x02\x01\x00"
        fields = [b"\x02\x01\x03", b"\x04\x02\x44\x00"]
        bindings = b"".join(
            sn.tlv(48, sn.tlv(6, sn.oid(k)) + v) for k, v in zip(keys, fields)
        )
        reply = sn.tlv(
            48,
            zero
            + sn.tlv(4, b"public")
            + sn.tlv(162, b"\x02\x01\x07" + zero + zero + sn.tlv(48, bindings)),
        )
        state = sn.describe(sn.parse(reply, keys, 7))
        self.assertEqual(state["alerts"], ["Out of paper", "Paper jam"])
        for data, ident in ((reply, 8), (reply[:-1], 7), (b"\x30\x80", 7)):
            with self.assertRaises(ValueError):
                sn.parse(data, keys, ident)

    def test_levels(self):
        for left, level in (
            (0, 0),
            (1, 1),
            (40, 20),
            (42, 21),
            (200, 100),
            (-3, None),
            (201, None),
        ):
            data = sn.describe(supply=(b"Black", 200, left), tray=(250, -3))
            self.assertEqual(data.get("percent"), level)
            self.assertEqual(bool(data["alerts"]), level is not None and level <= 20)
            self.assertIn("unavailable", data["paper"])
        self.assertIn("Out of paper", sn.describe(tray=(250, 0))["alerts"])

    def test_history(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "history.json"
            path.write_text("bad data")
            item = dict(name="Office", status="Idle")
            for n in range(35):
                item["snmp"] = {"percent": n}
                rows = sn.remember("a", "ip", item, path)
            self.assertEqual(len(rows), 30)
            self.assertIn("34%", rows[0])
            self.assertIn("5%", rows[-1])
            self.assertEqual(len(sn.remember("b", "ip", item, path)), 1)

    @patch("printer_snmp.read", return_value={"state": "Idle", "percent": 51})
    @patch("printers.health", return_value="Offline or unreachable")
    def test_partial_outage(self, health, read):
        found = printers.monitor({"ip": {"services": {"_ipp"}}}, {})
        self.assertEqual(found["ip"]["status"], "Idle · IPP unavailable")
        missing = printers.monitor({}, found)
        self.assertFalse(missing["ip"]["snmp"])
        self.assertIn("Offline", missing["ip"]["status"])
        recovered = printers.monitor({"ip": {"services": {"_ipp"}}}, missing)
        self.assertEqual(recovered["ip"]["snmp"]["percent"], 51)

    @patch("printer_snmp.socket.socket", side_effect=OSError())
    def test_unavailable(self, _):
        self.assertEqual(sn.read("192.168.1.8"), {})
