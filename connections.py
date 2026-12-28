"""Local device map and privacy-filtered router events for both clients."""

import gzip
import io
import re
import tarfile
from html import unescape

import network_icons as icons
import printers
import printer_mdns
import printer_snmp
import management as mg
import profiles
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
        names = profiles.device_names(app.r.host)
        tree = app.table(
            ("Router time", "Interface", "Event", "Device", "MAC"),
            [(t, b, e, names.get(m, ""), m) for t, _, b, e, m in page],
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


LINKS = {1: "Ethernet", 2: "2.4 GHz", 3: "5 GHz", 4: "Other"}
COLORS = {1: "#4882ce", 2: "#13938c", 3: "#8761db", 4: "#798ca4"}


def positions(count):
    """Fan out from the center. Each side has its own evenly spaced rows."""
    for index in range(count):
        side = index % 2
        rows = (count + 1 - side) // 2
        yield side, (index // 2 + 0.5) / rows


def client_state(reply, address, own, peer=None):
    """Identify exactly one online client and protect both dashboard endpoints."""
    rows = [row for row in reply["list"] if profiles.device_key(row.get("mac")) == address]
    s.require(len(rows) == 1 and str(rows[0].get("online")) == "1",
              "Device offline or ambiguous. Refresh the map.")
    row = rows[0]
    ips = frozenset(x["ip"] for x in row.get("ip", []) if isinstance(x, dict) and x.get("ip"))
    s.require(ips and peer not in ips, "Cannot target the dashboard client or an unknown IP.")
    s.require(str(row.get("isap")) == "0" and str(row.get("pctlv2")) == "0",
              "Protected client or access point.")
    return mg.device_permission(reply, address, own), ips, str(row.get("type"))


def blocklist(reply):
    s.require(str(reply.get("model")) == "0" and str(reply.get("enable")) == "1"
              and isinstance(reply.get("macfilter"), list), "Active Wi-Fi blocklist required.")
    return frozenset(mg.mac(x["mac"]) for x in reply["macfilter"])


def save_rule(r, peer, address, previous, members=None):
    from settings import require
    require(client_state(r.api(s.DEV), address, r.client_mac, peer) == previous,
            "Client changed. Refresh the map.")
    if members is None:
        target = 1 - previous[0]
        s.save(r, s.DEV, "xqsystem/set_mac_filter", dict(mac=address, wan=target),
               lambda reply: mg.device_permission(reply, address, r.client_mac) == target, True)
        return
    require(previous[2] in ("2", "3") and blocklist(r.api(mg.FILTER)) == members,
            "Wireless filter changed. Refresh first.")
    remove = address in members
    fields = dict(model=0, mac=address, option=int(remove))
    if not remove:
        fields["name"] = "Device " + address[-5:]
    s.save(r, mg.FILTER, s.NET + ("edit_device" if remove else "manually_add"), fields,
           lambda reply: blocklist(reply) == members.symmetric_difference({address}), True)


def rule_buttons(app, parent, name, address):
    if not s.validated(app.data):
        return
    r, peer = app.r, getattr(app, "peer", None)
    try:
        before = client_state(app.data[s.DEV], address, r.client_mac, peer)
    except (KeyError, AttributeError, ValueError, TypeError):
        return

    def action(title, warning, members=None):
        def review():
            if not app.ui.messagebox.askokcancel("Device access",
                    f"{title} for {name}?\n{address}\n\n{warning}", default="cancel"):
                return
            def done(_):
                app.ui.messagebox.showinfo("Device access", title + " verified on the router.")
                app.refresh()
            app.run(lambda: save_rule(r, peer, address, before, members), done,
                    "Verifying device access…")
        app.ui.button(app.ui.panel(parent), title, review, False, "left")

    action("Block internet" if before[0] else "Allow internet",
           "Changes internet access for this MAC address. Local network access stays available.")
    if before[2] in ("2", "3"):
        try:
            members = blocklist(app.data[mg.FILTER])
        except (KeyError, AttributeError, ValueError, TypeError):
            return
        action("Remove Wi-Fi block" if address in members else "Block Wi-Fi",
               "Changes the Wi-Fi blocklist. A blocked device can disconnect and disappear. "
               "To undo, open Access control and remove this MAC.", members)


def diagram(app, container=None):
    ui = app.ui
    names = profiles.device_names(app.r.host)
    groups = {}
    seen = set()
    devices = app.data.get(s.DEV, {}).get("list", []) or []
    for d in printer_mdns.nodes(devices, app.data.get("_printers", {})):
        if not isinstance(d, dict) or number(d.get("online")) != 1:
            continue
        key = profiles.device_key(d.get("mac"))
        mac = key or str(d.get("mac") or "").upper()
        d["_alias"] = names.get(key, "")
        if key and key in seen:
            continue
        seen.add(key)
        name = d.get("_alias") or " ".join(
            unescape(str(d.get("name") or d.get("oname") or mac or "Device")).split()
        )
        if d.get("_printer") and not d["_alias"]:
            name = d["_printer"]["name"]
        ips = ", ".join(
            str(x["ip"])
            for x in d.get("ip") or []
            if isinstance(x, dict) and x.get("ip")
        )
        kind = number(d.get("type"))
        groups.setdefault(kind if kind in (1, 2, 3) else 4, []).append(
            (name, ips or "No address", mac, d)
        )
    if not groups and not app.data.get("_printers"):
        if container is not None:
            ui.label(container, "No connected devices reported. Refresh to check again.")
        return
    if container is None:
        card = app.card("Connected devices")
    else:
        card = container
        ui.label(card, "Connected devices", 13, BLUE, True)
    for ip, item in app.data.get("_printers", {}).items():
        printer_snmp.panel(app, card, ip, item)
    if not groups:
        return
    controls = ui.panel(card)
    web = hasattr(controls, "props")
    count = sum(map(len, groups.values()))
    stage = ui.panel(card)
    detail = ui.panel(card)
    if web:
        detail.config(network_class="node-detail")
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
            f"{link}   ·   {ip}   ·   {mac or 'mDNS only'}   ·   Internet {access}",
            wraplength=580,
        )
        rule_buttons(app, detail, name, mac)
        if d.get("_printer"):
            info = d["_printer"]
            services = ", ".join(sorted(x[1:].upper() for x in info["services"]))
            ui.label(detail, f"Printer · {info['name']} · mDNS · {services} · {info.get('status', '')}", wraplength=540)
        for addr in ip.split(", "):
            try:
                printers.address(addr)
            except ValueError:
                continue
            printers.panel(app, detail, addr)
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
        if profiles.device_key(mac):
            if d.get("_alias") and (d.get("name") or d.get("oname")):
                reported = unescape(str(d.get("name") or d["oname"]))
                ui.label(detail, f"Router name: {reported}", wraplength=580)
            ui.button(
                ui.panel(detail),
                "Edit device name",
                lambda: app.edit_device_name(d),
                False,
                "left",
            )
            history(app, detail, mac)
        if not web:
            detail.update_idletasks()
            bottom = detail.winfo_rooty() + detail.winfo_height()
            if bottom > app.canvas.winfo_rooty() + app.canvas.winfo_height():
                offset = detail.winfo_rooty() - app.body.winfo_rooty()
                app.canvas.yview_moveto((offset - 30) / app.body.winfo_height())

    def show(band=0):
        selected.clear()
        for box in (controls, stage, detail):
            ui.clear(box)
        items = []
        for key in sorted(groups):
            if not band or band == key:
                items.extend(
                    (key, d) for d in sorted(groups[key], key=lambda x: x[0].casefold())
                )
        page = items
        for key in [0, *sorted(groups)]:
            text = f"{LINKS[key]} ({len(groups[key])})" if key else f"All ({count})"
            b = ui.button(controls, text, lambda k=key: show(k), band == key, "left")
            if not web:
                b.config(padx=7)
        title = f"Router   ·   {app.r.host}   ·   {count} online"
        ui.label(stage, title, 11, BLUE, True)
        height = max(2, (len(page) + 1) // 2) * 90
        if web:
            plot = ui.panel(stage)
            plot.config(network_class="spokes", height=height)
        else:
            plot = ui.tk.Canvas(stage, bg="white", highlightthickness=0, height=height)
            plot.traffic_plot = True
            plot.pack(fill="x")

            plot.hub = ui.tk.PhotoImage(master=plot, data=icons.png("router", "#ffffff", 42))

        def make_button(item, key):
            link = LINKS[key]
            name, ip, _mac, _ = item
            caption = (
                (name[:18] + "…" if len(name) > 19 else name) + "\n" + ip.split(",")[0]
            )
            b = ui.button(plot, caption, lambda: inspect(item, link, b), False, "top")
            icon = "printer" if item[3].get("_printer") else icons.kind(name+" "+str(item[3].get("name") or ""), key)
            if web:
                b.config(icon=icon)
            else:
                b.icon = ui.tk.PhotoImage(master=b, data=icons.png(icon, COLORS[key]))
                b.pack_forget()
                b.config(text=caption + "\n" + link, image=b.icon, compound="left",
                         padx=9, pady=2, justify="left", anchor="w", font=("Segoe UI", 10))
            return b

        nodes = []
        for (key, item), (side, y) in zip(page, positions(len(page))):
            button = make_button(item, key)
            if web:
                button.config(side=side, position=y, color=COLORS[key], link=LINKS[key])
            else:
                nodes.append((button, side, y, COLORS[key]))

        if not web:

            def draw(event):
                plot.delete("all")
                w = event.width
                x, y = w / 2, height / 2
                width = max(1, min(int(w * 0.35), 245))
                for button, side, fraction, color in nodes:
                    edge = w - width if side else width
                    row = fraction * height
                    plot.create_line(
                        x,
                        y,
                        (x + edge) / 2,
                        y,
                        (x + edge) / 2,
                        row,
                        edge,
                        row,
                        smooth=True,
                        width=2,
                        fill=color,
                    )
                    dot = edge + (-5 if side else 5)
                    plot.create_oval(
                        dot - 4, row - 4, dot + 4, row + 4, fill=color, outline=""
                    )
                    plot.create_window(
                        w - width / 2 if side else width / 2,
                        row,
                        window=button,
                        width=width,
                        height=76,
                    )
                plot.create_oval(
                    x - 40,
                    y - 40,
                    x + 40,
                    y + 40,
                    fill="#c65116",
                    outline="#ffcfad",
                    width=4,
                )
                plot.create_image(x, y - 9, image=plot.hub)
                plot.create_text(
                    x, y + 18, text="Router", fill="white", font=("Segoe UI", 11, "bold")
                )

            plot.bind("<Configure>", draw)
        ui.label(
            detail, "Select a device for access rules, names, traffic and disconnects.", 10
        )

    show()
