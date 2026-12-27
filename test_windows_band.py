from unittest import TestCase
from unittest.mock import patch
import base64
import windows_band as band


class WindowsBand(TestCase):
    @patch("windows_band.execute")
    def test_read(self, run):
        run.return_value = '{"id":3,"name":"AX200","value":"0"}'
        self.assertEqual(band.read(), (3, "AX200", 0))
        self.assertNotIn("Set-NetAdapter", run.call_args.args[0])

    @patch("windows_band.execute")
    def test_validated_change(self, run):
        run.side_effect = ["", '{"id":3,"name":"AX200","value":"2"}']
        self.assertEqual(band.apply((3, "AX200", 0), "Prefer 5 GHz")[2], 2)
        encoded = run.call_args_list[0].args[0].split("-EncodedCommand ")[1].split("'")[0]
        script = base64.b64decode(encoded).decode("utf-16le")
        self.assertIn("-RegistryValue '2'", script)
        self.assertIn("ifIndex -ne 3", script)

    @patch("windows_band.execute")
    def test_bad_input_and_mismatch(self, run):
        with self.assertRaises(ValueError):
            band.apply((3, "AX200", 0), "Other")
        with self.assertRaises(ValueError):
            band.apply(("3", "AX200", 0), "Prefer 5 GHz")
        run.assert_not_called()
        run.side_effect = ["", '{"id":3,"name":"AX200","value":"0"}']
        with self.assertRaises(RuntimeError):
            band.apply((3, "AX200", 0), "Prefer 2.4 GHz")
