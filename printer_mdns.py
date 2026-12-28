"""Read printer advertisements on the interface used for the selected router."""
import socket
import time
import unicodedata

import dns.exception
import dns.message
import dns.name

from printers import address

SERVICES = ("_ipp", "_ipps", "_printer", "_pdl-datastream")
TYPES = {dns.name.from_text(service + "._tcp.local."): service for service in SERVICES}


def advertised(packet):
    message = dns.message.from_wire(packet)
    if not message.flags & 0x8000:
        return
    for rr in message.answer:
        service = TYPES.get(rr.name)
        if not service or rr.rdtype != 12 or not rr.ttl:
            continue
        for record in rr:
            labels = record.target.labels
            if dns.name.Name(labels[1:]) != rr.name:
                continue
            raw = labels[0].decode("utf-8", "replace")
            name = " ".join("".join(c for c in raw if not unicodedata.category(c).startswith("C")).split())
            if name:
                yield name, service


def discover(host):
    found = {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((address(host), 5353))
            local = route.getsockname()[0]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((local, 0))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
            for _ in range(2):
                for name in TYPES:
                    query = dns.message.make_query(name, "PTR")
                    query.flags = 0
                    sock.sendto(query.to_wire(), ("224.0.0.251", 5353))
                end = time.monotonic() + 0.7
                while time.monotonic() < end and len(found) < 64:
                    sock.settimeout(max(0.001, end - time.monotonic()))
                    try:
                        packet, (source, port) = sock.recvfrom(16384)
                    except socket.timeout:
                        break
                    if port != 5353 or source == host:
                        continue
                    try:
                        address(source)
                        for label, protocol in advertised(packet):
                            item = found.setdefault(source, {"name": label, "services": set()})
                            item["services"].add(protocol)
                    except (dns.exception.DNSException, ValueError, IndexError):
                        continue
    except (OSError, ValueError, TypeError):
        pass
    return found


def nodes(devices, found):
    """Keep discovery-only nodes out of router controls and preserve saved aliases."""
    pending = dict(found)
    for device in devices:
        if not isinstance(device, dict) or str(device.get("online")) != "1":
            continue
        match = None
        for entry in device.get("ip") or []:
            if isinstance(entry, dict) and isinstance(entry.get("ip"), str) and entry["ip"] in pending:
                if not pending[entry["ip"]].get("missing"):
                    match = pending.pop(entry["ip"])
        yield dict(device, _printer=match) if match else device
    for ip, info in pending.items():
        if info.get("missing"):
            continue
        yield {"name": info["name"], "online": 1, "ip": [{"ip": ip}], "_printer": info}
