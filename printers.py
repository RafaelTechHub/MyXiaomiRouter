"""IPP client. Only contact the selected LAN address on TCP 631."""
import http.client
import io
import ipaddress
import re
import struct

LIMIT = 512 * 1024
ATTRS = "printer-name printer-state queued-job-count printer-is-accepting-jobs printer-is-shared"
NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def address(host):
    try:
        ip = ipaddress.IPv4Address(host)
        if any(ip in net for net in NETWORKS):
            return str(ip)
    except ValueError:
        pass
    raise ValueError("Select a private IPv4 printer or print server.")


def attr(tag, key, value):
    def string(text):
        raw = text.encode()
        return struct.pack(">H", len(raw)) + raw
    return bytes([tag]) + string(key) + string(value)


def parse(data):
    stream = io.BytesIO(data)

    def read(size):
        raw = stream.read(size)
        if len(raw) != size:
            raise ValueError("Incomplete printer response.")
        return raw

    def field():
        return read(int.from_bytes(read(2), "big"))

    version, status, ident = struct.unpack(">HHI", read(8))
    if version >> 8 not in (1, 2) or ident != 1 or status >= 256:
        raise ValueError(f"IPP request declined ({status:04x}). Check printer sharing and permissions.")
    rows = []
    row = None
    while True:
        tag = read(1)[0]
        if tag == 3:
            return rows
        if tag < 16:
            row = None
            if tag in (2, 4) and len(rows) < 100:
                row = {}
                rows.append(row)
            continue
        key, value = field().decode(errors="replace"), field()
        if row is not None and key:
            row[key] = (int.from_bytes(value, "big") if tag in (33, 34, 35) and len(value) <= 4
                        else value[:128].decode(errors="replace"))


def request(host, op, path="/", document=b""):
    address(host)
    if not re.fullmatch(r"/(?:ipp/print|printers/[a-zA-Z0-9_.-]{1,127})?", path):
        raise ValueError("Unsupported printer address.")
    body = struct.pack(">HHIB", 257, op, 1, 1)
    body += attr(71, "attributes-charset", "utf-8") + attr(72, "attributes-natural-language", "en")
    if path != "/":
        body += attr(69, "printer-uri", f"ipp://{host}:631{path}")
    if op == 2:
        body += attr(66, "requesting-user-name", "myxiaomi") + attr(66, "job-name", "Printer check")
        body += attr(73, "document-format", "text/plain")
    else:
        attrs = "job-id job-state" if op == 10 else ATTRS
        for i, name in enumerate(attrs.split()):
            body += attr(68, "" if i else "requested-attributes", name)
    conn = http.client.HTTPConnection(host, 631, timeout=4)
    try:
        conn.request("POST", path, body + b"\x03" + document, {"Content-Type": "application/ipp"})
        resp = conn.getresponse()
        if resp.status != 200 or resp.headers.get_content_type() != "application/ipp":
            raise ValueError(f"Printer unavailable (HTTP {resp.status}). Check CUPS or IPP sharing.")
        return parse(resp.read(LIMIT))
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError("No IPP response on port 631. Check the address and queue before retrying.") from exc
    finally:
        conn.close()


def discover(host):
    try:
        rows = request(host, 0x4002)
    except ValueError:
        rows = []
    result = []
    for row in rows:
        name = row.get("printer-name", "")
        if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,127}", name) and row.get("printer-is-shared", 1):
            result.append(("/printers/" + name, row))
    if not result:
        result = [("/ipp/print", row) for row in request(host, 11, "/ipp/print")]
    if not result:
        raise ValueError("No shared printers found.")
    return result


def jobs(host, path):
    states = {3:"Pending", 4:"Held", 5:"Printing", 6:"Stopped", 7:"Canceled", 8:"Aborted", 9:"Completed"}
    rows = request(host, 10, path)
    return "  ·  ".join(f"#{r.get('job-id', '?')} {states.get(r.get('job-state'), 'Unknown')}" for r in rows) or "No active jobs"


def test_page(host, path):
    request(host, 2, path, b"MyXiaomiRouter\n\nPrinter connection test\n\n0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ\n")
    return "Test page accepted. Check the printer for output."


def panel(app, parent, host):
    ui = app.ui
    if host is None:
        entry = ui.field(parent, "Printer or Pi IPv4", app.r.host)
    output = ui.panel(parent)

    def render(rows, host):
        ui.clear(output)
        for path, info in rows:
            state = {3:"Idle", 4:"Printing", 5:"Stopped"}.get(info.get("printer-state"), "Unknown")
            if info.get("printer-is-accepting-jobs") == 0:
                state += " (not accepting jobs)"
            ui.label(output, f"{info.get('printer-name', 'Printer')} · {state} · Jobs {info.get('queued-job-count', '?')}")
            ui.label(output, f"ipp://{host}:631{path}")
            actions = ui.panel(output)
            status = ui.label(output, "")
            def run(fn, route=path, target=status):
                app.run(lambda: fn(host, route), lambda result: target.config(text=result), "Contacting printer…")
            ui.button(actions, "View queue", lambda call=run: call(jobs), False, "left")
            def send(call=run, route=path):
                if ui.messagebox.askokcancel("Print one test page?", f"Send one page to {host}{route} over unencrypted IPP?"):
                    call(test_page)
            ui.button(actions, "Print test page", send, False, "left")
        ui.label(output, "For documents, add the IPP address in your system print settings and use Print.", wraplength=540)

    def check():
        ip = host if host else entry.get().strip()
        ui.clear(output)
        app.run(lambda: discover(ip), lambda rows: render(rows, ip), "Checking IPP printers…")

    ui.button(ui.panel(parent), "Find printers" + (" on " + host if host else ""), check, False, "left")
