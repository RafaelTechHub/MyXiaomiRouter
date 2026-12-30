"""Read mwan3 interface telemetry only when present in existing status replies."""
from ipaddress import IPv4Address
import math

import management as mg
import settings as s


def _number(value, limit):
    return (type(value) in (float, int) and 0 <= value <= limit and math.isfinite(value))


def _target(row, now):
    if not isinstance(row, dict) or row.get("status") != "online":
        return
    age = row.get("age")
    targets = row.get("track_ip")
    if not (_number(age, 60) and row.get("running") in (True, 1) and isinstance(targets, list)):
        return
    partial = None
    for item in targets:
        if not isinstance(item, dict) or item.get("status") != "up":
            continue
        try:
            ip = IPv4Address(str(item.get("ip")))
        except ValueError:
            continue
        if not ip.is_global or ip.is_multicast:
            continue
        loss, latency = item.get("packetloss"), item.get("latency")
        if not (_number(loss, 100) and loss < 100 and _number(latency, 60000) and latency > 0):
            continue
        jitter = item.get("jitter")
        reading = dict(loss=loss, latency=latency, jitter=None, stamp=int(now-age))
        if _number(jitter, 60000):
            return dict(reading, jitter=jitter)
        if partial is None:
            partial = reading
    return partial


def detect(data, now):
    """Match explicit WAN names only. Never use generic counters or LAN/Wi-Fi stats."""
    result = {}
    for path in (s.STATUS, mg.MULTI, s.WAN, mg.WAN2):
        reply = data.get(path)
        if not isinstance(reply, dict):
            continue
        for block in (reply, reply.get("info"), reply.get("multiwan")):
            if not isinstance(block, dict):
                continue
            for root in (block, block.get("mwan3")):
                if not isinstance(root, dict) or not isinstance(root.get("interfaces"), dict):
                    continue
                for key, wan in (("wan", "WAN1"), ("wan_2", "WAN2")):
                    reading = _target(root["interfaces"].get(key), now)
                    if reading and (wan not in result or result[wan]["jitter"] is None):
                        result[wan] = reading
    return result
