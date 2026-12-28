"""Ask local UPnP gateways to identify themselves without following advertised URLs."""

import re
import socket
import time

from router import address


GROUP = ("239.255.255.250", 1900)
TARGET = "urn:schemas-upnp-org:device:InternetGatewayDevice:"
REQUEST = (
    "M-SEARCH * HTTP/1.1\r\n"
    "HOST: 239.255.255.250:1900\r\n"
    'MAN: "ssdp:discover"\r\n'
    "MX: 1\r\n"
    f"ST: {TARGET}1\r\n\r\n"
).encode("ascii")


def _candidate(packet, sender):
    try:
        host = address(sender)
    except ValueError:
        return None
    headers = packet.partition(b"\r\n\r\n")[0].decode("latin-1").splitlines()
    if not headers or not re.fullmatch(r"HTTP/1\.[01] 200(?: .*)?", headers[0]):
        return None
    fields = {}
    for line in headers[1:]:
        if not line:
            break
        key, sep, value = line.partition(":")
        if sep:
            fields[key.lower()] = value.strip().lower()
    if fields.get("st") not in (TARGET.lower() + "1", TARGET.lower() + "2"):
        return None
    # Neither display untrusted header content nor connect to LOCATION.
    hint = " ".join(fields.get(k, "") for k in ("server", "usn", "location"))
    return host, any(word in hint for word in ("xiaomi", "redmi", "miwifi", "mi-router"))


def find_routers():
    """Return (sender IPv4, display label) candidates. Discovery cannot prove identity."""
    found = {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            sock.settimeout(1)
            sock.sendto(REQUEST, GROUP)
            deadline = time.monotonic() + 1.5
            for _ in range(128):
                remaining = deadline - time.monotonic()
                if remaining <= 0 or len(found) >= 32:
                    break
                sock.settimeout(remaining)
                try:
                    packet, (sender, _) = sock.recvfrom(4096)
                except socket.timeout:
                    break
                result = _candidate(packet, sender)
                if result:
                    host, hinted = result
                    found[host] = hinted or found.get(host, False)
    except OSError:
        raise ValueError(
            "Router discovery is unavailable. Check the LAN connection or enter the address manually."
        ) from None
    return [
        (host, "Possible Xiaomi router" if found[host] else "UPnP gateway")
        for host in sorted(found, key=lambda h: (not found[h], socket.inet_aton(h)))
    ]
