"""Interpret existing router snapshots without network calls."""

from ipaddress import IPv4Address, IPv4Network
import settings as s
import management as mg
from dns_benchmark import active_wan


def obj(value):
    return value if isinstance(value, dict) else {}


def findings(data):
    data = obj(data)
    results = []
    networks = {}

    def note(level, title, text):
        results.append((level, title, text))

    dhcp = obj(obj(data.get(s.DHCP)).get("info"))
    if str(dhcp.get("ignore")) == "1":
        note(
            "Check",
            "DHCP disabled",
            "Confirm another DHCP server supplies addresses to clients.",
        )
    lan = dhcp.get("lanIp")
    if isinstance(lan, list) and lan:
        try:
            addr = IPv4Address(obj(lan[0]).get("ip"))
            net = networks["LAN"] = IPv4Network(
                (str(addr), str(obj(lan[0]).get("mask"))), False
            )
            if str(dhcp.get("ignore")) == "0":
                if dhcp.get("startip"):
                    start, end = (
                        IPv4Address(dhcp["startip"]),
                        IPv4Address(dhcp.get("endip")),
                    )
                elif "start" in dhcp and "limit" in dhcp:
                    start = net.network_address + int(dhcp["start"])
                    end = start + int(dhcp["limit"]) - 1
                else:
                    start = end = None
                if start is not None and (
                    not net.network_address < start <= end < net.broadcast_address
                    or start <= addr <= end
                ):
                    note(
                        "Warning",
                        "DHCP pool conflict",
                        "Use a pool inside the LAN subnet that excludes the router address.",
                    )
        except (TypeError, ValueError):
            note(
                "Check",
                "LAN addressing",
                "Review the LAN address, mask and DHCP pool. The reported values could not be verified.",
            )
    multi = obj(obj(data.get(mg.MULTI)).get("multiwan"))
    dual = str(multi.get("enable")) == "1"
    policy = obj(multi.get("policy"))
    active = active_wan(policy)
    if (
        dual
        and str(policy.get("mode")) in ("1", "2")
        and active
        and active != "WAN" + str(policy["mode"])
    ):
        note(
            "Check",
            "Backup WAN is active",
            f"{active} is carrying traffic according to the router. Check the preferred uplink and its modem.",
        )
    for name, path in [("WAN1", s.WAN), ("WAN2", mg.WAN2)]:
        if name == "WAN2" and not dual:
            continue
        if not data.get(path):
            note(
                "Check",
                name + " unavailable",
                "Refresh Internet settings to check this uplink. Missing data does not confirm an outage.",
            )
            continue
        row = s.wan_summary(data[path])
        if row["Link"] == "Disconnected":
            note(
                "Warning",
                name + " disconnected",
                "Check the modem and Ethernet cable, then run the uplink test.",
            )
            continue
        ip = row["IPv4 address"].split(",")[0]
        if ip in ("—", "0.0.0.0"):
            note(
                "Check",
                name + " IPv4 missing",
                "Check the WAN address and connection type if IPv4 service is expected.",
            )
        elif row["Link"] == "Connected":
            note(
                "OK",
                name + " link up",
                "The router reports a link and IPv4 address. Run the uplink test to verify internet access.",
            )
        if row["DNS"] in ("—", "0.0.0.0"):
            note(
                "Check",
                name + " DNS not reported",
                "Review automatic or manual DNS and test resolution before changing servers.",
            )
        try:
            if ip == "0.0.0.0":
                continue
            net = IPv4Network((ip, row["Subnet mask"]), False)
            for label, other in networks.items():
                if net.overlaps(other):
                    note(
                        "Warning",
                        label + " and " + name + " overlap",
                        "Review subnet masks and use distinct LAN and modem subnets to avoid ambiguous routes.",
                    )
            networks[name] = net
        except ValueError:
            pass
    radios = obj(data.get(s.WIFI)).get("info")
    if isinstance(radios, list):
        for index, row in enumerate(radios, 1):
            label = "Wi-Fi radio " + str(index)
            if str(obj(row).get("status")) == "0":
                note(
                    "Check",
                    label + " disabled",
                    "Check Wireless settings if you expect this band to be available.",
                )
            elif (
                str(obj(row).get("encryption")).lower() in ("open", "none")
                and obj(row).get("encryption") is not None
            ):
                note(
                    "Warning",
                    label + " is open",
                    "Check whether this network should use WPA2 or WPA3 protection.",
                )
    return sorted(results, key=lambda item: ("Warning", "Check", "OK").index(item[0]))
