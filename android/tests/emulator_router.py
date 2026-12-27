"""Loopback-only simulated RN02. Run on the emulator host, never on the LAN."""
import json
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
        global name, permission
        request = urlsplit(self.path)
        key = request.path.split("/")[-1]
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        params = {k: v[0] for k, v in parse_qs(body or request.query).items()}
        if key == "set_router_name":
            name = params["name"]
        if key == "mac_bind":
            bindings.extend(json.loads(params["data"]))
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
        responses = {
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
            "macbind_info": dict(list=bindings, devicelist=[client]),
            "lan_dhcp": dict(info=dict(lanIp=[lan])),
            "portforward": dict(list=rules.get(int(params.get("ftype", 1)), [])),
            "dmz": dmz,
            "ddns": dict(list=list(profiles.values())),
            "get_ps_service": dict(multiwan=dict(enable=int(not single), policy=dict(mode=1, currwan="wan"))),
            "get_wan_status": dict(ipv4=dict(code=0, proto="dhcp", ip=dict(ip="192.168.15.3"))),
            "wan_info": dict(info=dict(link=1, details=dict(wanType="dhcp"), dns=["8.8.8.8"])),
            "wifi_detail_all": dict(info=[dict(ssid="Lab", status=1, password="fixture-only", channel=11, bandwidth=0, hidden=0,txpwr="max",available_channels=[dict(c=11,b=[20,40])], encryption="psk2")]),
            "check_rom_update": dict(needUpdate=0)
        }
        if "--many" in sys.argv:
            for i in range(21,32):
                responses["devicelist"]["list"].append(dict(name=f"Node {i}",mac=f"02:00:00:00:00:{i}",type=i%3,online=1,ip=[dict(ip=f"192.168.31.{i}")]))
        data = json.dumps(dict(code=0, **responses.get(key, {}))).encode()
        if key == "upgrade":
            data = b"""{"nfc":"1"} <div id="nfcSwitch"></div> if('false'=='true'){ $('#nfcSwitch') }""" + b'TIMEZONEMAP = [{"index":"2.6","name":"(UTC-10) Honolulu","timezone":"HST10"}];'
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
