"""Local device map and privacy-filtered router events for both clients."""

import gzip
from html import unescape
import io
import re
import tarfile

import management as mg
import settings as s

BLUE = "#185bc4"
MAC = r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}"
LIMIT = 32 * 1024**2


def inflate(data, limit):
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        result = stream.read(limit + 1)
    if len(result) > limit:
        raise ValueError("Router logs exceed the local reading limit.")
    return result


def parse_line(line):
    if not re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", line):
        return
    stamp = line[:19].replace("T", " ")
    wan = re.search(
        r"(?:mwan3track\[\d+\]: Interface |00-netstate: run because of )(wan(?:_?2)?) (?:\([^)]*\) is )?(online|offline|disconnected|connected)\b",
        line,
    )
    if wan:
        return (
            stamp,
            "WAN",
            "WAN2" if wan[1].endswith("2") else "WAN1",
            wan[2].capitalize(),
            "",
        )
    radio = re.search(r"\bwl[01]\b", line)
    if not radio:
        return
    band = radio[0]
    channel = re.search(r"driver had channel switch: freq=(\d{4})", line)
    if channel:
        freq = int(channel[1])
        number = 14 if freq == 2484 else (freq - (2407 if freq < 2500 else 5000)) // 5
        return stamp, "Channel", band, f"Channel {number} ({freq} MHz)", ""
    retry = re.search(
        r"\[(" + MAC + r")\]station kicked out due to excessive retries", line
    )
    if retry:
        return stamp, "Wi-Fi", band, "Excessive retries", retry[1].upper()
    leave = re.search(
        r'(?:SEND|RECV) (?:DEAUTH|DISASSOC)\].*?sta_mac="(' + MAC + r')"', line
    )
    if leave:
        return stamp, "Wi-Fi", band, "Disconnected", leave[1].upper()


def events(data):
    found = {}
    remaining = LIMIT
    with tarfile.open(fileobj=io.BytesIO(inflate(data, LIMIT)), mode="r:") as archive:
        for index, item in enumerate(archive):
            if index >= 512:
                raise ValueError("Too many files in router logs.")
            parts = item.name.split("/")
            if not item.isfile() or item.issparse() or ".." in parts or not parts[0]:
                continue
            if not re.fullmatch(
                r"(?:messages|wifi_analysis\.log)(?:\.\d+)?(?:\.gz)?", parts[-1]
            ):
                continue
            cap = min(remaining, 6 * 1024**2)
            if not 0 <= item.size <= cap:
                raise ValueError("Router event file too large.")
            content = archive.extractfile(item).read()
            if item.name.endswith(".gz"):
                content = inflate(content, cap)
            remaining -= len(content)
            for raw in io.BytesIO(content):
                row = parse_line(raw[:1024].decode(errors="replace"))
                if row:
                    key = row[:3] + row[4:] if row[1] == "Wi-Fi" else row
                    if key not in found or row[3] == "Excessive retries":
                        found[key] = row
    return sorted(found.values(), reverse=True)


def history(app, parent=None, mac=None):
    ui = app.ui
    if parent is None:
        parent = app.card("Connection history")
        ui.label(
            parent,
            "Read retained router logs locally. Wi-Fi disconnects can also mean roaming or sleep.",
            10,
        )
    area = ui.panel(parent)
    output = ui.panel(parent)

    def show(rows, category="All", start=0):
        ui.clear(output)
        if mac:
            rows = [r for r in rows if r[4] == mac]
        elif rows:
            filters = ui.panel(output)
            for name in ("All", "Wi-Fi", "Channel", "WAN"):
                ui.button(
                    filters,
                    name,
                    lambda n=name: show(rows, n),
                    category == name,
                    "left",
                )
        filtered = [r for r in rows if category in ("All", r[1])]
        if not filtered:
            ui.label(output, "No matching events in the retained logs.")
            return
        page = filtered[start : start + 10]
        ui.label(
            output,
            f"Router time   ·   {start + 1}–{start + len(page)} of {len(filtered)} events",
            10,
            BLUE,
        )
        tree = app.table(
            ("Router time", "Interface", "Event", "MAC"),
            [(t, b, e, m) for t, _, b, e, m in page],
            parent=output,
        )
        tree.configure(selectmode="none")
        tree.column("Router time", width=165)
        tree.column("Event", width=200)
        nav = ui.panel(output)
        if start:
            ui.button(
                nav, "Newer", lambda: show(rows, category, start - 10), False, "left"
            )
        if start + 10 < len(filtered):
            ui.button(nav, "Older", lambda: show(rows, category, start + 10), False)

    ui.button(
        area,
        "Show disconnect history" if mac else "Read router logs",
        lambda: app.run(
            lambda: events(mg.system_log_data(app.r)),
            show,
            "Reading connection events…",
        ),
        side="left",
    )


def number(value):
    try:
        return max(int(value), 0)
    except (ValueError, TypeError):
        return None


def diagram(app):
    ui = app.ui
    groups = {}
    seen = set()
    for d in app.data.get(s.DEV, {}).get("list", []) or []:
        if not isinstance(d, dict) or number(d.get("online")) != 1:
            continue
        mac = str(d.get("mac") or "").upper()
        if mac and mac in seen:
            continue
        seen.add(mac)
        name = " ".join(
            unescape(str(d.get("name") or d.get("oname") or mac or "Device")).split()
        )
        ips = ", ".join(
            str(x["ip"])
            for x in d.get("ip") or []
            if isinstance(x, dict) and x.get("ip")
        )
        kind = number(d.get("type"))
        groups.setdefault(kind if kind in (1, 2, 3) else 4, []).append(
            (name, ips or "No address", mac, d)
        )
    if not groups:
        return
    card = app.card("Connected devices")
    hub = ui.panel(card)
    web = hasattr(hub, "props")
    count = sum(map(len, groups.values()))
    title = f"Router   ·   {app.r.host}   ·   {count} online"
    if web:
        hub.config(network_class="hub")
        ui.label(hub, title)
    else:
        canvas = ui.tk.Canvas(hub, bg="white", highlightthickness=0, height=70)
        canvas.pack(fill="x")

        def draw(event):
            canvas.delete("all")
            w = event.width
            x = w / 2
            step = w / len(groups)
            for i in range(len(groups)):
                a = step * (i + 0.5)
                canvas.create_line(x, 36, x, 53, a, 53, a, 70, width=2, fill="#84afe5")
                canvas.create_oval(a - 4, 59, a + 4, 67, fill=BLUE, outline="white")
            canvas.create_rectangle(x - 165, 2, x + 165, 40, fill=BLUE, outline="")
            canvas.create_text(
                x, 21, text=title, fill="white", font=("Segoe UI", 11, "bold")
            )

        canvas.bind("<Configure>", draw)
    columns = ui.panel(card)
    if web:
        columns.config(network_class="branches")
    detail = ui.panel(card)
    selected = []

    def inspect(item, link, button):
        if selected:
            old = selected.pop()
            old.config(
                **({"primary": False} if web else {"bg": "#e0ecff", "fg": "#10274d"})
            )
        selected.append(button)
        button.config(**({"primary": True} if web else {"bg": BLUE, "fg": "white"}))
        ui.clear(detail)
        name, ip, mac, d = item
        stats = d.get("statistics") or {}
        access = {1: "Allowed", 0: "Blocked"}.get(
            number((d.get("authority") or {}).get("wan")), "Unknown"
        )
        ui.label(detail, name, 13, BLUE, True, wraplength=580)
        ui.label(
            detail,
            f"{link}   ·   {ip}   ·   {mac}   ·   Internet {access}",
            wraplength=580,
        )
        seconds = number(stats.get("online"))
        info = []
        if seconds is not None:
            info.append(
                f"Online {seconds // 3600}h {seconds // 60 % 60}m {seconds % 60}s"
            )
        for key, label in (("downspeed", "Download"), ("upspeed", "Upload")):
            value = number(stats.get(key))
            if value is not None:
                info.append(f"{label} {value * 8 / 1000:,.1f} kbps")
        if info:
            ui.label(detail, "   ·   ".join(info), wraplength=580)
        if re.fullmatch(MAC, mac):
            history(app, detail, mac)
        if not web:
            detail.update_idletasks()
            bottom = detail.winfo_rooty() + detail.winfo_height()
            if bottom > app.canvas.winfo_rooty() + app.canvas.winfo_height():
                offset = detail.winfo_rooty() - app.body.winfo_rooty()
                app.canvas.yview_moveto((offset - 30) / app.body.winfo_height())

    def node(branch, item, link):
        name, ip, mac, _ = item
        caption = (
            (name[:18] + "…" if len(name) > 19 else name) + "\n" + ip.split(",")[0]
        )
        b = ui.button(branch, caption, lambda: inspect(item, link, b), False, "top")
        if not web:
            b.config(width=1, padx=2)
            b.pack_configure(fill="x")

    for i, key in enumerate(sorted(groups)):
        link = ("Ethernet", "2.4 GHz", "5 GHz", "Other")[key - 1]
        if web:
            branch = ui.panel(columns)
            branch.config(network_class="branch")
        else:
            columns.columnconfigure(i, weight=1, uniform="devices")
            branch = ui.tk.Frame(columns, bg="white")
            branch.grid(column=i, row=0, sticky="new")
        ui.label(
            branch, f"{link}  ·  {len(groups[key])}", 11, BLUE, True, justify="center"
        )
        for item in sorted(groups[key], key=lambda x: x[0].casefold()):
            node(branch, item, link)
    ui.label(
        detail,
        "Select a device to see its addresses, traffic and connection history. Refresh to update.",
        10,
    )
