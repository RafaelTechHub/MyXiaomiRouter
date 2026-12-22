import hashlib
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import windows_updates as updates


def response(payload=b""):
    result = MagicMock(status_code=200, is_redirect=False)
    result.__enter__.return_value = result
    result.iter_content.return_value = [payload]
    return result


class WindowsUpdateTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cancel = threading.Event()
        self.session = self.enterContext(
            patch.object(updates.requests, "Session")
        ).return_value.__enter__.return_value
        self.test_build = self.enterContext(patch.object(updates, "test_build"))
        self.enterContext(patch.object(updates, "VERSION", "v1.0.9"))
        self.existing = self.folder / "routers.json"
        self.existing.write_bytes(b"saved profiles")
        self.prepare("MyXiaomiRouter.exe")

    def prepare(self, name):
        self.name = name
        self.path = self.folder / name
        self.path.write_bytes(b"original")
        self.initial = self.path.stat()
        self.tag = "v1.0.10"
        self.new = b"new build"
        self.metadata = response()
        self.binary = response(self.new)
        self.manifest = response()
        self.release = {
            "draft": False,
            "prerelease": False,
            "tag_name": self.tag,
            "assets": [self.item(name, self.new)],
        }
        self.set_checksum(hashlib.sha256(self.new).hexdigest())
        self.metadata.json.return_value = self.release
        self.session.get.side_effect = [self.metadata, self.manifest, self.binary]

    def set_checksum(self, digest):
        content = f"{digest}  {self.name}\r\n".encode()
        self.manifest.iter_content.return_value = [content]
        self.release["assets"][1:] = [self.item("SHA256SUMS.txt", content)]

    def item(self, name, data):
        return {
            "name": name,
            "size": len(data),
            "state": "uploaded",
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
            "browser_download_url": f"https://github.com/{updates.REPO}/releases/download/{self.tag}/{name}",
        }

    def check(self):
        return updates.check(
            self.path, self.name, self.initial, lambda _: None, self.cancel
        )

    def test_both_apps_preserve_settings_and_previous_version(self):
        for name in updates.TESTS:
            with self.subTest(name=name):
                self.prepare(name)
                self.assertEqual(self.check(), self.tag)
                self.assertEqual(self.path.read_bytes(), self.new)
                self.assertEqual(
                    self.path.with_suffix(".previous.exe").read_bytes(), b"original"
                )
                self.assertEqual(self.test_build.call_args.args[1], name)
                self.assertEqual(self.existing.read_bytes(), b"saved profiles")

    def test_skip_older_same_draft_or_prerelease(self):
        for key, value in [
            ("tag_name", "v1.0.8"),
            ("tag_name", "v1.0.9"),
            ("draft", True),
            ("prerelease", True),
        ]:
            self.prepare(self.name)
            self.release[key] = value
            self.assertIsNone(self.check())
        self.test_build.assert_not_called()

    def test_reject_invalid_version_and_asset(self):
        for value in ("latest", "v1.0.10-rc1", "v1.0.10/../", None):
            with self.assertRaises(updates.UpdateError):
                updates.version(value)
        self.release["assets"][0]["browser_download_url"] = "https://example.org/file"
        with self.assertRaises(updates.UpdateError):
            self.check()
        self.test_build.assert_not_called()

    def test_corruption_is_never_executed(self):
        self.binary.iter_content.return_value = [b"bad build"]
        with self.assertRaises(updates.UpdateError):
            self.check()
        self.test_build.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b"original")
        self.assertFalse(list(self.folder.glob(".mxr-*")))

    def test_manifest_mismatch(self):
        self.set_checksum("0" * 64)
        with self.assertRaises(updates.UpdateError):
            self.check()
        self.test_build.assert_not_called()

    def test_redirect_off_github(self):
        self.binary.is_redirect = True
        self.binary.headers = {"Location": "https://example.com/fake"}
        with self.assertRaises(updates.UpdateError):
            self.check()
        self.test_build.assert_not_called()

    def test_self_test_failure(self):
        self.test_build.side_effect = updates.UpdateError("test failed")
        with self.assertRaises(updates.UpdateError):
            self.check()
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_locked_destination_restores_original(self):
        rename = Path.rename

        def deny(source, target):
            if source.parent != self.folder:
                raise PermissionError("locked")
            return rename(source, target)

        with patch.object(Path, "rename", deny), self.assertRaises(PermissionError):
            self.check()
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_concurrent_update(self):
        self.path.rename(self.folder / "other.exe")
        self.path.write_bytes(b"newer build")
        with self.assertRaises(updates.UpdateError):
            self.check()
        self.assertEqual(self.path.read_bytes(), b"newer build")

    def test_existing_backup_preserved(self):
        previous = self.path.with_suffix(".previous.exe")
        previous.write_bytes(b"keep")
        self.check()
        self.assertEqual(previous.read_bytes(), b"keep")
        self.assertEqual(
            self.path.with_suffix(".v1.0.9.previous.exe").read_bytes(), b"original"
        )

    def test_cancel_before_install(self):
        self.test_build.side_effect = lambda *_: self.cancel.set()
        self.assertIsNone(self.check())
        self.assertEqual(self.path.read_bytes(), b"original")


@unittest.skipUnless(sys.platform == "win32", "Windows application menus")
class MenuTests(unittest.TestCase):
    def test_launcher_and_desktop(self):
        import tkinter as tk

        import app
        import lan

        def verify(root):
            root.withdraw()
            try:
                bar = root.nametowidget(root.cget("menu"))
                menu = root.nametowidget(bar.entrycget(0, "menu"))
                self.assertIn(updates.VERSION, bar.entrycget(0, "label"))
                desktop = isinstance(root, app.App)
                name = "MyXiaomiRouter.exe" if desktop else "MyXiaomiRouter-LAN.exe"
                if desktop:
                    root.login()
                    self.assertTrue(bar.winfo_exists())
                with (
                    patch.object(updates, "check", return_value=None) as check,
                    patch("tkinter.messagebox.showinfo") as alert,
                ):
                    menu.invoke(2)
                    preference = (
                        Path(os.environ["LOCALAPPDATA"])
                        / "MyXiaomiRouter"
                        / (name + ".updates-off")
                    )
                    self.assertTrue(preference.exists())
                    menu.invoke(1)
                    for _ in range(40):
                        root.update()
                        if alert.called:
                            break
                        time.sleep(0.025)
                    self.assertTrue(alert.called)
                    self.assertEqual(check.call_args.args[1], name)
                    self.assertEqual(menu.entrycget(0, "label"), "Up to date")
            finally:
                for timer in root.tk.splitlist(root.tk.call("after", "info")):
                    root.after_cancel(timer)
                root.destroy()

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, {"LOCALAPPDATA": folder}),
            patch.object(sys, "frozen", True, create=True),
        ):
            root = app.App()
            updates.attach(root, "MyXiaomiRouter.exe")
            verify(root)
            with patch.object(tk.Tk, "mainloop", verify):
                lan.main()
