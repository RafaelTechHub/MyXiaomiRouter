"""RN02 form adapters. All traffic uses the signed-in local management session."""

import hashlib, json, re, struct
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from urllib.parse import urlencode
import requests
from settings import require, number, STATUS, WAN

SYS = "xqsystem/"
MI = "misystem/"
N = "xqnetwork/"
VPN = SYS + "vpn"
STATE = SYS + "vpn_status"
QOS = MI + "qos_info"
PORT = SYS + "portforward?ftype=1"
RANGE = SYS + "portforward?ftype=2"
V6 = N + "get_wan6_v2"
SPEED = "wan speed"
PROTO = {"TCP": 1, "UDP": 2, "TCP + UDP": 3}
MODES = {"DHCP": "dhcp", "Static IPv4": "static", "PPPoE": "pppoe"}
IP6 = {
    "Native": "native",
    "DHCPv6": "dhcpv6",
    "Passthrough": "pi_relay",
    "Disabled": "off",
}
SPEEDS = {
    "Auto negotiation": "0",
    "100 Mbps": "100",
    "1 Gbps": "1000",
    "2.5 Gbps": "2500",
}
KEYS = {
    "mi_wifi_info": "Wi-Fi credentials",
    "mi_network_info": "WAN credentials",
    "mi_lan_info": "LAN and DHCP",
    "mi_basic_info": "Router identity and administrator password",
}


def supported(r):
    hw = r.api(STATUS)["hardware"]
    require(
        (hw["platform"], hw["version"]) == ("RN02", "1.0.64"), "Requires RN02 1.0.64."
    )
    return hw


def read_extra(r, d):
    for path in (VPN, STATE, QOS, PORT, RANGE, V6, SPEED, LAN6, FIREWALL):
        try:
            x = r.api(path)
            if path == V6:
                x["wan6_cfg"].pop("password", None)
            if path == VPN:
                for item in [x["current"], *x["list"]]:
                    item.pop("password", None)
            d[path] = x
        except (KeyError, TypeError, RuntimeError):
            continue
    d.get(WAN, {}).get("info", {}).get("details", {}).pop("password", None)


def speed(page):
    section = re.search(r'<select[^>]*id="speedselect"[^>]*>(.*?)</select>', page, re.S)
    selected = (
        re.search(r'<option[^>]*value="(\d+)"[^>]*selected', section[1])
        if section
        else None
    )
    if not selected:
        raise RuntimeError("No selected WAN speed.")
    return selected[1]


def unicast(value):
    a = IPv4Address(value)
    require(
        not (
            a.is_unspecified
            or a.is_multicast
            or a.is_loopback
            or a.is_reserved
            or a.is_link_local
        ),
        "Enter a unicast IPv4 address.",
    )
    return a


def subnet(lan):
    return IPv4Network((lan["ip"], lan["mask"]), False)


def wan_payload(mode, v, lan):
    kind = MODES[mode]
    p = dict(wanType=kind, dns1=v["dns1"], dns2=v["dns2"])
    require(not p["dns2"] or p["dns1"], "Enter primary DNS first.")
    for x in (p["dns1"], p["dns2"]):
        if x:
            unicast(x)
    if kind == "static":
        ip = unicast(v["ip"])
        gw = unicast(v["gateway"])
        net = IPv4Network((ip, v["mask"]), False)
        require(
            str(net.netmask) == v["mask"] and net.prefixlen <= 30,
            "Enter a valid dotted subnet mask.",
        )
        require(
            gw in net
            and len({ip, gw, net.network_address, net.broadcast_address}) == 4,
            "Gateway and WAN IP must be distinct hosts on one subnet.",
        )
        require(not net.overlaps(subnet(lan)), "WAN overlaps the LAN.")
        require(p["dns1"], "Static mode requires DNS.")
        p.update(staticIp=str(ip), staticMask=v["mask"], staticGateway=str(gw))
    elif kind == "dhcp":
        p.update(autoset=int(not p["dns1"]))
    else:
        require(v["username"] and v["password"], "Enter both PPPoE credentials.")
        p.update(
            autoset=0,
            pppoeName=v["username"],
            pppoePwd=v["password"],
            service=v["service"],
            mtu=number(v["mtu"], 1280, 1492),
            special=int(v["special"] == "Yes"),
        )
    return p


def wan_matches(reply, p):
    info = reply["info"]
    d = info["details"]
    if str(d.get("wanType", "")).strip().lower() != p["wanType"]:
        return False
    dns = [p[k] for k in ("dns1", "dns2") if p[k]]
    if dns and (
        d.get("dns") != dns
        or (p["wanType"] == "dhcp" and str(d.get("peerdns", "0")) != "0")
    ):
        return False
    if not dns and str(d.get("peerdns")) != "1":
        return False
    if p["wanType"] == "static":
        return [d[k] for k in ("ipaddr", "netmask", "gateway")] == [
            p[k] for k in ("staticIp", "staticMask", "staticGateway")
        ]
    if p["wanType"] == "pppoe":
        return (
            d["username"] == p["pppoeName"]
            and int(info["mtu"]) == p["mtu"]
            and d.get("service", "") == p["service"]
            and int(info.get("special", 0)) == p["special"]
            and int(info["status"]) == 1
        )
    return True


def profile(name, proto, server, user, pw, ident=None):
    require(
        name.strip() and user.strip() and pw and proto in ("PPTP", "L2TP"),
        "Complete all VPN fields.",
    )
    require(
        len(server) <= 253
        and all(
            re.fullmatch("[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", x)
            for x in server.split(".")
        ),
        "Enter a host name or IPv4 address without a URL scheme.",
    )
    if re.fullmatch("[0-9.]+", server):
        unicast(server)
    require(
        all(t.isprintable() for t in (name, user, pw)), "Remove control characters."
    )
    p = dict(oname=name, proto=proto.lower(), server=server, username=user, password=pw)
    if ident is not None:
        p["id"] = ident
    return p


def span(rule):
    s = rule["srcport"]
    return (int(s["f"]), int(s["t"])) if isinstance(s, dict) else (int(s), int(s))


def redirect(lan, rules, name, proto, ip, start, end, dest):
    require(
        name.strip() and name.isprintable() and len(name.encode()) <= 64,
        "Choose a short rule name.",
    )
    target = unicast(ip)
    net = subnet(lan)
    require(
        target in net
        and target not in (net.network_address, net.broadcast_address)
        and ip != lan["ip"],
        "Choose a LAN client address.",
    )
    a = number(start, 1, 65535)
    b = number(end, a + 1, 65535) if end else a
    p = dict(name=name, proto=PROTO[proto], ip=ip)
    for x in rules:
        left, right = span(x)
        require(
            not (int(x["proto"]) & p["proto"] and a <= right and b >= left),
            "Overlapping external ports for this protocol.",
        )
    if end:
        require(not dest, "Leave internal port blank for a range.")
        p.update(fport=a, tport=b)
    else:
        p.update(sport=a, dport=number(dest or start, 1, 65535))
    return p


def rule_matches(x, p):
    return (
        x["name"] == p["name"]
        and x["destip"] == p["ip"]
        and int(x["proto"]) == p["proto"]
        and span(x) == (p.get("sport", p.get("fport")), p.get("sport", p.get("tport")))
        and ("dport" not in p or int(x["destport"]) == p["dport"])
    )


def amount(s, lo=0, hi=10000):
    require(
        re.fullmatch(r"\d+(?:\.\d{1,2})?", s) and lo <= float(s) <= hi,
        f"Enter a value from {lo} to {hi} with up to two decimal places.",
    )
    return float(s)


def limits(items, mac, up, down):
    require(any(i["mac"] == mac for i in items), "Select a QoS client.")
    return dict(
        data=json.dumps(
            [
                dict(
                    mac=i["mac"],
                    maxup=up if i["mac"] == mac else i["qos"]["upmax"],
                    maxdown=down if i["mac"] == mac else i["qos"]["downmax"],
                )
                for i in items
                if int(i.get("port", 0)) != 3
            ]
        )
    )


def inspect_image(data):
    require(
        1024 * 1024 < len(data) <= 128 * 1024**2 and data[:4] == b"HDR1",
        "Invalid Xiaomi HDR1 image.",
    )
    end, _, _, model, meta, root = struct.unpack_from("<IIHHII", data, 4)
    require(
        model == 95 and end + 272 == len(data) and 144 <= meta < root < end - 48,
        "Invalid RN02 layout or truncated image.",
    )
    require(
        data[meta + 16 : meta + 48].rstrip(b"\0") == b"xiaoqiang_version"
        and data[root + 16 : root + 48].rstrip(b"\0") == b"root.ubi"
        and data[root + 48 : root + 52] == b"UBI#",
        "Missing version or UBI data.",
    )
    for offset, stop in ((meta, root), (root, end)):
        require(
            data[offset : offset + 4] == b"\xbe\xba\x00\x00"
            and offset + 48 + ((struct.unpack_from("<I", data, offset + 8)[0] + 3) & ~3)
            == stop,
            "Invalid firmware section length.",
        )
    fields = dict(re.findall(rb"option\s+(\w+)\s+'([^']+)'", data[meta + 48 : root]))
    require(
        fields.get(b"HARDWARE") == b"RN02" and fields.get(b"CHANNEL") == b"release",
        "Only RN02 release images are supported.",
    )
    ver = fields.get(b"ROM", b"").decode("ascii")
    require(re.fullmatch(r"\d+\.\d+\.\d+", ver), "Invalid version.")
    return ver, hashlib.sha256(data).hexdigest()


def read_file(path, limit):
    with Path(path).open("rb") as f:
        data = f.read(limit + 1)
    require(0 < len(data) <= limit, "Unexpected file size.")
    return data


def transfer(r, path, upload=None, infile=False):
    require(r.prefix, "Sign in first.")
    url = r.base + r.prefix + "/api/" + path
    if infile:
        url = r.origin + "/uploadfile" + url[len(r.origin) :]
    try:
        with r.session.request(
            "POST" if upload else "GET",
            url,
            files={"image": upload} if upload else None,
            allow_redirects=False,
            timeout=(5, 180),
            stream=True,
        ) as res:
            require(
                res.status_code == 200,
                "Transfer failed. Check the router before retrying.",
            )
            if upload:
                obj = res.json()
                require(obj.get("code") == 0, "Router rejected the upload.")
                return obj
            data = res.raw.read(16 * 1024**2 + 1)
            require(
                len(data) <= 16 * 1024**2 and data[:2] == b"\x1f\x8b",
                "Invalid backup data.",
            )
            return data
    except (requests.RequestException, OSError):
        raise RuntimeError(
            "Transfer interrupted. Check router state before retrying."
        ) from None


def backup(r, path):
    supported(r)
    name = r.api(MI + "c_backup?" + urlencode({"keys": ",".join(KEYS)}))["file"]
    require(re.fullmatch(r"[\w.-]+\.gz", name), "Invalid backup file name.")
    data = transfer(r, MI + "c_download/" + name)
    with open(path, "xb") as f:
        f.write(data)


def stage_restore(r, path):
    supported(r)
    data = read_file(path, 16 * 1024**2)
    require(data[:2] == b"\x1f\x8b", "Select a Xiaomi configuration archive.")
    obj = transfer(r, MI + "c_upload", ("config.tar.gz", data, "application/gzip"))
    keys = [k for k in obj["des"]["keys"] if k in KEYS]
    require(keys, "No supported configuration sections found.")
    return keys


def restore(r, keys):
    supported(r)
    require(keys and all(k in KEYS for k in keys), "Choose at least one section.")
    r.api(MI + "c_restore?" + urlencode({"keys": ",".join(keys)}))


def install(r, path, expected):
    hw = supported(r)
    data = read_file(path, 128 * 1024**2)
    version, digest = inspect_image(data)
    require(digest == expected, "Image changed since inspection.")
    require(
        tuple(map(int, version.split(".")))
        >= tuple(map(int, hw["version"].split("."))),
        "Downgrades are blocked.",
    )
    page = r.request(r.prefix + "/web/setting/upgrade", html=True)
    require(
        "xqsystem/upload_rom" in page and '"infileupload":"1"' in page,
        "Unsupported update page.",
    )
    result = transfer(
        r, SYS + "upload_rom", (Path(path).name, data, "application/octet-stream"), True
    )
    require(
        result.get("downgrade", 0) in (0, "0", False),
        "Router reported a downgrade. Flash cancelled.",
    )
    r.api(SYS + "flash_rom?custom=1")
    return version


LAN6 = N + "get_lan6_v2"
FIREWALL = N + "get_ipv6_firewall"
LAN_MODES = {
    "Automatic": "0",
    "DHCPv6 only": "1",
    "SLAAC + stateless DHCPv6": "2",
    "SLAAC + RDNSS": "3",
}
IP6.update({"Static IPv6": "static", "PPPoE IPv6": "pppoev6"})


def ipv6_payload(mode, values, ipv4):
    from ipaddress import IPv6Address, IPv6Network

    require(mode in IP6.values(), "Select an IPv6 mode.")
    p = dict(ipv6_mode=mode)
    if mode in ("native", "off"):
        return p
    p.update(automode=0)
    if mode == "pi_relay":
        require(ipv4 != "pppoe", "Passthrough is unavailable on PPPoE.")
        return p

    def clean(k):
        addr = IPv6Address(values[k])
        require(
            not (
                addr.is_multicast
                or addr.is_unspecified
                or addr.is_loopback
                or addr.scope_id
            ),
            "Invalid IPv6 host.",
        )
        return str(addr)

    manual = bool(values["dns1"])
    require(manual or not values["dns2"], "Enter primary DNS first.")
    if manual:
        p.update(dns1=clean("dns1"), dns2=clean("dns2") if values["dns2"] else "")
    if mode == "static":
        require(manual, "Set IPv6 DNS.")
        p.update(ip6addr=clean("ip6addr"), ip6gw=clean("ip6gw"))
        require(p["ip6addr"] != p["ip6gw"], "Gateway cannot equal the WAN address.")
    else:
        p.update(autosetipv6=int(manual), nat6_enabled=int(values["nat"] == "Enabled"))
        if mode == "pppoev6":
            reuse = values["reuse"] == "Yes"
            require(
                not reuse or ipv4 == "pppoe",
                "Set IPv4 PPPoE first or supply separate credentials.",
            )
            p.update(use_pppoev4=int(reuse))
            if not reuse:
                require(
                    values["user"] and values["password"],
                    "Enter IPv6 PPPoE credentials.",
                )
                p.update(
                    ipv6DialAccount=values["user"], ipv6DialPassword=values["password"]
                )
    if mode == "static" or p.get("nat6_enabled"):
        length = number(values["ip6prefixlen"], 48, 64)
        prefix = IPv6Network((clean("ip6prefix"), length))
        p.update(ip6prefix=str(prefix.network_address), ip6prefixlen=length)
    return p


def match6(reply, p):
    from ipaddress import IPv6Address

    d = reply["wan6_cfg"]
    for k in ("ipv6_mode", "ip6prefixlen", "nat6_enabled", "use_pppoev4"):
        if k in p and str(d.get(k)) != str(p[k]):
            return False
    for k in ("ip6addr", "ip6gw", "ip6prefix"):
        if k in p and IPv6Address(d[k]) != IPv6Address(p[k]):
            return False
    if "dns1" in p and [IPv6Address(v) for v in d.get("dns", []) if v] != [
        IPv6Address(p[k]) for k in ("dns1", "dns2") if p[k]
    ]:
        return False
    if p.get("autosetipv6") == 0 and str(d.get("peerdns")) != "1":
        return False
    return "ipv6DialAccount" not in p or d.get("username") == p["ipv6DialAccount"]


def plugin_file(path):
    require(Path(path).suffix.lower() == ".mpk", "Choose a Xiaomi MPK file.")
    data = read_file(path, 64 * 1024**2)
    return data, hashlib.sha256(data).hexdigest()


def install_plugin(r, path, expected):
    supported(r)
    data, digest = plugin_file(path)
    require(digest == expected, "Package changed after review.")
    page = r.request(r.prefix + "/web/setting/upgrade", html=True)
    require(
        "btnUpload_plug" in page and "xqsystem/upload_plug" in page,
        "Router does not offer package installation.",
    )
    return transfer(
        r,
        SYS + "upload_plug",
        (Path(path).name, data, "application/octet-stream"),
        '"infileupload":"1"' in page,
    )
