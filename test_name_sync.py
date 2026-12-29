import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import name_sync as ns
import profiles

IP = "192.168.31.1"
HOST = "192.168.31.50"
MAC = "02:11:22:33:44:55"


class Sync(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.location = self.enterContext(patch.object(profiles,"location",return_value=self.root/"routers.json"))
        self.enterContext(patch.object(ns,"start"))
        self.code = ns.issue(IP,HOST,"a"*64)
        self.secret = ns.parse(self.code,IP)[2]

    def test_scope_and_revocation(self):
        for router,token in ((IP,"x"*64),("192.168.31.2",self.secret)):
            with self.assertRaises(PermissionError):
                ns.exchange(router,token,{"first":False,"values":{"WAN1":"test"}})
        for values in ({"WAN3":"invalid"},{"WAN1":"x"*25},{MAC:"bad\nname"},{"password":"bad"},{MAC:1}):
            with self.assertRaises(ValueError):
                ns.exchange(IP,self.secret,{"first":False,"values":values})
        self.assertEqual(ns.names(IP),{})
        ns.disconnect(IP)
        with self.assertRaises(PermissionError):
            ns.exchange(IP,self.secret,{"first":False,"values":{}})

    def test_initial_merge_offline_reset_and_in_flight_edit(self):
        profiles.name_wan(IP,"WAN1","Fiber")
        def transport(host,code,first,changes):
            with patch.object(profiles,"location",return_value=self.root/"routers.json"):
                return ns.exchange(host,self.secret,{"first":first,"values":changes})
        with patch.object(profiles,"location",return_value=self.root/"phone"/"routers.json"):
            profiles.name_wan(IP,"WAN1","Old")
            profiles.name_device(IP,MAC,"Desk")
            with patch.object(ns,"request_names",side_effect=transport):
                ns.sync(IP,self.code)
            self.assertEqual(ns.names(IP),{"WAN1":"Fiber",MAC:"Desk"})
            profiles.name_device(IP,MAC,"")
            with patch.object(ns,"request_names",side_effect=OSError):
                with self.assertRaises(OSError):
                    ns.sync(IP)
            self.assertEqual(ns.snapshot(IP)["pending"],{MAC:""})
            def racing(*args):
                profiles.name_wan(IP,"WAN2","Cable")
                return transport(*args)
            with patch.object(ns,"request_names",side_effect=racing):
                ns.sync(IP)
            self.assertEqual(ns.snapshot(IP)["pending"],{"WAN2":"Cable"})
            with patch.object(ns,"request_names",side_effect=transport):
                ns.sync(IP)
        self.assertEqual(ns.names(IP),{"WAN1":"Fiber","WAN2":"Cable"})
        ns.exchange(IP,self.secret,{"first":True,"values":{MAC:"Stale phone"}})
        self.assertNotIn(MAC,ns.names(IP))

    def test_desktop_receives_remote_and_sends_local_edits(self):
        import app
        import time
        from unittest.mock import Mock
        import test_web_screens as tw
        from tkinter import simpledialog
        self.enterContext(patch.object(profiles, "menu",return_value=set(app.App.pages)))
        self.enterContext(patch.object(simpledialog, "askstring", return_value=self.code))
        client=self.root/"pc"/"routers.json"
        self.location.return_value=client
        incoming={"WAN1":"Fiber", MAC:"Work tablet"}
        self.enterContext(patch.object(ns,"request_names",return_value=incoming))
        window=app.App()
        self.addCleanup(window.destroy)
        window.attributes("-alpha",0)
        window.printer_watch=Mock()
        window.dashboard((Mock(host=IP,https=False),tw.data(tw.ad.Fixture())))
        window.sync_names()
        until=time.monotonic()+3
        while window.busy and time.monotonic()<until:
            window.update()
            time.sleep(.01)
        window.check_labels(window.toolbar)
        self.assertEqual(window._wan_text("WAN1"),"WAN1 · Fiber")
        self.assertEqual(profiles.device_names(IP)[MAC],"Work tablet")
        profiles.name_wan(IP,"WAN2","Cable")
        profiles.name_device(IP,MAC,"Tablet")
        with patch.object(ns,"request_names",return_value={"WAN2":"Cable",MAC:"Tablet"}) as exchange:
            ns.sync(IP)
            self.assertEqual(exchange.call_args.args[-1],{"WAN2":"Cable",MAC:"Tablet"})
        self.assertEqual(ns.snapshot(IP)["pending"],{})

    def test_migration(self):
        other="192.168.1.1"
        (self.root/"device-names.json").write_text(json.dumps({other:{MAC:"Printer"}}))
        (self.root/"wan-names.json").write_text(json.dumps({other:{"WAN2":"Cable"}}))
        profiles.name_wan(other,"WAN1","Fiber")
        self.assertEqual(ns.names(other),{MAC:"Printer","WAN1":"Fiber","WAN2":"Cable"})
        self.assertEqual(profiles.device_names(other),{MAC:"Printer"})

    def test_pinned_https_exchange(self):
        import lan
        from cheroot.wsgi import Server
        import threading
        from urllib3 import HTTPSConnectionPool
        from urllib3.exceptions import SSLError
        server=Server(("127.0.0.1",0),lan.create_app(HOST,"test"))
        server.ssl_adapter,pin=lan.tls(HOST,self.root)
        ns.remember_identity(HOST,(self.root/"lan.crt").read_bytes(),(self.root/"lan.key").read_bytes())
        self.assertEqual(lan.tls(HOST,self.root)[1],pin)
        server.prepare()
        self.addCleanup(server.stop)
        threading.Thread(target=server.serve,daemon=True).start()
        def loopback(server_ip,port,**kw):
            return HTTPSConnectionPool(*server.bind_addr,headers={},**kw)
        with patch("urllib3.HTTPSConnectionPool",side_effect=loopback):
            with self.assertRaises(SSLError):
                ns.request_names(IP,self.code,False,{"WAN1":"untrusted"})
            self.assertEqual(ns.names(IP),{})
            code=ns.issue(IP,HOST,pin)
            self.assertEqual(ns.request_names(IP,code,True,{"WAN1":"Fiber"}),{"WAN1":"Fiber"})
