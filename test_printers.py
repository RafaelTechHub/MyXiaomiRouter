import runpy
import unittest
from unittest.mock import patch

import printers

setup = runpy.run_path("setup-print.py")


class Printing(unittest.TestCase):
    def test_local_only(self):
        for host in ["127.0.0.1", "1.1.1.1", "169.254.1.2", "192.168.0.1:80", "::1"]:
            with self.assertRaises(ValueError):
                printers.discover(host)

    def test_non_pi(self):
        with patch("pathlib.Path.exists", return_value=False), patch("subprocess.run") as call:
            with self.assertRaises(SystemExit):
                setup["main"]()
            call.assert_not_called()

    def test_endpoint(self):
        for url in ["ipp://192.168.0.5:8631/ipp/print", "ipps://office.local/ipp/print"]:
            self.assertEqual(setup["endpoint"](url), url)
        for url in ["ipp://8.8.8.8/ipp", "ipp://user@printer.local/print", "file:///tmp/print",
                    "ipp://printer.local:65536/print"]:
            with self.assertRaises(ValueError):
                setup["endpoint"](url)

    def test_usb_setup(self):
        with patch("pathlib.Path.exists", return_value=True), \
             patch("pathlib.Path.read_bytes", return_value=b"Raspberry Pi 5"), \
             patch("os.geteuid", return_value=0, create=True), \
             patch.dict("os.environ", {}), patch("builtins.print"), \
             patch("builtins.input", side_effect=["y","Office","1","1","test","1","y"]), \
             patch("subprocess.run"), patch("subprocess.check_output",
                side_effect=["","","direct usb://Test/X","driver.ppd Test","","","idle"]) as command:
            setup["main"]()
            self.assertEqual(command.call_args_list[4].args[0], ("lpadmin","-p","Office","-E",
                "-v","usb://Test/X","-m","driver.ppd","-o","printer-is-shared=true"))

    def test_ipp_fallback(self):
        with patch("printers.request", side_effect=[ValueError(), [{"printer-name":"Office"}]]):
            self.assertEqual(printers.discover("192.168.1.5")[0][0], "/ipp/print")

    def test_truncated(self):
        with self.assertRaises(ValueError):
            printers.parse(b"\x01\x01\x00\x00\x00\x00\x00\x01\x04")
