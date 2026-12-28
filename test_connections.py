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


class DeviceRules(unittest.TestCase):
    def setUp(self):
        self.addr="02:00:00:00:00:02"
        self.r=Mock(client_mac="02:00:00:00:00:04")
        self.row=dict(mac=self.addr,online=1,type=2,isap=0,pctlv2=0,
                      ip=[{"ip":"192.168.31.90"}],authority={"wan":1})
        self.devices={"list":[self.row]}
        self.old=c.client_state(self.devices,self.addr,self.r.client_mac)

    def test_protected(self):
        for change in [dict(isap=1),dict(online=0),dict(pctlv2=1),dict(ip=[])]:
            with patch.dict(self.row,change),self.assertRaises(ValueError):
                c.client_state(self.devices,self.addr,self.r.client_mac)
        with self.assertRaises(ValueError):
            c.client_state(self.devices,self.addr,self.addr)
        self.devices["list"].append(self.row)
        with self.assertRaises(ValueError):
            c.client_state(self.devices,self.addr,self.r.client_mac)

    def test_stale(self):
        self.row["authority"]["wan"]=0
        self.r.api.return_value=self.devices
        with self.assertRaises(ValueError):
            c.save_rule(self.r,None,self.addr,self.old)
        self.r.api.assert_called_once_with(c.s.DEV)

    def test_wifi_list(self):
        from test_router import HW
        state=dict(model=0,enable=1,macfilter=[])
        writes=[]
        def api(path):
            if path==c.s.DEV:return self.devices
            if path==mg.FILTER:return state
            if path==c.s.STATUS:return HW
            writes.append(path.split("?")[0])
            state["macfilter"]=[] if state["macfilter"] else [{"mac":self.addr}]
            return {}
        self.r.api.side_effect=api
        for _ in range(2):
            c.save_rule(self.r,None,self.addr,self.old,c.blocklist(state))
        self.assertEqual(writes,["xqnetwork/manually_add","xqnetwork/edit_device"])
        for change in [dict(model=1),dict(enable=0)]:
            with patch.dict(state,change),self.assertRaises(ValueError):
                c.save_rule(self.r,None,self.addr,self.old,frozenset())
        self.assertEqual(len(writes),2)
