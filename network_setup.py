"""RN02 topology and repeater setup data from the authenticated local UI."""

from html import unescape

from settings import require


def topology(reply, host):
    graph = reply.get("graph") or {}
    if str(reply.get("show", 1)) == "0" or not graph:
        return []
    nodes = []

    def visit(item, parent, depth):
        require(
            isinstance(item, dict) and depth < 32 and len(nodes) < 512,
            "Unexpected mesh layout.",
        )
        kind = item.get("link_type", "unknown")
        signal = item.get("signal")
        link = (
            "Main router"
            if parent is None
            else {"wired": "Ethernet", "wireless": "Wi-Fi"}.get(kind, "Unknown link")
        )
        try:
            n = int(signal)
            if parent is not None and kind != "wired":
                if n < 0:
                    link = f"Wi-Fi {n} dBm"
                elif kind == "wireless" and n in (0, 1, 2):
                    link += " · " + ("Weak", "Fair", "Strong")[n]
        except (ValueError, TypeError):
            pass
        idx = len(nodes)
        nodes.append(
            {
                "parent": parent,
                "depth": depth,
                "name": unescape(
                    str(
                        item.get("locale")
                        or item.get("hardware")
                        or ("Main router" if not idx else "Mesh node")
                    )
                ),
                "hardware": str(item.get("hardware") or "—"),
                "ip": str(item.get("ip") or (host if not idx else "")),
                "clients": item.get("onlines"),
                "link": link,
            }
        )
        for child in item.get("leafs") or []:
            visit(child, idx, depth + 1)

    visit(graph, None, 0)
    return nodes


def networks(reply):
    rows = []
    for x in reply["list"]:
        if (
            not isinstance(x, dict)
            or not isinstance(x.get("ssid"), str)
            or not x["ssid"]
        ):
            continue
        row = {
            k: x[k]
            for k in ("encryption", "enctype", "channel", "bandwidth", "band")
            if isinstance(x.get(k), (str, int))
        }
        if not row.get("encryption"):
            continue
        try:
            signal = int(x.get("signal", -1))
        except (TypeError, ValueError):
            signal = -1
        rows.append(dict(row, ssid=unescape(x["ssid"]), signal=signal))
    return sorted(rows, key=lambda x: -x["signal"])


def wifi_payload(ssid, password, network=None, local=None, open_network=False):
    require(
        0 < len(ssid.encode()) <= 32 and ssid.strip() and ssid.isprintable(),
        "Enter a Wi-Fi name of 1–32 bytes.",
    )
    data = {"ssid": ssid, "password": password}
    if network is not None:
        require(network["ssid"] == ssid, "Select the upstream network again.")
        data.update(
            {
                k: network[k]
                for k in ("encryption", "enctype", "channel", "bandwidth", "band")
                if k in network
            }
        )
        open_network = network["encryption"] == "NONE"
    if open_network:
        require(not password, "Clear the password for an open network.")
        data["encryption"] = "NONE"
    elif data.get("encryption") == "WEP":
        require(
            len(password) in (5, 13)
            or (
                len(password) in (10, 26)
                and all(c in "0123456789abcdefABCDEF" for c in password)
            ),
            "Check the WEP key length and format.",
        )
    else:
        require(8 <= len(password.encode()) <= 63, "Enter an 8–63 byte Wi-Fi password.")
    if local:
        name, security, key = local
        require(
            name.strip() and name.isprintable() and len(name.encode()) <= 32,
            "Enter a repeater name of 1–32 bytes.",
        )
        require(security in ("psk2", "mixed-psk", "none"), "Invalid repeater security.")
        data.update(nssid=name, nencryption=security)
        if security != "none":
            require(
                8 <= len(key.encode()) <= 63, "Enter an 8–63 byte repeater password."
            )
            data["npassword"] = key
    return data
