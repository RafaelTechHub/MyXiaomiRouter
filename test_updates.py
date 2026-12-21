"""Update transactions using isolated Docker metadata and a temporary backup path."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from container import update as u


class Updates(unittest.TestCase):
    def setUp(self):
        self.old = {
            "Image": "old",
            "Id": "original",
            "State": {"Running": True},
            "HostConfig": {"NetworkMode": "host"},
            "Config": {
                "Cmd": ["serve"],
                "Entrypoint": ["python", "pi_server.py"],
                "Env": ["LAN_ADDRESS=192.168.31.50"],
                "Labels": {"org.myxiaomirouter.drain": "1"},
            },
            "Mounts": [
                {
                    "Destination": u.DATA,
                    "Type": "volume",
                    "RW": True,
                    "Name": "profiles",
                }
            ],
        }
        self.candidate = {"Id": "new", "Os": "linux", "Architecture": "arm64"}
        self.candidate["Config"] = {"Labels": {"org.myxiaomirouter.drain": "1"}}
        self.calls = []
        self.ready = "ready"
        self.assertion = self.enterContext(patch.object(u, "check_running"))
        self.enterContext(patch.object(u, "inspect", return_value=self.old))
        self.enterContext(patch.object(u, "docker", side_effect=self.command))
        self.enterContext(patch.dict(os.environ))
        self.enterContext(
            patch.object(
                u, "BACKUPS", Path(self.enterContext(tempfile.TemporaryDirectory()))
            )
        )
        self.enterContext(patch("builtins.print"))

    def command(self, *args):
        self.calls.append(args)
        if args[0] == "image":
            return json.dumps([self.candidate])
        if args[0] == "exec":
            return self.ready
        if "config" in args:
            return json.dumps(
                {
                    "services": {
                        "myxiaomi": {
                            "environment": {"LAN_ADDRESS": u.address(self.old)},
                            "volumes": [{"target": u.DATA, "source": "settings"}],
                            "image": u.LATEST,
                        }
                    },
                    "volumes": {"settings": {"name": "profiles"}},
                }
            )
        return ""

    def test_stopped(self):
        self.old["State"]["Running"] = False
        u.update("test")
        self.assertFalse(self.calls)

    def test_same_or_busy(self):
        self.candidate["Id"] = "old"
        u.update("test")
        self.assertEqual([x[0] for x in self.calls], ["pull", "image"])
        self.ready = "busy"
        self.candidate["Id"] = "new"
        u.update("test")
        self.assertEqual(self.calls[-1][-1], "prepare-update")

    def test_preserve_newer_starter(self):
        self.candidate.pop("Config")
        u.update("test")
        self.assertEqual([x[0] for x in self.calls], ["pull", "image"])

    def test_bad_mount(self):
        self.old["Mounts"][0]["Type"] = "bind"
        with self.assertRaises(RuntimeError):
            u.update("test")
        self.assertFalse(self.calls)

    def test_preserve(self):
        u.update("test")
        run = next(x for x in self.calls if x[0] == "run")
        self.assertIn("profiles:" + u.DATA, run)
        self.assertIn("LAN_ADDRESS=192.168.31.50", run)
        self.assertEqual(run[-1], "new")
        keys = [x[0] for x in self.calls]
        self.assertLess(keys.index("cp"), keys.index("stop"))
        self.assertion.assert_called_once_with("test", "new", self.old)

    def test_recover(self):
        self.assertion.side_effect = [RuntimeError("unhealthy"), None]
        with self.assertRaisesRegex(RuntimeError, "unhealthy"):
            u.update("test")
        self.assertEqual(self.calls[-1], ("start", "test"))
        self.assertEqual(self.assertion.call_args.args[1], "old")

    def test_compose_rollback(self):
        self.old["Config"]["Labels"].update(
            {
                "com.docker.compose.project": "pi",
                "com.docker.compose.service": "myxiaomi",
            }
        )
        self.assertion.side_effect = [RuntimeError("failure"), None]
        with self.assertRaisesRegex(RuntimeError, "failure"):
            u.update("test", "pi")
        self.assertEqual(sum("up" in c for c in self.calls), 2)
        self.assertEqual(
            os.environ["MYXIAOMI_IMAGE"], "localhost/myxiaomirouter:rollback"
        )
        self.assertEqual(self.assertion.call_args.args[1], "old")
