"""Local address book and capability selection. No session or password storage."""

import json
import re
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

# Nicknames never enter a router configuration payload.
import re
import threading

_names_lock = threading.Lock()


def device_key(mac):
    key = str(mac).strip().upper().replace("-", ":")
    if re.fullmatch(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}", key) and key not in (
        "00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"
    ):
        return key
    return ""


def _names(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not all(
            isinstance(group, dict) and all(isinstance(v, str) for v in group.values())
            for group in data.values()
        ):
            raise ValueError
        return data
    except FileNotFoundError:
        return {}


def device_names(host):
    try:
        return _names(location().with_name("device-names.json")).get(host, {})
    except (OSError, ValueError):
        return {}


def name_device(host, mac, name):
    key = device_key(mac)
    host = address(host)
    name = name.strip()
    if not key or len(name) > 48 or (name and not name.isprintable()):
        raise ValueError("Use a valid device MAC and up to 48 printable characters.")
    _save_label(host, key, name, "device-names.json")


def wan_formatter(host):
    """Snapshot display labels once per render. Never decode labels into API values."""
    names = {key: wan_label(host, key) for key in ("WAN1", "WAN2")}
    def display(value, limit=None):
        if not isinstance(value, str) or "WAN" not in value:
            return value
        def replace(match):
            key = match.group()
            label = names[key]
            if limit and len(label) > limit:
                return label[:limit-1] + "…"
            return label
        return re.sub(r"\bWAN[12]\b", replace, value)
    return display


def wan_label(host, port):
    try:
        name = _names(location().with_name("wan-names.json")).get(host, {}).get(port)
    except (OSError, ValueError):
        name = None
    return f"{port} · {name}" if name else port


def name_wan(host, port, name):
    name = name.strip()
    if port not in ("WAN1", "WAN2") or len(name) > 24 or (name and not name.isprintable()):
        raise ValueError("Use up to 24 printable characters for a WAN name.")
    _save_label(address(host), port, name, "wan-names.json")


def _save_label(host, key, name, filename):
    path = location().with_name(filename)
    with _names_lock:
        try:
            data = _names(path)
            group = data.setdefault(host, {})
            if name:
                group[key] = name
            else:
                group.pop(key, None)
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                try:
                    tmp.write(json.dumps(data).encode())
                    tmp.close()
                    os.replace(tmp.name, path)
                finally:
                    tmp.close()
                    Path(tmp.name).unlink(missing_ok=True)
        except (OSError, ValueError):
            raise ValueError(f"Cannot save names. Check {filename} and folder permissions.") from None
