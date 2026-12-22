import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pi_server as pi


class PiControls(unittest.TestCase):
    def cli(self, action):
        output = io.StringIO()
        with (
            patch("sys.argv", ["pi_server.py", action]),
            contextlib.redirect_stdout(output),
        ):
            pi.main()
        return output.getvalue()

    def test_control(self):
        app = Mock()
        app.login_available.return_value = True
        self.assertEqual(pi.control(app, "status"), "Pending")
        app.cancel_login.assert_not_called()
        pi.control(app, "cancel-login")
        app.cancel_login.assert_called_once()
        app.prepare_update.assert_not_called()
        app.prepare_update.return_value = False
        self.assertEqual(pi.control(app, "prepare-update"), "busy")

    def test_addresses(self):
        with patch.object(pi.lan, "lan_addresses", return_value=["192.168.1.42"]):
            self.assertEqual(self.cli("addresses").strip(), "192.168.1.42")

    def test_verified_status(self):
        import hashlib

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"RUNTIME_DIRECTORY": folder}),
            patch("http.client.HTTPSConnection") as https,
            patch.object(pi, "command", return_value="Pending") as control,
        ):
            path = Path(folder) / "pair.json"
            path.write_text(
                json.dumps(
                    [
                        "192.168.1.42",
                        "private-code",
                        hashlib.sha256(b"cert").hexdigest().upper(),
                    ]
                )
            )
            conn = https.return_value
            conn.sock.getpeercert.return_value = b"cert"
            conn.getresponse.return_value.status = 200
            conn.getresponse.return_value.read.return_value = b"Pair with dashboard"
            self.assertEqual(self.cli("health"), "")
            control.assert_not_called()
            report = self.cli("status")
            self.assertNotIn("private-code", report)
            self.assertIn("Pending", report)
            self.assertIn("https://192.168.1.42:8443", report)
            conn.sock.getpeercert.return_value = b"other"
            with self.assertRaises(RuntimeError):
                self.cli("status")

    def test_profile_default_path(self):
        with (
            patch.object(pi, "__file__", "/opt/myxiaomi/pi_server.py"),
            patch.dict(os.environ, {"LOCALAPPDATA": ""}),
            patch.object(pi.os, "geteuid", return_value=1001, create=True),
            patch.object(pi.lan, "routers", return_value={}),
        ):
            self.cli("profiles")
            self.assertEqual(os.environ["LOCALAPPDATA"], "/var/lib/myxiaomi")
