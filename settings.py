import html, json
from ipaddress import IPv4Address, IPv4Network

NET = "xqnetwork/"
STATUS = "misystem/status"
NAME = "misystem/router_name"
WIFI = NET + "wifi_detail_all"
DHCP = NET + "lan_dhcp"
BIND = NET + "macbind_info"
WAN = NET + "wan_info"
DEV = "misystem/devicelist"
MESH = NET + "get_aimesh_config"
SWITCHES = {
    "Target wake time": (NET + "get_twt", "status", NET + "set_twt", "on"),
    "Automatic channel adjustment": (
        NET + "get_ch_adj_enable",
        "ch_adj_en",
        NET + "set_ch_adj_enable",
        "ch_adj_en",
    ),
    "Multi-link operation": (
        NET + "get_hostap_mlo",
        "mlo_enable",
        NET + "set_hostap_mlo",
        "mlo_enable",
    ),
    "Xiaomi IoT relay": (
        NET + "get_miotrelay_switch",
        "enabled",
        NET + "miotrelay_switch",
        "on",
    ),
    "UPnP port mapping": ("xqsystem/upnp", "status", "xqsystem/upnp_switch", "switch"),
}
SEC = {"WPA2": "psk2", "WPA3": "ccmp", "WPA2 + WPA3": "psk2+ccmp"}
POWER = {"High": "max", "Standard": "mid", "Low": "min"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def number(v, lo, hi):
    require(
        str(v).lstrip("-").isdigit() and lo <= int(v) <= hi,
        f"Enter a number from {lo} to {hi}.",
    )
    return int(v)


def dhcp_values(d):
    x = d["info"]
    if x["lanIp"][0]["mask"] == "255.255.0.0":
        first, last = x["startip"], x["endip"]
    else:
        first = str(x["start"])
        last = str(int(first) + int(x["limit"]) - 1)
    minutes = int(x["leasetimeNum"]) * {"m": 1, "h": 60}[x["leasetimeUnit"]]
    return [
        first,
        last,
        str(minutes),
        x.get("dns1", ""),
        x.get("dns2", ""),
        x.get("router", ""),
    ]


def dhcp_payload(d, v):
    lan = d["info"]["lanIp"][0]
    net = IPv4Network((lan["ip"], lan["mask"]), False)
    require(
        net.prefixlen in (16, 24) and str(d["info"]["ignore"]) == "0",
        "Requires active /16 or /24 DHCP.",
    )
    a, b, t, d1, d2, g = v
    ip = IPv4Address(lan["ip"])
    if net.prefixlen == 16:
        start, end = IPv4Address(a), IPv4Address(b)
        require(
            net.network_address < start <= end < net.broadcast_address
            and int(end) - int(start) <= 1024,
            "Choose an ordered pool on this LAN spanning at most 1024 address steps.",
        )
        bounds = dict(startip=a, endip=b, limit=int(end) - int(start) + 1)
    else:
        a = number(a, 1, 254)
        b = number(b, a, 254)
        start, end = net[a], net[b]
        bounds = dict(start=a, end=b, limit=b - a + 1)
    require(not start <= ip <= end, "Exclude the router from the pool.")
    require(not d2 or d1, "Specify primary DNS first.")
    for h in (d1, d2, g):
        if h:
            addr = IPv4Address(h)
            require(
                not (
                    addr.is_loopback
                    or addr.is_multicast
                    or addr.is_unspecified
                    or addr.is_reserved
                ),
                "Invalid address.",
            )
    if g:
        require(
            net.network_address < IPv4Address(g) < net.broadcast_address,
            "Gateway must be on this LAN.",
        )
    return dict(
        **bounds,
        ignore=0,
        leasetime=f"{number(t, 2, 2880)}m",
        dns1=d1,
        dns2=d2,
        router=g,
    )


def wifi_payload(d, values):
    require(len(d["info"]) == 2, "Two radios are required.")
    p = {"bsd": number(d["bsd"], 0, 1)}
    for i, x in enumerate(d["info"], 1):
        s, pw, sec, hidden, power = values[i - 1]
        require(
            s
            and s == s.strip()
            and s.isprintable()
            and len(s.encode()) <= min(32, int(x["ssid_len_limit"])),
            "Invalid network name. Use up to 32 bytes.",
        )
        require(
            8 <= len(pw) <= 63 and pw.isascii() and pw.isprintable() and set(pw) != {"*"},
            "Enter an 8–63 character printable ASCII Wi-Fi password.",
        )
        channel = x["channel"]
        channel = 0 if channel == "auto" else number(channel, 0, 196)
        fields = dict(
            ssid=s,
            pwd=pw,
            encryption=SEC[sec],
            hidden=int(hidden == "Yes"),
            txpwr=POWER[power],
            on=number(x["status"], 0, 1),
            channel=channel,
            bandwidth=x["bandwidth"],
        )
        p.update({k + str(i): v for k, v in fields.items()})
    p["isDFS"] = int(
        bool(p["on2"]) and (52 <= p["channel2"] <= 64 or str(p["bandwidth2"]) == "0")
    )
    return p


def wifi_matches(d, p):
    return len(d["info"]) == 2 and all(
        (html.unescape(str(x[k])) if k == "ssid" else str(x[k]))
        == str(p[field + str(i)])
        for i, x in enumerate(d["info"], 1)
        for k, field in [
            ("ssid", "ssid"),
            ("password", "pwd"),
            ("encryption", "encryption"),
            ("hidden", "hidden"),
            ("txpwr", "txpwr"),
        ]
    )


def reservation(d, lan, mac, ip, name):
    net = IPv4Network((lan["ip"], lan["mask"]), False)
    addr = IPv4Address(ip)
    require(
        addr in net
        and addr not in (net.network_address, net.broadcast_address)
        and ip != lan["ip"],
        "Choose a LAN host address.",
    )
    require(any(x["mac"] == mac for x in d["devicelist"]), "Select a known client.")
    require(
        not any(x["ip"] == ip or x["mac"] == mac for x in d["list"]),
        "Address or client already reserved.",
    )
    require(
        not any(x.get("ip") == ip and x["mac"] != mac for x in d["devicelist"]),
        "Another client uses this address.",
    )
    return dict(data=json.dumps([dict(ip=ip, mac=mac, name=name)]))


def primary_status(r, reply):
    """Read WAN1 runtime fields separately from the editable configuration."""
    try:
        current = r.api(NET + "get_wan_status")["ipv4"]
        if isinstance(current, dict) and current.get("code") == 0:
            return {
                **reply,
                "runtime_v4": {k: current.get(k) for k in ("proto", "ip", "gw", "dns")},
            }
    except (RuntimeError, KeyError, TypeError):
        pass
    return reply


def wan_summary(reply):
    """Normalize optional WAN display fields without changing write payloads."""

    def mapping(v):
        return v if isinstance(v, dict) else {}

    def values(v):
        if isinstance(v, (list, tuple)):
            return ", ".join(filter(None, (values(item) for item in v)))
        if isinstance(v, dict):
            return values(v.get("ip") or v.get("address"))
        if isinstance(v, (str, int, float)):
            return str(v).strip()
        return ""

    def show(*items):
        return next((v for v in map(values, items) if v), "—")

    def status(value, up, down):
        value = str(value).lower()
        if value in ("1", "true", "up", "online", "connected"):
            return up
        if value in ("0", "false", "down", "offline", "disconnected", "off"):
            return down
        return "Unknown"

    w = mapping(mapping(reply).get("info"))
    details = mapping(w.get("details"))
    live = mapping(mapping(reply).get("runtime_v4"))
    v4 = w.get("ipv4")
    first = mapping(v4[0] if isinstance(v4, list) and v4 else v4)
    v6 = mapping(w.get("ipv6_info"))
    dns = show(
        details.get("dns"),
        [w.get("dnsAddrs"), w.get("dnsAddrs1")],
        w.get("dns"),
        first.get("dns"),
        live.get("dns"),
        [w.get("dns1"), w.get("dns2")],
    )
    return {
        "Link": status(w.get("link", w.get("status")), "Connected", "Disconnected"),
        "Type": show(
            live.get("proto"), details.get("wanType"), w.get("wanType"), w.get("proto")
        ),
        "IPv4 address": show(live.get("ip"), v4, w.get("ip"), details.get("ipaddr")),
        "Subnet mask": show(
            mapping(live.get("ip")).get("mask"),
            first.get("mask"),
            details.get("netmask"),
        ),
        "Gateway": show(
            live.get("gw"),
            w.get("gateWay"),
            w.get("gateway"),
            first.get("gateway"),
            details.get("gateway"),
        ),
        "DNS": dns,
        "IPv6 mode": {
            "pi_relay": "Passthrough (Relay)",
            "off": "Disabled",
            "native": "Native",
            "passthrough": "Passthrough",
        }.get(v6.get("ipv6_mode"), show(v6.get("ipv6_mode"))),
        "MTU": show(w.get("mtu"), details.get("mtu")),
        "MAC": show(w.get("mac"), w.get("macaddr")),
        "IPv6": status(v6.get("up", v6.get("wanType")), "Online", "Offline"),
    }


def identity(data):
    hw = data.get(STATUS, {}).get("hardware")
    if not isinstance(hw, dict):
        return ("Unknown", "Unknown")
    return tuple(
        v if isinstance(v, str) and v else "Unknown"
        for v in (hw.get("platform") or hw.get("model"), hw.get("version"))
    )


def validated(data):
    hw = data.get(STATUS, {}).get("hardware")
    return isinstance(hw, dict) and (hw.get("platform"), hw.get("version")) == (
        "RN02",
        "1.0.64",
    )


def snapshot(r):
    result = {STATUS: r.api(STATUS)}
    if not isinstance(result[STATUS], dict):
        raise RuntimeError("Unsupported router status format.")
    if not validated(result):
        # Only common read endpoints. Retain allowlisted fields for display.
        candidates = {}
        for path, key, fields in (
            (NAME, None, "name"),
            (DEV, "list", "name oname ip mac online"),
            (WAN, "info", "status ipv4 gateway dns proto ip mask"),
            (WIFI, "info", "ssid channel encryption status"),
            (DHCP, "info", "lanIp start limit router dns1 dns2"),
            (BIND, "list", "name ip mac"),
        ):
            try:
                value = r.api(path)
                candidates[path] = value
                if key:
                    value = value[key]

                def clean(row):
                    return {k: row[k] for k in fields.split() if k in row}

                if (
                    isinstance(value, list)
                    and key in ("list", "info")
                    and path in (WIFI, DEV, BIND)
                ):
                    result[path] = {
                        key: [clean(x) for x in value if isinstance(x, dict)]
                    }
                elif isinstance(value, dict) and path in (WAN, DHCP, NAME):
                    result[path] = {key: clean(value)} if key else clean(value)
            except (RuntimeError, KeyError, TypeError, ValueError):
                continue
        import model_controls
        pages = {}
        controls = model_controls.detect(r, result, pages=pages)
        model_controls.network(r, result, candidates, pages)
        if controls:
            result["detected"] = controls
        return result
    for path in (
        NAME,
        WIFI,
        WAN,
        DHCP,
        BIND,
        DEV,
        MESH,
        *(x[0] for x in SWITCHES.values()),
    ):
        try:
            v = r.api(path)
            if path == WAN:
                v = primary_status(r, v)
            if path == WIFI:
                for radio in v["info"]:
                    radio.pop("password", None)
            result[path] = v
        except RuntimeError:
            pass
    from advanced import read_extra

    read_extra(r, result)
    import management

    management.read(r, result)
    return result


def save(r, read, write, data, check, get=False):
    hw = r.api(STATUS)["hardware"]
    require(
        (hw["platform"], hw["version"]) == ("RN02", "1.0.64"),
        "Unverified firmware. Read only.",
    )
    if get:
        from urllib.parse import urlencode

        r.api(write + ("?" + urlencode(data) if data else ""))
    else:
        r.api(write, data)
    if write == "xqsystem/dmz_off":
        r.api("xqsystem/dmz_reload")
    import time

    for delay in (
        (1, 2, 4, 6, 8)
        if write == "misystem/set_ps_service"
        or read
        in (
            WIFI,
            "xqnetwork/wan_info?wan_name=WAN2",
            WAN,
            "xqsystem/vpn_status",
            "xqnetwork/get_wan6_v2",
        )
        else (0.5, 1, 2)
    ):
        time.sleep(delay)
        if check(r.api(read)):
            return
    raise RuntimeError(
        "The router accepted the request but the new values could not be verified. Refresh before retrying."
    )


def bulk_reservations(d, lan, items):
    require(items, "Select clients to reserve.")
    rows = []
    for client in items:
        addr = client.get("ip")
        require(isinstance(addr, str) and addr, "Every client needs an IPv4 address.")
        payload = reservation(
            dict(d, list=d["list"] + rows),
            lan,
            client["mac"],
            addr,
            client.get("name", ""),
        )
        rows.extend(json.loads(payload["data"]))
    return dict(data=json.dumps(rows))
