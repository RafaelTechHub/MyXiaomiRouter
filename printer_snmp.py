"""Read-only SNMPv1 printer telemetry. Only fixed Printer-MIB/Host Resources GETs."""

import io
import json
import os
import secrets
import socket
import threading
from datetime import datetime, timezone
from tempfile import NamedTemporaryFile

import printers

# These OID subidentifiers are all below 128.
STATUS = ("25.3.5.1.1.1", "25.3.5.1.2.1")
SUPPLY = tuple(f"43.11.1.1.{i}.1.1" for i in (6, 8, 9))
TRAY = ("43.8.2.1.9.1.1", "43.8.2.1.10.1.1")
FAULTS = (
    "Paper low",
    "Out of paper",
    "Toner low",
    "Out of toner",
    "Door open",
    "Paper jam",
    "Offline",
    "Service required",
    "Paper tray missing",
    "Output tray missing",
    "Supply missing",
    "Output nearly full",
    "Output full",
    "Paper tray empty",
    "Maintenance overdue",
)
LOCK = threading.Lock()


def tlv(tag, data):
    n = len(data)
    size = bytes([n]) if n < 128 else b"\x82" + n.to_bytes(2, "big")
    return bytes([tag]) + size + data


def oid(key):
    return b"\x2b\x06\x01\x02\x01" + bytes(map(int, key.split(".")))


def packet(keys, ident):
    bindings = b"".join(tlv(48, tlv(6, oid(k)) + b"\x05\x00") for k in keys)
    pdu = tlv(2, ident.to_bytes(4, "big")) + b"\x02\x01\x00" * 2 + tlv(48, bindings)
    return tlv(48, b"\x02\x01\x00\x04\x06public" + tlv(160, pdu))


def field(stream, expected):
    def read(n):
        result = stream.read(n)
        if len(result) != n:
            raise ValueError("Short SNMP reply")
        return result

    if read(1)[0] != expected:
        raise ValueError("Unexpected SNMP field")
    size = read(1)[0]
    if size >= 128:
        if size not in (129, 130):
            raise ValueError("Invalid SNMP length")
        size = int.from_bytes(read(size - 128), "big")
    return read(size)


def integer(stream):
    data = field(stream, 2)
    if not 1 <= len(data) <= 4:
        raise ValueError("Invalid SNMP number")
    return int.from_bytes(data, "big", signed=True)


def parse(raw, keys, ident):
    msg = io.BytesIO(field(io.BytesIO(raw), 48))
    if integer(msg) or field(msg, 4) != b"public":
        raise ValueError("Unexpected SNMP version or community")
    reply = io.BytesIO(field(msg, 162))
    if integer(reply) != ident or integer(reply) or integer(reply):
        raise ValueError("SNMP request mismatch or unsupported fields")
    bindings = io.BytesIO(field(reply, 48))
    values = []
    for key in keys:
        entry = io.BytesIO(field(bindings, 48))
        if field(entry, 6) != oid(key):
            raise ValueError("SNMP object mismatch")
        values.append(
            field(entry, 4) if key in (STATUS[1], SUPPLY[0]) else integer(entry)
        )
    return values


def describe(status=None, supply=None, tray=None):
    data = {"alerts": []}
    alerts = data["alerts"]
    if status:
        code, bits = status
        data["state"] = {3: "Idle", 4: "Printing", 5: "Warming up"}.get(code, "Unknown")
        for i, label in enumerate(FAULTS):
            if i // 8 < len(bits) and bits[i // 8] & (128 >> (i % 8)):
                alerts.append(label)
    if supply:
        label, capacity, left = supply
        name = "".join(
            c for c in label[:96].decode(errors="replace") if c.isprintable()
        ).strip()
        data["supply"] = name or "Printer supply"
        if 0 <= left <= capacity and capacity > 0:
            percent = (100 * left + capacity // 2) // capacity
            data["percent"] = percent
            if percent <= 20:
                alerts.append(
                    "Supply empty" if not left else "Low supply (20% or less)"
                )
    if tray:
        capacity, left = tray
        data["paper"] = str(left) if left >= 0 else "Count unavailable"
        if capacity > 0:
            data["paper"] += f" · Capacity {capacity}"
        if left == 0 and "Out of paper" not in alerts:
            alerts.append("Out of paper")
    return data


def read(host):
    values = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.55)
            sock.connect((printers.address(host), 161))
            for keys in (STATUS, SUPPLY, TRAY):
                ident = secrets.randbelow(0x70000000) + 0x01000000
                sock.send(packet(keys, ident))
                try:
                    values.append(parse(sock.recv(4096), keys, ident))
                except ValueError:
                    values.append(None)
    except (ValueError, OSError):
        pass
    return describe(*values) if any(values) else {}


def remember(router, ip, item, path=None):
    if path is None:
        import profiles

        path = profiles.location().with_name("printer-history.json")
    data = item.get("snmp") or {}
    summary = [item.get("status", ""), data.get("state", "")]
    if "percent" in data:
        summary.append(f"{data['percent']}%")
    if "paper" in data:
        summary.append("Tray 1: " + data["paper"])
    summary.extend(data.get("alerts", []))
    text = (
        " · ".join(dict.fromkeys(filter(None, summary)))[:320] or "Status unavailable"
    )
    key = f"{router}/{ip}/{item['name']}"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with LOCK:
        try:
            records = json.loads(path.read_text(encoding="utf8"))
            if not isinstance(records, dict):
                records = {}
        except (OSError, ValueError):
            records = {}
        old = records.pop(key, [])
        history = (
            [v for v in old if isinstance(v, str)] if isinstance(old, list) else []
        )
        history = [now + "  " + text] + history[:29]
        records[key] = history
        temp = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf8", dir=path.parent, delete=False
            ) as f:
                temp = f.name
                json.dump(dict(list(records.items())[-128:]), f)
            os.replace(temp, path)
        except OSError:
            if temp:
                try:
                    os.unlink(temp)
                except OSError:
                    pass
    return history


def panel(app, parent, ip, item):
    ui = app.ui
    data = item.get("snmp") or {}
    status = item.get("status") or data.get("state") or "Status unavailable"
    ui.label(parent, f"{item['name']} · {ip} · {status}", 12, bold=True, wraplength=690)
    for alert in data.get("alerts", []):
        ui.label(parent, "Alert · " + alert, 11, "#d06418", True)
    if "supply" in data:
        level = data.get("percent")
        caption = f"{level}% remaining" if level is not None else "Level unavailable"
        ui.label(parent, data["supply"] + " · " + caption)
        if level is not None:
            bar = ui.panel(parent)
            color = "#d97706" if level <= 20 else "#2563eb"
            if hasattr(bar, "props"):
                bar.config(network_class="toner", level=level)
            else:
                canvas = ui.tk.Canvas(
                    bar, height=12, bg="#dbeafe", highlightthickness=0
                )
                canvas.pack(fill="x")
                fill = canvas.create_rectangle(0, 0, 0, 12, fill=color, outline="")
                canvas.bind(
                    "<Configure>",
                    lambda event: canvas.coords(
                        fill, 0, 0, event.width * level / 100, 12
                    ),
                )
    if "paper" in data:
        ui.label(parent, "Tray 1 · " + data["paper"])
    if not data and not item.get("missing"):
        ui.label(parent, "SNMP supply data unavailable", 10)
    if item.get("history"):
        controls = ui.panel(parent)
        rows = ui.panel(parent)
        opened = False

        def toggle():
            nonlocal opened
            opened = not opened
            ui.clear(rows)
            button.config(text="Hide history" if opened else "Status history")
            if opened:
                for line in item["history"]:
                    ui.label(rows, line, 10, wraplength=680)

        button = ui.button(controls, "Status history", toggle, False, "left")
