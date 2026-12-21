"""Local address book and capability selection. No session or password storage."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import advanced as a
import management as m
import settings as s
from router import address


def location():
    return (
        Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
        / "MyXiaomiRouter"
        / "routers.json"
    )


def profile(name, https):
    if (
        not isinstance(name, str)
        or not name.strip()
        or not name.isprintable()
        or len(name) > 32
        or type(https) is not bool
    ):
        raise ValueError("Use a printable router name of 1–32 characters.")
    return {"name": name.strip(), "https": https}


def read():
    try:
        data = json.loads(location().read_text(encoding="utf-8"))
        return {address(ip): profile(**item) for ip, item in data.items()}
    except FileNotFoundError:
        return {}
    except (OSError, TypeError, AttributeError, ValueError):
        raise ValueError(
            "Cannot load routers.json. Check the file before saving profiles."
        ) from None


def update(host, item):
    host = address(host)
    data = read()
    if item is None:
        data.pop(host, None)
    else:
        data[host] = profile(**item)
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(json.dumps(data, indent=2).encode())
        except OSError:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return data


def menu(data):
    pages = {"Overview"}
    for page, key, field, kind in [
        ("Devices", s.DEV, "list", list),
        ("Wireless", s.WIFI, "info", list),
        ("Internet", s.WAN, "info", dict),
        ("DHCP", s.DHCP, "info", dict),
        ("Reservations", s.BIND, "list", list),
    ]:
        if isinstance(data.get(key), dict) and isinstance(data[key].get(field), kind):
            pages.add(page)
    if not s.validated(data):
        return pages
    pages.update(("Management", "System", "Maintenance", "Firmware", "Cloud updates"))
    for page, keys in {
        "WAN settings": [s.WAN],
        "Wi-Fi radios": [s.WIFI],
        "VPN": [a.VPN],
        "QoS": [a.QOS],
        "Port forwarding": [a.PORT, a.RANGE],
        "DMZ": [m.DMZ],
        "Dynamic DNS": [m.DDNS],
        "Ethernet ports": [m.PORTS],
        "Services": [s.SWITCHES["UPnP port mapping"][0]],
        "DNS benchmark": [s.WAN, m.MULTI],
    }.items():
        if all(key in data for key in keys):
            pages.add(page)
    if m.FILTER in data or m.WEB in data:
        pages.add("Access control")
    if any(v[0] in data for k, v in s.SWITCHES.items() if k != "UPnP port mapping"):
        pages.add("Wi-Fi features")
    multi = data.get(m.MULTI, {}).get("multiwan", {})
    if multi and m.PORTS in data:
        pages.add("Multi-WAN")
        if str(multi.get("enable")) == "1" and m.WAN2 in data:
            pages.add("WAN2 settings")
            if s.WAN in data:
                pages.add("Failover test")
                if (
                    m.RULES in data
                    and str((multi.get("policy") or {}).get("mode")) == "0"
                ):
                    pages.add("Adaptive balancing")
    return pages
