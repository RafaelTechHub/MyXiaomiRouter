"""IPP client. Only contact the selected LAN address on TCP 631."""

import http.client
import io
import ipaddress
import re
import struct

LIMIT = 512 * 1024
ATTRS = "printer-state-reasons document-format-supported printer-name printer-state queued-job-count printer-is-accepting-jobs printer-is-shared"
NETWORKS = tuple(
    map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
)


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
        raise ValueError(
            f"IPP request declined ({status:04x}). Check printer sharing and permissions."
        )
    rows = []
    row = None
    last = ""
    while True:
        tag = read(1)[0]
        if tag == 3:
            return rows
        if tag < 16:
            row = None
            last = ""
            if tag in (2, 4) and len(rows) < 100:
                row = {}
                rows.append(row)
            continue
        key, value = field().decode(errors="replace"), field()
        if (
            row is not None
            and not key
            and last in ("printer-state-reasons", "document-format-supported")
        ):
            if len(str(row[last])) < 4096:
                row[last] = str(row[last]) + " " + value[:128].decode(errors="replace")
        if row is not None and key:
            last = key
            row[key] = (
                int.from_bytes(value, "big")
                if tag in (33, 34, 35) and len(value) <= 4
                else value[:128].decode(errors="replace")
            )


def request(host, op, path="/", document=b"", timeout=4):
    address(host)
    if not re.fullmatch(r"/(?:ipp/print|printers/[a-zA-Z0-9_.-]{1,127})?", path):
        raise ValueError("Unsupported printer address.")
    body = struct.pack(">HHIB", 257, op, 1, 1)
    body += attr(71, "attributes-charset", "utf-8") + attr(
        72, "attributes-natural-language", "en"
    )
    if path != "/":
        body += attr(69, "printer-uri", f"ipp://{host}:631{path}")
    if op == 2:
        body += attr(66, "requesting-user-name", "myxiaomi") + attr(
            66, "job-name", "Printer check"
        )
        body += attr(
            73,
            "document-format",
            "application/pdf" if document.startswith(b"%PDF-") else "text/plain",
        )
    else:
        attrs = "job-id job-state" if op == 10 else ATTRS
        for i, name in enumerate(attrs.split()):
            body += attr(68, "" if i else "requested-attributes", name)
    conn = http.client.HTTPConnection(host, 631, timeout=timeout)
    try:
        conn.request(
            "POST", path, body + b"\x03" + document, {"Content-Type": "application/ipp"}
        )
        resp = conn.getresponse()
        if resp.status != 200 or resp.headers.get_content_type() != "application/ipp":
            raise ValueError(
                f"Printer unavailable (HTTP {resp.status}). Check CUPS or IPP sharing."
            )
        return parse(resp.read(LIMIT))
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(
            "No IPP response on port 631. Check the address and queue before retrying."
        ) from exc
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
        if (
            isinstance(name, str)
            and re.fullmatch(r"[a-zA-Z0-9_.-]{1,127}", name)
            and row.get("printer-is-shared", 1)
        ):
            result.append(("/printers/" + name, row))
    if not result:
        try:
            result = [("/ipp/print", row) for row in request(host, 11, "/ipp/print")]
        except ValueError as exc:
            if isinstance(exc.__cause__, OSError):
                raise ValueError(
                    "Printer offline or unreachable. Check power and network."
                ) from exc
            raise
    if not result:
        raise ValueError("No shared printers found.")
    return result


def jobs(host, path):
    states = {
        3: "Pending",
        4: "Held",
        5: "Printing",
        6: "Stopped",
        7: "Canceled",
        8: "Aborted",
        9: "Completed",
    }
    rows = request(host, 10, path)
    queue = (
        "  ·  ".join(
            f"#{r.get('job-id', '?')} {states.get(r.get('job-state'), 'Unknown')}"
            for r in rows
        )
        or "No active jobs"
    )
    try:
        return describe(request(host, 11, path)[0]) + " · " + queue
    except (IndexError, ValueError):
        return queue


def pdf():
    stream = b"0.1 0.1 0.1 rg BT /F1 24 Tf 55 743 Td (MyXiaomiRouter) Tj 0 -42 Td /F1 17 Tf (Network printer test page) Tj 0 -43 Td /F1 12 Tf (Grayscale and text quality) Tj 0 -23 Td (IPP - PDF) Tj 0 -50 Td (ABCDEFGHIJKLMNOPQRSTUVWXYZ) Tj 0 -24 Td (abcdefghijklmnopqrstuvwxyz  0123456789) Tj ET\n"
    for n in range(10):
        stream += f"{n / 10} g {55 + 47 * n} 475 47 45 re f\n".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
    ]
    doc = b"%PDF-1.4\n"
    offsets = []
    for i, o in enumerate(objects, 1):
        offsets.append(len(doc))
        doc += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(doc)
    return (
        doc
        + b"xref\n0 6\n0000000000 65535 f \n"
        + b"".join(b"%010d 00000 n \n" % off for off in offsets)
        + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % x
    )


REASONS = {
    "media-empty": "Out of paper",
    "media-needed": "Load requested paper",
    "media-jam": "Paper jam",
    "media-low": "Paper low",
    "offline": "Offline",
    "shutdown": "Offline",
    "connecting-to-device": "Connecting to printer",
    "timed-out": "Printer timed out",
    "cover-open": "Cover open",
    "door-open": "Door open",
    "toner-empty": "Out of toner",
    "toner-low": "Toner low",
    "paused": "Paused",
    "marker-supply-empty": "Ink or toner empty",
    "marker-supply-low": "Ink or toner low",
    "output-area-full": "Output tray full",
    "input-tray-missing": "Paper tray missing",
}


def describe(info):
    state = {3: "Idle", 4: "Printing", 5: "Stopped"}.get(
        info.get("printer-state"), "Unknown"
    )
    details = []
    for reason in str(info.get("printer-state-reasons", "")).split():
        key = re.sub(r"-(warning|report|error)$", "", reason)
        if key != "none":
            details.append(REASONS.get(key, key.replace("-", " ").capitalize()))
    if info.get("printer-is-accepting-jobs") == 0:
        details.append("Not accepting jobs")
    return " · ".join(dict.fromkeys(details + [state]))


def blocked(info):
    reasons = str(info.get("printer-state-reasons", "")).split()
    return (
        info.get("printer-state") == 5
        or info.get("printer-is-accepting-jobs") == 0
        or any(
            x.endswith("-error")
            or re.sub(r"-(warning|report)$", "", x)
            in {
                "media-empty",
                "media-needed",
                "media-jam",
                "offline",
                "paused",
                "shutdown",
                "door-open",
                "cover-open",
                "toner-empty",
            }
            for x in reasons
        )
    )


def health(host):
    try:
        return describe(request(host, 11, "/ipp/print", timeout=1)[0])
    except (ValueError, IndexError):
        try:
            rows = request(host, 0x4002, timeout=1)
            return (
                "; ".join(
                    str(r.get("printer-name", "Printer")) + " · " + describe(r)
                    for r in rows[:6]
                    if r.get("printer-is-shared", 1)
                )
                or "No shared printers"
            )
        except ValueError as exc:
            return (
                "Offline or unreachable"
                if isinstance(exc.__cause__, OSError)
                else "IPP status unavailable"
            )


def monitor(found, previous, router=None):
    from concurrent.futures import ThreadPoolExecutor

    import printer_snmp

    targets = list(found)[:8]
    if targets:
        with ThreadPoolExecutor(max_workers=16) as pool:
            readings = {ip: pool.submit(printer_snmp.read, ip) for ip in targets}
            checks = {
                ip: pool.submit(health, ip)
                for ip in targets
                if "_ipp" in found[ip]["services"]
            }
            for ip in targets:
                found[ip]["snmp"] = readings[ip].result()
                if ip in checks:
                    status = checks[ip].result()
                    if found[ip]["snmp"] and status in (
                        "Offline or unreachable",
                        "IPP status unavailable",
                    ):
                        status = (
                            found[ip]["snmp"].get("state", "SNMP reachable")
                            + " · IPP unavailable"
                        )
                    found[ip]["status"] = status
    for ip, old in previous.items():
        if ip not in found and len(found) < 64:
            found[ip] = dict(
                old, missing=True, snmp={}, status="Offline or no longer advertising"
            )
    if router:
        for ip, item in found.items():
            if ip in targets or (
                item.get("missing") and not previous[ip].get("missing")
            ):
                item["history"] = printer_snmp.remember(router, ip, item)
    return found


def test_page(host, path):
    rows = request(host, 11, path)
    if not rows:
        raise ValueError("No printer status. No page sent.")
    info = rows[0]
    if blocked(info):
        raise ValueError("No page sent. " + describe(info))
    formats = str(info.get("document-format-supported", "")).split()
    if not formats or "application/pdf" in formats:
        document = pdf()
    elif "text/plain" in formats:
        document = b"MyXiaomiRouter\n\nPrinter connection test\n\n0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ\n"
    else:
        raise ValueError("No PDF or plain-text support advertised. No page sent.")
    result = request(host, 2, path, document)
    ident = result[0].get("job-id") if result else None
    accepted = f"Job #{ident} accepted." if ident else "Test page accepted."
    import time

    time.sleep(3)
    try:
        return accepted + " " + jobs(host, path) + ". Check output."
    except ValueError:
        return accepted + " Printer unreachable. Check output before retrying."


def panel(app, parent, host):
    ui = app.ui
    if host is None:
        entry = ui.field(parent, "Printer or Pi IPv4", app.r.host)
    output = ui.panel(parent)

    def render(rows, host):
        ui.clear(output)
        for path, info in rows:
            state = describe(info)
            ui.label(
                output,
                f"{info.get('printer-name', 'Printer')} · {state} · Jobs {info.get('queued-job-count', '?')}",
            )
            ui.label(output, f"ipp://{host}:631{path}")
            actions = ui.panel(output)
            status = ui.label(output, "")

            def run(fn, route=path, target=status):
                app.run(
                    lambda: fn(host, route),
                    lambda result: target.config(text=result),
                    "Contacting printer…",
                )

            ui.button(actions, "View queue", lambda call=run: call(jobs), False, "left")

            def send(call=run, route=path):
                if ui.messagebox.askokcancel(
                    "Print one test page?",
                    f"Send one page to {host}{route} over unencrypted IPP?",
                ):
                    call(test_page)

            ui.button(actions, "Print test page", send, False, "left")
        ui.label(
            output,
            "For documents, add the IPP address in your system print settings and use Print.",
            wraplength=540,
        )

    def check():
        ip = host if host else entry.get().strip()
        ui.clear(output)
        app.run(
            lambda: discover(ip),
            lambda rows: render(rows, ip),
            "Checking IPP printers…",
        )

    ui.button(
        ui.panel(parent),
        "Find printers" + (" on " + host if host else ""),
        check,
        False,
        "left",
    )
