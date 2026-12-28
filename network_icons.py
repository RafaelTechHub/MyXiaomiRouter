"""Original 32-unit line icons. Export matching Android assets with python network_icons.py."""
import base64
import math
import re
import struct
import zlib
from functools import lru_cache

# Polylines with rounded caps. Names suggest an illustration, never a routing decision.
ART = {
    "router": "5,18 27,18 28,19 28,25 27,26 5,26 4,25 4,19 5,18;7,17 7,7;25,17 25,7;8,22 9,22;13,22 14,22;23,22 24,22;11,9 13,7 16,6 19,7 21,9;14,12 16,11 18,12;16,15 16,15",
    "phone": "11,3 21,3 23,5 23,27 21,29 11,29 9,27 9,5 11,3;14,6 18,6;15,25 17,25",
    "tablet": "7,7 25,7 27,9 27,23 25,25 7,25 5,23 5,9 7,7;23,15 23,17",
    "computer": "5,6 27,6 28,7 28,21 27,22 5,22 4,21 4,7 5,6;16,22 16,27;10,27 22,27;5,18 27,18",
    "laptop": "6,21 6,8 7,7 25,7 26,8 26,21;3,21 29,21 26,25 6,25 3,21;14,22 18,22",
    "tv": "4,8 28,8 29,9 29,22 28,23 4,23 3,22 3,9 4,8;10,23 7,27;22,23 25,27;14,12 20,15 14,19 14,12",
    "camera": "5,10 20,10 21,11 21,22 20,23 5,23 4,22 4,11 5,10;21,14 28,10 28,23 21,19;8,14 10,14",
    "printer": "9,11 9,5 23,5 23,11;8,22 4,22 4,12 5,11 27,11 28,12 28,22 24,22;9,18 23,18 23,27 9,27 9,18;22,14 24,14;13,22 19,22",
    "storage": "7,5 25,5 26,6 26,26 25,27 7,27 6,26 6,6 7,5;6,16 26,16;10,10 11,10;10,21 11,21;18,10 22,10;18,21 22,21",
    "home": "3,15 16,4 29,15;7,13 7,26 25,26 25,13;13,26 13,18 19,18 19,26",
    "console": "9,9 23,9 26,12 29,23 27,25 24,24 20,20 12,20 8,24 5,25 3,23 6,12 9,9;9,15 14,15;11.5,12.5 11.5,17.5;20,16 20,16;23,13 23,13",
    "wifi": "3,12 7,9 11,7 16,6 21,7 25,9 29,12;7,17 11,14 16,13 21,14 25,17;11,22 14,20 18,20 21,22;16,26 16,26",
    "ethernet": "5,6 27,6 27,22 21,22 21,26 11,26 11,22 5,22 5,6;10,10 10,15;14,10 14,15;18,10 18,15;22,10 22,15",
    "device": "16,3 27,9 27,23 16,29 5,23 5,9 16,3;5,9 16,15 27,9;16,15 16,29",
}
RULES = {
    "tablet": "ipad|tablet|galaxy tab",
    "phone": "iphone|phone|android|pixel|galaxy|redmi|poco|moto g",
    "laptop": "laptop|macbook|notebook|thinkpad|chromebook",
    "tv": r"\btv|smarttv|chromecast|roku|firestick|bravia|appletv|television",
    "camera": r"camera|webcam|cctv|doorbell|\bcam\b",
    "printer": "printer|epson|laserjet|deskjet|brother",
    "console": r"playstation|xbox|nintendo|\bps[345]\b",
    "storage": r"\bnas\b|synology|qnap|server",
    "router": "router|mesh|repeater|access point",
    "home": "alexa|echo dot|bulb|thermostat|smartplug|sensor|vacuum",
    "computer": r"desktop|windows|imac|workstation|\bpc\b",
}


def kind(name, link):
    for icon, pattern in RULES.items():
        if re.search(pattern, name, re.I):
            return icon
    return {1: "ethernet", 2: "wifi", 3: "wifi"}.get(link, "device")


def svg(icon):
    lines = "".join(f'<polyline points="{s}"/>' for s in ART[icon].split(";"))
    return ('<svg class="node-icon" aria-hidden="true" viewBox="0 0 32 32" fill="none" '
            'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
            'stroke-linejoin="round">' + lines + '</svg>')


@lru_cache(maxsize=128)
def png(icon, color, size=36):
    """Rasterize the same strokes for Tk without external graphics packages."""
    scale = size / 32
    alpha = bytearray(size * size)
    for path in ART[icon].split(";"):
        points = [tuple(float(n)*scale for n in p.split(",")) for p in path.split()]
        for (x, y), (u, v) in zip(points, points[1:]):
            dx, dy = u-x, v-y
            length = dx*dx+dy*dy or 1
            for j in range(size):
                if not min(y,v)-2*scale <= j+.5 <= max(y,v)+2*scale:
                    continue
                for i in range(size):
                    a, b = i+.5-x, j+.5-y
                    t = max(0, min(1, (a*dx+b*dy)/length))
                    coverage = 1.1*scale+.5-math.hypot(a-t*dx,b-t*dy)
                    if coverage > 0:
                        k = j*size+i
                        alpha[k] = max(alpha[k], min(255,round(255*coverage)))
    rgb = bytes.fromhex(color.lstrip("#"))
    rows = b"".join(b"\0"+b"".join(rgb+bytes([a]) for a in alpha[i:i+size])
                    for i in range(0, len(alpha), size))

    def chunk(k, data):
        return struct.pack(">I",len(data))+k+data+struct.pack(">I",zlib.crc32(k+data))

    raw = (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",size,size,8,6,0,0,0))
           +chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b""))
    return base64.b64encode(raw).decode("ascii")


if __name__ == "__main__":
    import json
    from pathlib import Path
    Path("android/app/src/main/assets/nodes.json").write_text(
        json.dumps({"art": ART, "rules": RULES}, indent=2)+"\n", encoding="utf8")
