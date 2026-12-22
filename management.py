"""Management forms from the RN02 China 1.0.64 web interface."""

import re
from datetime import datetime
from ipaddress import IPv4Address
from advanced import N, MI, SYS, PORT, RANGE, supported, subnet, unicast
from settings import require, number, WAN, DHCP

DDNS = N + "ddns"
DMZ = SYS + "dmz"
PS = MI + "get_ps_service?service="
SET_PS = MI + "set_ps_service"
MULTI = PS + "multiwan"
PORTS = MI + "get_ps_map"
RULES = N + "get_multiwan_dev_policies"
CLIENTS = N + "get_multiwan_dev_list"
REMIND = MI + "query_wan_no_remind"
WAN2 = N + "wan_info?wan_name=WAN2"
FILTER = N + "wifi_macfilter_info"
WEB = MI + "web_access_info"
TIME = MI + "sys_time"
LED = "status led"
CHECK = SYS + "check_rom_update"
PROGRESS = SYS + "upgrade_status"
PROVIDERS = {
    x: i
    for i, x in enumerate(
        [
            "Oray",
            "No-IP",
            "3322.org",
            "Alibaba Cloud",
            "Tencent DNSPod",
            "Huawei Cloud",
            "Baidu Cloud",
            "Cloudflare",
            "DynDNS",
        ],
        1,
    )
}
FAMILIES = {"IPv4": 0, "IPv6": 1, "IPv4 and IPv6": 2}
MODES = {
    "Load balancing": 0,
    "Prefer WAN1, WAN2 backup": 1,
    "Prefer WAN2, WAN1 backup": 2,
}
SERVICES = {"Gaming port": "game", "Link aggregation": "lag", "IPTV": "iptv"}
PATHS = (
    DDNS,
    DMZ,
    MULTI,
    PORTS,
    RULES,
    CLIENTS,
    REMIND,
    WAN2,
    FILTER,
    WEB,
    TIME,
    LED,
    *(PS + s for s in SERVICES.values()),
)


def read(r, d):
    for key in (*PATHS, SPEED2, FORCE, COUNTRIES, NFC, DEFAULT_MACS):
        try:
            x = r.api(key)
            if key == COUNTRIES:
                x["editable"] = region_enabled(r)
            if key == WAN2:
                x["info"]["details"].pop("password", None)
            if key == DDNS:
                for i in x["list"]:
                    for k in ("username", "password", "secret", "token"):
                        i.pop(k, None)
            d[key] = x
        except (KeyError, TypeError, RuntimeError):
            continue


def led(page):
    tag = re.search(r'<[^>]+\bid="ledswitch"[^>]*>', page)
    m = tag and re.search(r'data-on="([01])"', tag[0])
    if not m:
        raise RuntimeError("Status LED unavailable.")
    return int(m[1])


def mac(value):
    s = value.strip().upper().replace("-", ":")
    require(
        re.fullmatch(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}", s)
        and not int(s[:2], 16) % 2
        and s != "00:00:00:00:00:00",
        "Enter a unicast MAC address.",
    )
    return s


def hostname(domain):
    domain = domain.strip().lower().rstrip(".").encode("idna").decode()
    require(
        0 < len(domain) <= 253
        and "." in domain
        and not domain.split(".")[-1].isdigit()
        and all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in domain.split(".")
        ),
        "Enter a DNS hostname without a URL or path.",
    )
    return domain


def ddns(provider, domain, user, secret, wan, family, interval, force, edit=False):
    ident = PROVIDERS[provider]
    domain = hostname(domain)
    user = "Bearer" if ident == 8 else user.strip()
    require(
        user and secret and user.isprintable() and secret.isprintable(),
        "Enter the provider credentials.",
    )
    require(
        wan == "WAN1" or (wan == "WAN2" and family == "IPv4"),
        "WAN2 supports IPv4 only.",
    )
    p = dict(
        id=ident,
        domain=domain,
        username=user,
        password=secret,
        wanindex=wan,
        iptype=FAMILIES[family],
        checkinterval=number(interval, 1, 9999),
        forceinterval=number(force, 1, 9999),
    )
    if not edit:
        p["enable"] = 1
    return p


def ddns_matches(r, reply, p):
    entry = next((i for i in reply["list"] if int(i["id"]) == p["id"]), None)
    if not entry or ("enable" in p and int(entry["enabled"]) != 1):
        return False
    result = r.api(N + "ddns_get_server", dict(id=p["id"]))
    return all(
        str(result.get(k)) == str(v)
        for k, v in p.items()
        if k not in ("id", "enable", "password")
    )


def target(state, ip):
    require(int(state["status"]) in (0, 1), "Disable port forwarding before using DMZ.")
    net = subnet({"ip": state["lanip"], "mask": state["lanmask"]})
    addr = unicast(ip)
    require(
        addr in net
        and addr
        not in (
            net.network_address,
            net.broadcast_address,
            IPv4Address(state["lanip"]),
        ),
        "Choose a LAN client, excluding the router.",
    )
    return {"ip": ip}


def policies(d):
    return [x for rows in d["info"].values() if isinstance(rows, list) for x in rows]


def policy(rows, addr, wan, name="", manual=False, delete=False):
    addr = mac(addr)
    require(wan in ("WAN1", "WAN2"), "Choose a valid uplink.")
    old = next((x for x in rows if mac(x["mac"]) == addr), None)
    require(old or not delete, "Policy no longer present.")
    require(old or len(rows) < 1000, "Maximum of 1000 policies.")
    if old:
        manual = int(old["manual"])
        name = old.get("oname", "")
        if delete:
            wan = old["wan"]
    p = dict(mac=addr, wan=wan, opt=int(delete), manual=int(manual))
    if manual:
        require(
            0 < len(name.strip()) <= 100 and name.isprintable(), "Enter a device name."
        )
        p["oname"] = name
    return p


def policy_state(data):
    return {mac(x["mac"]): x["wan"] for x in policies(data)}


def port_service(value):
    return {"游戏网口": "game", "聚合口": "lag"}.get(value, str(value).lower())


def port_label(value):
    return next((name for name, key in SERVICES.items() if key == port_service(value)), value)


def free_ports(d, service):
    return [
        str(x["port"]) for x in d["ports"] if port_service(x["service"]) in ("lan", service)
    ]


def dual(state, ports, enabled, mode, secondary, bw1, bw2):
    mode = MODES[mode]
    p = dict(service="multiwan", enable=int(enabled))
    p["policy[mode]"] = mode
    for k, value in enumerate((bw1, bw2), 1):
        p[f"policy[bandwidth_wan{k}]"] = (
            number(value, 1, 10000)
            if enabled and mode == 0
            else state.get("policy", {}).get(f"bandwidth_wan{k}", 0)
        )
    if enabled and mode == 0:
        a, b = p["policy[bandwidth_wan1]"], p["policy[bandwidth_wan2]"]
        require(
            max(a, b) <= 100 * min(a, b),
            "The maximum supported capacity ratio is 100 to 1.",
        )
    if enabled:
        primary = next(
            (str(x["port"]) for x in ports["ports"] if x["service"] in ("WAN", "WAN1")),
            None,
        )
        require(
            primary and secondary in free_ports(ports, "wan2") and primary != secondary,
            "Choose a free LAN port for WAN2.",
        )
        for i, port in enumerate((primary, secondary)):
            p[f"port_map[{i}][name]"] = f"WAN{i + 1}"
            p[f"port_map[{i}][port]"] = port
    return p


def dual_matches(reply, p):
    d = reply["multiwan"]
    if int(d["enable"]) != p["enable"]:
        return False
    if not p["enable"]:
        return True
    ports = {x["name"]: str(x["port"]) for x in d["port_map"]}
    return (
        all(ports.get(f"WAN{i + 1}") == p[f"port_map[{i}][port]"] for i in range(2))
        and int(d["policy"]["mode"]) == p["policy[mode]"]
        and (
            p["policy[mode]"] != 0
            or all(
                int(d["policy"][k]) == p["policy[" + k + "]"]
                for k in ("bandwidth_wan1", "bandwidth_wan2")
            )
        )
    )


def service_config(
    key, state, ports, enabled, chosen, bridge=False, vid="", priority=""
):
    require(key in SERVICES.values(), "Unknown port service.")
    p = dict(service=key, enable=int(enabled), ports="")
    if enabled:
        require(
            len(set(chosen)) == len(chosen) == (2 if key == "lag" else 1)
            and all(
                v in free_ports(ports, key) or v in str(state.get("ports", "")).split()
                for v in chosen
            ),
            "Select distinct available Ethernet ports.",
        )
        p["ports"] = " ".join(chosen)
    if key == "iptv":
        p.update(
            profile=int(bridge),
            vid=0 if bridge or not enabled else number(vid, 1, 4094),
            priority=0 if bridge or not enabled else number(priority, 0, 7),
        )
        if enabled and not bridge:
            require(
                str(p["vid"])
                not in re.findall(r"\d+", str(state.get("forbid_vid", ""))),
                "This VLAN ID is reserved.",
            )
    elif "mode" in state:
        p["mode"] = state["mode"]
    return p


def service_matches(d, p):
    x = d[p["service"]]
    return int(x["enable"]) == p["enable"] and (
        not p["enable"]
        or (
            set(str(x["ports"]).split()) == set(p["ports"].split())
            and all(
                str(x[k]) == str(p[k])
                for k in ("profile", "vid", "priority")
                if k in p and (k == "profile" or not p.get("profile"))
            )
        )
    )


def preflight(r, read, write, p, previous):
    if write == SYS + "set_mac_filter":
        require(
            device_permission(r.api(read), p["mac"], r.client_mac) == 1 - p["wan"],
            "Device permissions changed. Refresh first.",
        )
    if read == SMART:
        single_wan(r)
        if write != MI + "smartvpn_switch":
            info = r.api(SMART)["info"]
            require(
                int(info["switch"]) == 1
                and int(info["mode"]) == (2 if "macs" in p else 1),
                "Smart VPN mode changed. Refresh first.",
            )
    if write == N + "mac_clone":
        from settings import WAN

        fresh = {WAN: r.api(WAN)}
        if int(r.api(MULTI)["multiwan"]["enable"]):
            fresh[WAN2] = r.api(WAN2)
        require(
            read in fresh and fresh[read]["info"]["mac"] == previous["info"]["mac"],
            "Refresh the WAN status before changing the address.",
        )
        clone_payload(fresh, p.get("wan_name", "WAN1"), p["mac"])
    if write == N + "set_nfc_status":
        require(r.api(NFC) is not None, "NFC is unavailable.")
    if read == RULES:
        require(
            policy_state(r.api(read)) == policy_state(previous),
            "Routing policies changed. Refresh first.",
        )
    if write == SET_PS:
        current = r.api(read)[p["service"]]
        prior = previous[p["service"]]
        if read == MULTI:
            require(
                dual_configuration(current) == dual_configuration(prior),
                "Dual-WAN mode, port assignments or configured speeds changed since the last refresh. Refresh and review the settings.",
            )
        else:
            require(
                all(
                    current.get(k) == prior.get(k)
                    for k in ("ports", "enable", "mode", "vid", "profile", "priority")
                ),
                "Port configuration changed. Refresh first.",
            )
        ports = r.api(PORTS)
        if p["enable"] and read == MULTI:
            require(
                p["port_map[1][port]"] in free_ports(ports, "wan2"),
                "WAN2 port no longer free.",
            )
        elif p["enable"]:
            require(
                set(p["ports"].split())
                <= set(
                    free_ports(ports, p["service"])
                    + str(current.get("ports", "")).split()
                ),
                "Port no longer free.",
            )
    if read == DMZ and "ip" in p:
        target(r.api(DMZ), p["ip"])
        require(
            not r.api(PORT)["list"] and not r.api(RANGE)["list"],
            "Remove conflicting forwarding rules first.",
        )
    if read in (PORT, RANGE) and write != SYS + "delete_redirect":
        require(int(r.api(DMZ)["status"]) != 1, "Disable DMZ first.")


def offer(r):
    data = r.api(CHECK)
    require(str(data.get("needUpdate")) in ("0", "1"), "Unknown update response.")
    if not int(data["needUpdate"]):
        return None
    v = str(data["version"])
    require(
        re.fullmatch(r"\d+\.\d+\.\d+", v)
        and tuple(map(int, v.split("."))) > (1, 0, 64),
        "No compatible newer RN02 release reported.",
    )
    return v, int(data.get("fileSize") or 0)


def start_update(r, expected):
    supported(r)
    require(expected and offer(r) == expected, "The update offer changed. Check again.")
    r.api(SYS + "upgrade_rom?needpermission=1")


def poll_update(r, cancel, notify, sleep=None):
    from time import sleep as wait

    sleep = sleep or wait
    errors = {
        6: "Download failed.",
        7: "Not enough router storage.",
        8: "Download failed.",
        9: "Firmware verification failed.",
        10: "Flash failed.",
    }
    for attempt in range(600):
        sleep(2)
        state = r.api(PROGRESS)
        status = int(state["status"])
        if status in errors:
            raise RuntimeError(errors[status])
        if status in (5, 11, 12):
            notify("Installing firmware. Keep power connected.", False)
            r.api(SYS + "flash_permission")
            return "installing"
        if status == 3:
            if cancel.is_set():
                r.api(SYS + "cancel")
                return "cancelled"
            notify(
                f"Downloading firmware   {number(state.get('percent', 0), 0, 100)}%",
                True,
            )
        elif status == 0 and attempt > 4:
            raise RuntimeError(
                "No active upgrade reported. Reconnect and verify the version."
            )
        else:
            notify("Waiting for router verification…", False)
    raise RuntimeError("Status monitoring timed out. Check the router before retrying.")


def router_time(data):
    return datetime(
        *(int(data["time"][k]) for k in ("year", "month", "day", "hour", "min", "sec"))
    )


def password_form(page, old, new):
    import hashlib, base64, time, secrets
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.padding import PKCS7

    macid = re.search(r"var deviceId = '([a-fA-F0-9:]{17})'", page)
    key = re.search(r"var Encrypt\s*=\s*\{\s*key:\s*'([a-f0-9]{32})'", page)
    iv = re.search(r"iv:\s*'([a-f0-9]{32})'", page)
    require(
        macid and key and iv and "newEncryptMode = parseInt('1')" in page,
        "Unsupported administrator form.",
    )
    nonce = f"0_{macid[1]}_{int(time.time())}_{secrets.randbelow(10000)}"

    def wrap(h):
        aes = Cipher(
            algorithms.AES(h((old + key[1]).encode()).digest()[:16]),
            modes.CBC(bytes.fromhex(iv[1])),
        ).encryptor()
        pad = PKCS7(128).padder()
        plain = h((new + key[1]).encode()).hexdigest().encode()
        return base64.b64encode(
            aes.update(pad.update(plain) + pad.finalize()) + aes.finalize()
        ).decode()

    oldhash = hashlib.sha256((old + key[1]).encode()).hexdigest()
    return dict(
        nonce=nonce,
        oldPwd=hashlib.sha256((nonce + oldhash).encode()).hexdigest(),
        newPwd=wrap(hashlib.sha1),
        newPwd256=wrap(hashlib.sha256),
    )


def change_password(r, old, new):
    from router import Router, vault

    supported(r)
    p = password_form(r.request("/web", html=True), old, new)
    r.api(SYS + "set_name_password", p)
    try:
        vault(r.host, "")
        check = Router(r.host, r.https)
        try:
            check.login(new)
        finally:
            check.session.close()
    except Exception:
        raise RuntimeError(
            "Change accepted but verification failed. Disconnect and sign in with the new password."
        ) from None


def system_log_data(r):
    from advanced import transfer

    name = r.api(MI + "sys_log")["file"]
    require(isinstance(name, str) and ".." not in name and
            re.fullmatch(r"(?:[\w.-]+|\d{4}-\d\d-\d\d--\d\d:\d\d:\d\d\.tar)\.gz", name),
            "Unexpected log archive.")
    return transfer(r, MI + "c_download/" + name)


def system_log(r, path):
    data = system_log_data(r)
    with open(path, "xb") as f:
        f.write(data)


def power(r, action):
    supported(r)
    r.api(
        SYS
        + {
            "Restart": "reboot?client=web",
            "Shut down": "shutdown",
            "Factory reset": "reset?format=0",
        }[action]
    )


# RN02 location labels keyed by firmware index, not by shared POSIX rules.
_ZONE_NAMES = {
    "2.1": ("UTC-12", "International Date Line West"),
    "2.2": ("UTC-11", "Midway, Pago Pago"),
    "2.3": ("UTC-11", "Niue"),
    "2.4": ("UTC-10", "Adak"),
    "2.5": ("UTC-10", "Hawaii–Aleutian Standard Time"),
    "2.6": ("UTC-10", "Honolulu"),
    "2.7": ("UTC-10", "Rarotonga, Tahiti"),
    "2.8": ("UTC-9:30", "Marquesas Islands"),
    "2.9": ("UTC-9", "Anchorage, Juneau, Sitka"),
    "2.10": ("UTC-9", "Alaska"),
    "2.11": ("UTC-9", "Gambier Islands"),
    "2.12": ("UTC-8", "Los Angeles, Vancouver, Tijuana"),
    "2.13": ("UTC-8", "Pacific Time (US & Canada)"),
    "2.14": ("UTC-8", "Pitcairn Islands"),
    "2.15": ("UTC-7", "Denver, Boise, Edmonton"),
    "2.16": ("UTC-7", "Mountain Time (US & Canada)"),
    "2.17": ("UTC-7", "Chihuahua, Mazatlán"),
    "2.18": ("UTC-7", "Phoenix, Hermosillo"),
    "2.19": ("UTC-6", "Mexico City, Monterrey"),
    "2.20": ("UTC-6", "Belize, Costa Rica, Guatemala"),
    "2.21": ("UTC-6", "Chicago, Winnipeg"),
    "2.22": ("UTC-6", "Central Time (US & Canada)"),
    "2.23": ("UTC-6", "Easter Island"),
    "2.24": ("UTC-6", "Galápagos"),
    "2.25": ("UTC-5", "Cancún, Jamaica, Panama"),
    "2.26": ("UTC-5", "Bogotá, Lima, Rio Branco"),
    "2.27": ("UTC-5", "New York, Toronto, Detroit"),
    "2.28": ("UTC-5", "Eastern Time (US & Canada)"),
    "2.29": ("UTC-5", "Havana"),
    "2.30": ("UTC-4", "Puerto Rico, Santo Domingo"),
    "2.31": ("UTC-4", "Asunción"),
    "2.32": ("UTC-4", "Campo Grande, Caracas, La Paz"),
    "2.33": ("UTC-4", "Halifax, Bermuda"),
    "2.34": ("UTC-4", "Atlantic Time (Canada)"),
    "2.35": ("UTC-4", "Santiago"),
    "2.36": ("UTC-4", "Cuiabá"),
    "2.37": ("UTC-3:30", "St. John’s"),
    "2.38": ("UTC-3:30", "Newfoundland"),
    "2.39": ("UTC-3", "Buenos Aires, Maceió, Montevideo"),
    "2.40": ("UTC-3", "Greenland"),
    "2.41": ("UTC-3", "Nuuk"),
    "2.42": ("UTC-3", "Miquelon"),
    "2.43": ("UTC-3", "Brasília, São Paulo"),
    "2.44": ("UTC-2", "Fernando de Noronha, South Georgia"),
    "2.45": ("UTC-1", "Cape Verde"),
    "2.46": ("UTC-1", "Azores, Scoresbysund"),
    "2.47": ("UTC+0", "Dakar, Monrovia, Reykjavík"),
    "2.48": ("UTC+0", "Coordinated Universal Time"),
    "2.49": ("UTC+0", "Lisbon, Canary Islands"),
    "2.50": ("UTC+0", "London, Jersey, Isle of Man"),
    "2.51": ("UTC+1", "Abuja, Algiers, Tunis"),
    "2.52": ("UTC+1", "Lagos, Kinshasa"),
    "2.53": ("UTC+1", "Casablanca, Laayoune"),
    "2.54": ("UTC+1", "Berlin, Madrid, Paris, Rome"),
    "2.55": ("UTC+1", "Dublin"),
    "2.56": ("UTC+2", "Amman"),
    "2.57": ("UTC+2", "Beirut"),
    "2.58": ("UTC+2", "Harare, Gaborone"),
    "2.59": ("UTC+2", "Cairo, Tripoli, Kaliningrad"),
    "2.60": ("UTC+2", "Chișinău"),
    "2.61": ("UTC+2", "Damascus"),
    "2.62": ("UTC+2", "Athens, Bucharest, Helsinki, Kyiv"),
    "2.63": ("UTC+2", "Gaza, Hebron"),
    "2.64": ("UTC+2", "Jerusalem"),
    "2.65": ("UTC+2", "Johannesburg, Maseru"),
    "2.66": ("UTC+2", "Troll Station"),
    "2.67": ("UTC+3", "Addis Ababa, Nairobi"),
    "2.68": ("UTC+3", "Moscow, Simferopol"),
    "2.69": ("UTC+3", "Baghdad, Riyadh, Istanbul"),
    "2.70": ("UTC+3:30", "Tehran"),
    "2.71": ("UTC+4", "Dubai, Mauritius"),
    "2.72": ("UTC+4", "Tbilisi"),
    "2.73": ("UTC+4:30", "Kabul"),
    "2.74": ("UTC+5", "Karachi"),
    "2.75": ("UTC+5", "Tashkent, Yekaterinburg"),
    "2.76": ("UTC+5:30", "Colombo"),
    "2.77": ("UTC+5:30", "Mumbai, New Delhi, Kolkata"),
    "2.78": ("UTC+5:45", "Kathmandu"),
    "2.79": ("UTC+6", "Dhaka, Almaty, Omsk"),
    "2.80": ("UTC+6:30", "Yangon, Cocos Islands"),
    "2.81": ("UTC+7", "Bangkok, Hanoi, Ho Chi Minh City"),
    "2.82": ("UTC+7", "Jakarta, Pontianak"),
    "2.83": ("UTC+8", "Singapore, Kuala Lumpur"),
    "2.84": ("UTC+8", "Beijing, Hong Kong, Chongqing"),
    "2.85": ("UTC+8", "Shanghai, Taipei, Macau"),
    "2.86": ("UTC+8", "Makassar"),
    "2.87": ("UTC+8", "Manila"),
    "2.88": ("UTC+8", "Perth"),
    "2.89": ("UTC+8:45", "Eucla"),
    "2.90": ("UTC+9", "Dili, Yakutsk, Palau"),
    "2.91": ("UTC+9", "Jayapura"),
    "2.92": ("UTC+9", "Seoul, Pyongyang"),
    "2.93": ("UTC+9", "Tokyo, Osaka, Sapporo"),
    "2.94": ("UTC+9:30", "Adelaide, Broken Hill"),
    "2.95": ("UTC+9:30", "Darwin"),
    "2.96": ("UTC+10", "Brisbane, Lindeman"),
    "2.97": ("UTC+10", "Sydney, Melbourne, Hobart"),
    "2.98": ("UTC+10", "Vladivostok, Port Moresby"),
    "2.99": ("UTC+10", "Guam, Saipan"),
    "2.100": ("UTC+10:30", "Australian Far Eastern Time"),
    "2.101": ("UTC+11", "Lord Howe Island"),
    "2.102": ("UTC+11", "Magadan, Sakhalin"),
    "2.103": ("UTC+11", "Solomon Islands, New Caledonia"),
    "2.104": ("UTC+11:30", "Norfolk Island"),
    "2.105": ("UTC+12", "Funafuti, Nauru, Majuro"),
    "2.106": ("UTC+12", "Fiji"),
    "2.107": ("UTC+12", "Auckland, Wellington"),
    "2.108": ("UTC+12:45", "Chatham Islands"),
    "2.109": ("UTC+13", "Samoa"),
    "2.110": ("UTC+13", "Tongatapu, Fakaofo"),
    "2.111": ("UTC+14", "Kiritimati"),
}


def zone_label(index, offset=None):
    expected, place = _ZONE_NAMES.get(str(index), (None, ""))
    offset = offset or expected
    if not offset:
        return ""
    if expected != offset:
        place = f"Router option {index}"
    match = re.fullmatch(r"UTC([+-]?)(\d{1,2})(?::(\d\d))?", offset)
    if match:
        sign, hour, minute = match.groups()
        offset = f"UTC{sign or '+'}{int(hour):02d}:{minute or '00'}"
    return f"{place} ({offset})"


def current_zone(info):
    label = zone_label(info.get("index"))
    if label:
        return label
    if info.get("timezone") in ("UTC", "UTC0", "GMT0"):
        return "Coordinated Universal Time (UTC+00:00)"
    return "Time zone unavailable"


def zones(page):
    part = page.split("TIMEZONEMAP = [")[-1]
    choices = {}
    for idx, utc, value in re.findall(
        r'"index"\s*:\s*"([\d.]+)"\s*,\s*"name"\s*:\s*"\((UTC[^)]*)\)[^"]*"\s*,\s*"timezone"\s*:\s*"([^"]+)"',
        part,
    ):
        choices[zone_label(idx, utc)] = (idx, value)
    return choices


SPEED2 = "secondary link speed"
SCENES = "reboot schedules"
SMART = "xqsmarthome/request_smartcontroller"


def schedules(r):
    import json

    return r.api(
        SMART,
        dict(
            payload=json.dumps(
                dict(command="get_multiple_scene_setting", start_id=30010, end_id=30019)
            )
        ),
    )


def scene_payload(ident, command, clock, days, enabled, once_ms=None):
    import json

    require(
        command in ("scene_setting", "scene_update", "scene_delete"),
        "Unknown schedule operation.",
    )
    require(
        re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock),
        "Enter HH:MM in 24-hour time.",
    )
    require(
        (once_ms and once_ms > 0) or (days and all(i in range(7) for i in days)),
        "Choose at least one day.",
    )
    hour, minute = map(int, clock.split(":"))
    duration = ((8 * 60 - hour * 60 - minute) % 1440) * 60000
    timer = dict(
        enabled=bool(enabled),
        time=clock + ":00",
        repeat=ONCE if once_ms else ",".join(map(str, sorted(set(days)))),
        utc_time=once_ms or 0,
    )
    action = dict(
        delay=0,
        extra=dict(duration=duration),
        keyName="重启计划",
        name="MiWiFi 2.0",
        payload={},
        thirdParty="xmrouter",
        type="normal_reboot",
    )
    return dict(
        payload=json.dumps(
            dict(
                command=command,
                id=str(number(ident, 30010, 30019)),
                launch=dict(timer=timer),
                action_list=[action],
                name="重启计划",
            )
        )
    )


def join_mesh(r, addr):
    import time
    from urllib.parse import urlencode

    supported(r)
    addr = mac(addr)
    r.api(N + "add_mesh_node", dict(mac=addr, locate=""))
    for _ in range(60):
        time.sleep(3)
        status = int(
            r.api(N + "get_addnode_status?" + urlencode(dict(mac=addr)))["status"]
        )
        if status == 0:
            return
        if status == 4:
            raise RuntimeError("Router reported pairing failure.")
    raise RuntimeError("Pairing not confirmed. Check mesh status before retrying.")


def set_lan(r, host, mask):
    from router import address

    supported(r)
    ip = IPv4Address(address(host))
    net = subnet(dict(ip=host, mask=mask))
    require(
        net.prefixlen in (16, 24)
        and ip not in (net.network_address, net.broadcast_address),
        "Select a valid LAN host.",
    )
    require(
        net.prefixlen == 24 or not host.startswith("192.168."),
        "Use /24 for 192.168.x.x.",
    )
    for path in (N + "wan_info", WAN2):
        if path == WAN2 and not int(r.api(MULTI)["multiwan"]["enable"]):
            continue
        for item in r.api(path)["info"].get("ipv4", []):
            if item["ip"] != "0.0.0.0":
                require(not subnet(item).overlaps(net), "LAN overlaps a WAN subnet.")
    from urllib.parse import urlencode

    r.api(N + "set_lan_ip?" + urlencode(dict(ip=host, mask=mask)))
    return host


def check_channel(radio, channel, width):
    options = {
        str(i["c"]): [str(w) for w in i["b"]] for i in radio["available_channels"]
    }
    require(
        channel in options and (width == "0" or width in options[channel]),
        "This channel does not support the selected width. Choose Automatic or a compatible width.",
    )


FORCE = SYS + "get_access_force_https"
COUNTRIES = SYS + "country_code"
NFC = "nfc state"
DEFAULT_MACS = "factory addresses"
ONCE = "执行一次"


def factory_macs(page):
    values = {}
    for name, button in [("WAN1", "btnMacRecover"), ("WAN2", "wan2_btnMacRecover")]:
        match = re.search(
            r"#" + button + r""".{0,240}?mac:\s*'([0-9a-fA-F:]{17})'""", page, re.S
        )
        if match:
            values[name] = mac(match[1])
    return values


def nfc_state(page):
    if not re.search(r'"nfc"\s*:\s*"1"', page) or 'id="nfcSwitch"' not in page:
        return None
    m = re.search(
        r"""if\(\s*'(true|false)'\s*==\s*'true'\s*\)\s*\{\s*\$\('#nfcSwitch'\)""", page
    )
    if not m:
        raise RuntimeError("NFC state unavailable.")
    return int(m[1] == "true")


def clone_payload(data, wan, value):
    from settings import WAN

    require(wan in ("WAN1", "WAN2"), "Invalid interface.")
    addr = mac(value)
    for key in (WAN, WAN2):
        existing = data.get(key, {}).get("info", {}).get("mac", "")
        require(
            addr != existing.upper(), "Address is already in use by a WAN interface."
        )
    return dict(mac=addr, **({"wan_name": "WAN2"} if wan == "WAN2" else {}))


def region_options(reply):
    import pycountry

    choices = {}
    for item in reply["list"]:
        code = item["code"]
        if re.fullmatch("[A-Z]{2}", code):
            country = pycountry.countries.get(alpha_2=code)
            choices[(country.name + "  ·  " if country else "") + code] = code
    return dict(sorted(choices.items()))


def region_enabled(r):
    # The China build ships the handler but comments out its initializer.
    try:
        page = r.request(r.prefix + "/web/setting/wifi", html=True)
    except RuntimeError:
        return False
    page = re.sub(r"<!--.*?-->|/\*.*?\*/", "", page, flags=re.S)
    return bool(
        re.search(r"""<select\b[^>]*\bid=["']countrycode["']""", page)
        and re.search(r"""(?m)^\s*\$\.pub\(\s*["']countrycode["']\s*\)""", page)
    )


def set_region(r, code):
    supported(r)
    reply = r.api(COUNTRIES)
    require(
        code in region_options(reply).values() and code != reply["current"],
        "Choose another supported region.",
    )
    require(
        region_enabled(r),
        "Wireless region is read-only on this firmware. No change sent.",
    )
    r.api(SYS + "set_country_code", dict(country=code))


def set_https(r, value):
    require(r.https, "Connect over verified HTTPS first.")
    supported(r)
    require(value in (0, 1), "Invalid HTTPS mode.")
    r.api(SYS + "set_access_force_https", dict(on=value))
    try:
        return int(r.api(FORCE)["on"]) == value
    except RuntimeError:
        return False


def upload_diagnostics(r):
    supported(r)
    r.api(SYS + "upload_log")


def next_restart(clock, router_now, epoch):
    from datetime import timedelta

    target = router_now.replace(
        hour=int(clock[:2]), minute=int(clock[3:]), second=0, microsecond=0
    )
    if target <= router_now:
        target += timedelta(days=1)
    return int(epoch + (target - router_now).total_seconds()) * 1000


def dual_configuration(state):
    # Active uplink and computed weights are operational telemetry.
    enabled = int(state["enable"])
    if not enabled:
        return (0,)
    cfg = state["policy"]
    ports = tuple(sorted((x["name"], str(x["port"])) for x in state["port_map"]))
    speeds = tuple(str(cfg.get("bandwidth_wan" + i) or "0") for i in ("1", "2"))
    return enabled, int(cfg["mode"]), ports, speeds


DIAG = "xqnetdetect/nettb2"
ERRORS = {
    0: "Online",
    1: "Cable disconnected",
    2: "DHCP server did not respond",
    3: "PPPoE server did not respond",
    4: "Upstream subnet overlaps LAN",
    5: "Gateway unreachable",
    6: "DNS server did not respond",
    7: "Custom DNS server did not respond",
    10: "Internet access error",
    19: "Internet access error",
}


def diagnose(r):
    result = {}
    for x in r.api(DIAG)["info"]:
        name = {
            "wan": "WAN1",
            "wan_2": "WAN2",
            "wan6": "WAN1 IPv6",
            "wan6_2": "WAN2 IPv6",
        }.get(x["name"])
        if name:
            code = int(x.get("error", -1))
            result[name] = (
                "Disabled"
                if int(x.get("disabled", 1))
                else ERRORS.get(code, f"Diagnostic code {code}")
            )
    return result


GOOGLE_DNS = ("8.8.8.8", "8.8.4.4")
WAN_PATHS = {"WAN1": WAN, "WAN2": WAN2}


def google_dhcp(details):
    return (
        str(details.get("wanType", "")).lower() == "dhcp"
        and str(details.get("peerdns")) == "0"
        and details.get("dns") == list(GOOGLE_DNS)
    )


def wan_details(r, path):
    details = r.api(path)["info"]["details"]
    require(isinstance(details, dict), "Missing IPv4 configuration.")
    return details


def google_targets(r, state, both=False):
    """Capture only the DHCP settings eligible for repair before a policy write."""
    targets = []
    for name, path in WAN_PATHS.items():
        if name == "WAN2" and not int(state["enable"]):
            if both:
                targets.append(name)
            continue
        details = wan_details(r, path)
        if both:
            require(
                str(details.get("wanType") or "").lower() in ("", "dhcp"),
                name + " uses a different protocol. Review WAN settings first.",
            )
        if both or google_dhcp(details):
            targets.append(name)
    return tuple(targets)


def verify_google(r, plan, targets):
    """Wait for network reload, then repair lost settings once per interface."""
    from time import sleep
    from advanced import wan_payload

    if not targets:
        return False

    def read():
        require(
            dual_matches(r.api(MULTI), plan),
            "Routing policy changed. Refresh Multi-WAN.",
        )
        return {name: wan_details(r, WAN_PATHS[name]) for name in targets}

    def settled():
        # Do not trust the first response after a mode change. It can be cached.
        latest = None
        consecutive = 0
        for delay in (2, 3, 4, 6):
            sleep(delay)
            try:
                latest = read()
            except (RuntimeError, KeyError, TypeError):
                latest = None
                consecutive = 0
                continue
            consecutive = (
                consecutive + 1 if all(google_dhcp(d) for d in latest.values()) else 0
            )
            if consecutive >= 2:
                return latest
        require(latest is not None, "Could not read both WAN configurations.")
        return latest

    repaired = set()
    try:
        current = settled()
        for _ in range(2 * len(targets) + 1):
            missing = [name for name in targets if not google_dhcp(current[name])]
            if not missing:
                return bool(repaired)
            # Prefer repairing the standby link first. Never replay a lost write.
            policy = r.api(MULTI)["multiwan"]["policy"]
            active = {"wan": "WAN1", "wan_2": "WAN2"}.get(
                str(policy.get("currwan", "")).lower()
            )
            name = next((n for n in missing if n != active), missing[0])
            require(
                name not in repaired,
                name + " did not retain DHCP and manual Google DNS.",
            )
            supported(r)
            payload = wan_payload(
                "DHCP",
                dict(dns1=GOOGLE_DNS[0], dns2=GOOGLE_DNS[1]),
                r.api(DHCP)["info"]["lanIp"][0],
            )
            if name == "WAN2":
                payload.update(wan_name="WAN2", wanMode="2.5G")
            current = read()
            if google_dhcp(current[name]):
                continue
            require(
                str(current[name].get("wanType") or "").lower() in ("", "dhcp"),
                name + " now reports another protocol. Review it manually.",
            )
            repaired.add(name)
            try:
                r.api(N + "set_wan", payload)
            except RuntimeError:
                pass
            current = settled()
        raise RuntimeError("WAN settings did not stabilize.")
    except (RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
        detail = (
            str(exc)
            if isinstance(exc, (RuntimeError, ValueError))
            else "Incomplete router response."
        )
        raise RuntimeError(
            "WAN verification incomplete. Check DHCP and Google DNS before retrying. "
            + detail
        ) from None


def save_dual(r, p, previous, *, both=False, captured=None):
    from time import sleep

    live = r.api(MULTI)
    if dual_matches(live, p):
        if both and p["enable"]:
            supported(r)
            return verify_google(r, p, google_targets(r, live["multiwan"], True))
        return False
    try:
        supported(r)
        state = live["multiwan"]
        same_ports = bool(
            int(state["enable"])
            and p["enable"]
            and all(
                p[f"port_map[{i}][port]"]
                == dict(dual_configuration(state)[2])[f"WAN{i + 1}"]
                for i in range(2)
            )
        )
        if int(state["enable"]) and p["enable"] and not same_ports:
            require(
                int(state["policy"]["mode"]) == p["policy[mode]"],
                "Change the WAN2 port separately before switching priority.",
            )
        if same_ports or not p["enable"]:
            mode = p["policy[mode]"] if p["enable"] else 1
            targets = ["WAN" + str(mode)] if mode else ["WAN1", "WAN2"]
            report = diagnose(r)
            for name in targets:
                status = report.get(name, "Unknown health")
                require(
                    status == "Online", f"{name}: {status}. Check the connection first."
                )
        targets = ()
        if p["enable"]:
            targets = google_targets(r, state, both) if captured is None else captured
        preflight(r, MULTI, SET_PS, p, previous)
        require(
            dual_configuration(r.api(MULTI)["multiwan"]) == dual_configuration(state),
            "WAN configuration changed. Refresh first.",
        )
    except (RuntimeError, ValueError) as e:
        raise RuntimeError("No changes sent. " + str(e)) from None
    except (KeyError, TypeError, AttributeError):
        raise RuntimeError(
            "No changes sent. Incomplete dual-WAN status. Refresh first."
        ) from None
    # Xiaomi's policy-only request avoids reassigning physical ports.
    payload = {
        k: v for k, v in p.items() if not (same_ports and k.startswith("port_map["))
    }
    reason = "The router did not confirm the requested configuration."
    try:
        r.api(SET_PS, payload)
    except (RuntimeError, ValueError) as e:
        reason = str(e)
    # A network reload can lose the response. Only retry reads.
    for delay in (0 if same_ports else 5, 2, 4, 6):
        sleep(delay)
        try:
            matches = dual_matches(r.api(MULTI), p)
        except (RuntimeError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if matches:
            verify_google(r, p, targets)
            return True
    raise RuntimeError(
        reason
        + " Save unconfirmed. No retry sent. Reconnect and refresh before making another change."
    )


SMART = MI + "smartvpn_info"


def device_permission(reply, address, client):
    address = mac(address)
    require(address != mac(client), "Cannot change internet access for this computer.")
    x = next((x for x in reply["list"] if x["mac"].upper() == address), None)
    require(
        x and not int(x.get("pctlv2", 0)) and not int(x.get("isap", 0)),
        "Select a client outside family protection.",
    )
    allowed = int(x["authority"]["wan"])
    require(allowed in (0, 1), "Unavailable permission.")
    return allowed


def single_wan(r):
    require(int(r.api(MULTI)["multiwan"]["enable"]) == 0, "Disable dual WAN first.")


def work_mode(r):
    page = r.request(r.prefix + "/web/setting/wan", html=True)
    found = re.search(r'<input\b(?=[^>]*id="currentnetmode")[^>]*value="([012])"', page)
    require(found, "Operating mode unavailable.")
    return int(found[1])


def nearby_networks(r):
    from network_setup import networks

    single_wan(r)
    require(work_mode(r) == 0, "Return to router mode before setting up a repeater.")
    return networks(r.api(N + "wifi_list"))


def change_mode(
    r, old, new, ssid, password, network=None, local=None, open_network=False
):
    supported(r)
    require(work_mode(r) == old, "Operating mode changed. Refresh first.")
    if old in (1, 2) and new == 0:
        return r.api(N + ("disable_ap" if old == 1 else "disable_lan_ap"))
    require(old == 0 and new in (1, 2), "Return to router mode first.")
    from network_setup import wifi_payload

    payload = wifi_payload(ssid, password, network, local, open_network)
    single_wan(r)
    if new == 2:
        require(
            not network and not local and not open_network,
            "Check wired access point settings.",
        )
        require(
            int(r.api(N + "wan_link")["link"]) == 1,
            "Connect the Ethernet uplink first.",
        )
    return r.api(N + ("set_wifi_ap" if new == 1 else "set_lan_ap"), payload)
