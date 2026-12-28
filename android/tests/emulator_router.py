"""Loopback-only simulated RN02. Run on the emulator host, never on the LAN."""
import json
import gzip
import hashlib

archive = gzip.compress(b"fixture-only backup",mtime=0)
staged = False
uploaded = False
progress = 0
address = "02:00:00:00:00:13"
speed = "0"
ipv6 = dict(mode=0,ip6assign=64)
wan6 = dict(ipv6_mode="native")
firewall = 0

import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

client = dict(name="Tablet", ip="192.168.31.20", mac="02:00:00:00:00:20")
lan = dict(ip="192.168.31.1", mask="255.255.255.0")
bindings = []
permission = 1
rules = {1: [], 2: []}
dmz = dict(status=0, lanip=lan["ip"], lanmask=lan["mask"])
name = "Lab router"
single = "--single" in sys.argv
profiles = {}
vpn = dict(current=dict(id="1", auto=0), list=[dict(id="1", oname="Lab VPN", proto="l2tp", server="vpn.example.org")])
qos = dict(status=dict(on=0, mode=3), band=dict(upload=100, download=400), list=[],
           guest=dict(percent_up=0.2, percent=0.2))
smart = dict(switch=0, mode=1, ulist=[], mlist=[])
filters = dict(model=0, enable=0, macfilter=[])
connection = dict(status=3)


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        global name, permission, firewall, staged, uploaded, progress, address, speed
        request = urlsplit(self.path)
        key = request.path.split("/")[-1]
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if key in ("c_upload", "upload_rom"):
            boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
            header, payload = raw.split(b"\r\n\r\n", 1)
            assert b'name="image"' in header and raw.endswith(b"--"+boundary+b"--\r\n")
            payload = payload.split(b"\r\n--"+boundary)[0]
            if key=="c_upload":
                assert payload == archive
                staged=True
            else:
                assert request.path.startswith("/uploadfile/cgi-bin/luci/;stok=demo/api/")
                assert payload.startswith(b"HDR1")
                uploaded=True
                print("Firmware SHA-256",hashlib.sha256(payload).hexdigest(),flush=True)
            raw=b""
        body=raw.decode()
        params = {k: v[0] for k, v in parse_qs(body or request.query).items()}
        if key == "set_router_name":
            name = params["name"]
        if key=="set_lan_ip":
            lan.update(ip=params["ip"],mask=params["mask"])
            print("LAN changed",flush=True)
        if key=="login":
            print("Login requested",flush=True)
        if key == "mac_bind":
            bindings.extend(json.loads(params["data"]))
            print("Reservations",len(bindings),flush=True)
        if key == "mac_unbind":
            bindings[:] = [x for x in bindings if x["mac"] != params["mac"]]
        if key == "set_mac_filter":
            permission = int(params["wan"])
        if key == "set_dmz":
            dmz.update(status=1, ip=params["ip"])
        if key == "dmz_off":
            dmz.update(status=0)
            dmz.pop("ip", None)
        if key in ("add_redirect", "add_range_redirect"):
            row = dict(name=params["name"], proto=params["proto"], destip=params["ip"])
            if "sport" in params:
                rules[1].append(dict(row, srcport=params["sport"], destport=params["dport"]))
            else:
                rules[2].append(dict(row, srcport=dict(f=params["fport"], t=params["tport"])))
        if key == "delete_redirect":
            for group in rules.values():
                group[:] = [x for x in group if x["proto"] != params["proto"] or
                            (x["srcport"] if isinstance(x["srcport"], str) else x["srcport"]["f"]) != params["port"]]
        if key == "qos_switch" and single:
            qos["status"]["on"] = int(params["on"])
        if key == "vpn_switch" and single:
            connection["status"] = 0 if params["conn"] == "1" else 3
        if key == "ddns_add":
            profiles[params["id"]] = dict(params, enabled=1)
        if key == "ddns_switch":
            profiles[params["id"]]["enabled"] = int(params["on"])
        if key == "ddns_del":
            profiles.pop(params["id"], None)
        if key == "set_wifi_macfilter":
            filters.update(model=int(params["model"]),enable=int(params["enable"]))
        if key == "smartvpn_switch":
            smart.update(switch=int(params["enable"]),mode=int(params["mode"]))
        if key in ("smartvpn_url","smartvpn_mac"):
            items=smart["ulist" if key=="smartvpn_url" else "mlist"]
            value=params.get("url",params.get("macs"))
            (items.append if params["opt"]=="0" else items.remove)(value)
        if key=="c_restore":
            assert staged and set(params["keys"].split(",")) <= {"mi_wifi_info","mi_lan_info"}
            print("Restore",params["keys"],flush=True)
            staged=False
        if key=="flash_rom":
            assert uploaded and params["custom"]=="1"
            print("Local flash accepted",flush=True)
            uploaded=False
        if key=="upgrade_rom":
            assert params["needpermission"]=="1"
            progress=3
        if key=="flash_permission":
            assert progress==5
            print("Cloud installation accepted",flush=True)
            progress=0
        if key=="cancel":
            progress=0
        if key=="mac_clone":
            address=params["mac"]
        if key=="set_wan_speed":
            speed=params["speed"]
        if key=="set_lan6_v2":
            ipv6.update(params)
        if key in ("reboot","shutdown","reset","set_lan6_v2","mac_clone","set_wan_speed"):
            print(key,flush=True)
        if key=="set_wan6_v2":
            wan6.update(params)
            wan6.update(peerdns=int(params.get("autosetipv6")=="0"),dns=[params.get("dns1",""),params.get("dns2","")])
            print("WAN IPv6",params["ipv6_mode"],flush=True)
        if key=="set_ipv6_firewall":
            firewall=int(params["mode"])
            print("Firewall",firewall,flush=True)
        responses = {
            "get_wan6_v2":dict(wan6_cfg=wan6),
            "get_lan6_v2":dict(lan6_cfg=ipv6),
            "c_backup":dict(file="test.gz"),
            "c_upload":dict(des=dict(keys=["mi_wifi_info","mi_lan_info","unknown"])),
            "upload_rom":dict(downgrade=0),
            "upgrade_status":dict(status=progress,percent=70),
            "smartvpn_info": dict(info=smart),
            "wifi_macfilter_info": filters,
            "web_access_info": dict(open=1,list=["02:00:00:00:00:10"]),
            "sys_time": dict(time=dict(year=2026,month=4,day=1,hour=10,min=20,sec=30,index="2.6")),
            "request_smartcontroller": dict(scene_list=[]),
            "get_ps_map": dict(list=[dict(port=i+1,service=v) for i,v in enumerate(["WAN","WAN2","LAN","game"])]),
            "qos_info": qos,
            "vpn": vpn,
            "vpn_status": connection,
            "ddns_get_server": profiles.get(params.get("id"), {}),
            "login": dict(token="demo"),
            "status": dict(hardware=dict(platform="RN02", version="1.0.64"), upTime=7200,
                           wan=dict(downspeed=125000, upspeed=12000)),
            "router_name": dict(name=name, locale="zh"),
            "devicelist": dict(list=[dict(client, type=2, online=1, authority=dict(wan=permission), ip=[dict(ip=client["ip"])])]),
            "macbind_info": dict(list=bindings, devicelist=[client,dict(name="Phone",ip="192.168.31.21",mac="02:00:00:00:00:21")] if "--batch" in sys.argv else [client]),
            "lan_dhcp": dict(info=dict(lanIp=[lan])),
            "portforward": dict(list=rules.get(int(params.get("ftype", 1)), [])),
            "dmz": dmz,
            "ddns": dict(list=list(profiles.values())),
            "get_ps_service": dict(multiwan=dict(enable=int(not single), policy=dict(mode=1, currwan="wan"))),
            "get_wan_status": dict(ipv4=dict(code=0, proto="dhcp", ip=dict(ip="192.168.15.3"))),
            "wan_info": dict(info=dict(mac=address,link=1,ipv4=[dict(ip="192.168.15.3",mask="255.255.255.0")], details=dict(wanType="dhcp"), dns=["8.8.8.8"])),
            "wifi_detail_all": dict(info=[dict(ssid="Lab", status=1, password="fixture-only", channel=11, bandwidth=0, hidden=0,txpwr="max",available_channels=[dict(c=11,b=[20,40])], encryption="psk2")]),
            "check_rom_update": dict(needUpdate=1,version="1.0.65",fileSize=33000000) if "--maintenance" in sys.argv else dict(needUpdate=0)
        }
        if "--many" in sys.argv:
            for i in range(21,32):
                responses["devicelist"]["list"].append(dict(name=({21:"Pixel",22:"Office PC",23:"Kitchen TV",24:"Camera",25:"NAS",26:"Laptop",27:"Printer",28:"Xbox",29:"Sensor",30:"Mesh"} if "--icons" in sys.argv else {}).get(i,f"Node {i}"),mac=f"02:00:00:00:00:{i}",type=i%3+1,online=1,ip=[dict(ip=f"192.168.31.{i}")]))
        data = json.dumps(dict(code=0, **responses.get(key, {}))).encode()
        if key=="get_ipv6_firewall":
            data=json.dumps(dict(code=firewall)).encode()
        if key=="test.gz":
            data=archive
        if key=="upgrade_status" and progress==3:
            progress=5
        if key=="wan":
            options="".join(f'<option value="{n}" {"selected" if n==speed else ""}>' for n in ("0","1000"))
            data=b"#btnMacRecover mac:'02:00:00:00:00:90'"+('<select id="speedselect">'+options+'</select>').encode()
        if key == "upgrade":
            data = b"""{"nfc":"1","infileupload":"1"} xqsystem/upload_rom <div id="nfcSwitch"></div> if('false'=='true'){ $('#nfcSwitch') }""" + b'TIMEZONEMAP = [{"index":"2.6","name":"(UTC-10) Honolulu","timezone":"HST10"}];'
        if key == "wifi":
            data = b'<form method="POST" action="/cgi-bin/luci/;stok=demo/api/xqnetwork/wps_pbc"><button>WPS</button></form>'
        if key == "web":
            data = b"var deviceId = '02:00:00:00:00:10'; newEncryptMode = parseInt('1'); var Encrypt = { key: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'"
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 80), Fixture).serve_forever()
