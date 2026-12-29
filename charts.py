"""Native, DPI-aware charts drawn from local router and test observations."""

import tkinter as tk

INK = "#10274d"
BLUE = "#185bc4"
MUTED = "#486382"
PALE = "#e5efff"
RED = "#b3442d"


def canvas(parent, height, paint):
    if hasattr(parent, "chart"):
        return parent.chart(height, paint)
    scale = parent.winfo_fpixels("1i") / 96
    view = tk.Canvas(
        parent, bg="white", height=int(height * scale), width=1, highlightthickness=0
    )
    view.pack(fill="x", pady=4)

    def redraw(event=None):
        view.delete("all")
        width = view.winfo_width() / scale
        if width < 220:
            return

        def text(x, y, value, color=INK, bold=False, anchor="w"):
            view.create_text(
                x * scale,
                y * scale,
                text=value,
                fill=color,
                anchor=anchor,
                font=("Segoe UI", 9, "bold" if bold else "normal"),
            )

        def rect(x, y, w, h, color):
            view.create_rectangle(
                x * scale,
                y * scale,
                (x + w) * scale,
                (y + h) * scale,
                fill=color,
                outline="",
            )

        def node(x, y, key, color):
            import network_icons
            size = round(44 * scale)
            img = tk.PhotoImage(master=view, data=network_icons.png(key, color, size))
            view.icons.append(img)
            view.create_image(x*scale, y*scale, image=img)
        view.icons = []
        rect.node = node
        text.wan = getattr(view.winfo_toplevel(), "_wan_text", lambda value, limit: value)
        paint(width, text, rect)

    view.bind("<Configure>", redraw)
    redraw.view = view
    return redraw


def caption(text, value, limit=16):
    fmt = getattr(text, "wan", None)
    return fmt(value, limit) if fmt else value


def uplinks(parent, rows):
    def paint(w, text, rect):
        for i, (name, state, role) in enumerate(rows):
            y = i * 53 + 3
            color = {True: BLUE, False: RED, None: MUTED}[state]
            rect(0, y, w, 46, "#f2f7ff")
            rect(0, y, 4, 46, color)
            text(16, y + 22, caption(text, name, 16), INK, True)
            text(216, y + 22, caption(text, role), MUTED)
            text(
                w - 14,
                y + 22,
                {True: "Connected", False: "Disconnected", None: "Unknown"}[state],
                color,
                True,
                "e",
            )

    return canvas(parent, 53 * len(rows), paint)


def latency(parent, scores):
    rows = [row for row in scores if row.passed]
    if not rows:
        return
    limit = max(0.1, max(x.typical for x in rows))

    def paint(w, text, rect):
        for i, x in enumerate(rows):
            y = i * 24 + 12
            text(0, y, x.ip, MUTED)
            rect(117, y - 5, w - 206, 10, PALE)
            rect(
                117,
                y - 5,
                max(2, (w - 206) * x.typical / limit),
                10,
                BLUE if x.passed == x.total else RED,
            )
            text(w - 2, y, f"{x.typical:.1f} ms", INK, True, "e")

    return canvas(parent, len(rows) * 24, paint)


def timeline(parent, points):
    def paint(w, text, rect):
        start = 204
        end = w - 72
        step = (end - start) / max(12, len(points))
        for i, (key, title) in enumerate(
            (
                ("wan1", "WAN1 cable"),
                ("wan2", "WAN2 cable"),
                ("dns", "DNS"),
                ("web", "HTTPS"),
            )
        ):
            y = 19 + i * 32
            text(0, y, caption(text, title, 13), MUTED, True)
            rect(start, y - 9, end - start, 18, "#edf3fc")
            for j, point in enumerate(points):
                ok = getattr(point, key)
                x = start + j * step
                color = {
                    "Baseline": "#58749b",
                    "Outage": BLUE,
                    "Recovery": "#087f70",
                }.get(point.phase, BLUE)
                rect(x, y - 9, max(1, step - 2), 18, color if ok else RED)
                if step > 17:
                    text(
                        x + step / 2 - 1, y, "✓" if ok else "×", "white", True, "center"
                    )
            state = (
                "Waiting"
                if not points
                else "OK"
                if getattr(points[-1], key)
                else "Failed"
            )
            text(w - 2, y, state, RED if state == "Failed" else MUTED, True, "e")
        text(0, 146, "Samples", MUTED)
        text(start, 146, f"{len(points)} recorded", MUTED)
        if points:
            text(w, 146, f"{points[-1].second}s elapsed", MUTED, False, "e")

        for i, (key, color) in enumerate(
            (
                ("Before", "#58749b"),
                ("Outage", BLUE),
                ("Recovery", "#087f70"),
                ("Failed", RED),
            )
        ):
            x = i * w / 4
            rect(x, 172, 9, 9, color)
            text(x + 14, 176, key, MUTED)

    return canvas(parent, 194, paint)


def weights(parent, speeds):
    first, second = map(int, speeds)
    ratio = first / (first + second) if first + second else 0.5

    def paint(w, text, rect):
        text(0, 16, caption(text, "WAN1", 14) + f"    {first} Mbps    {ratio:.1%}", BLUE, True)
        text(w, 16, caption(text, "WAN2", 14) + f"    {second} Mbps    {1 - ratio:.1%}", INK, True, "e")
        rect(0, 34, w * ratio, 14, BLUE)
        rect(w * ratio + 2, 34, max(0, w * (1 - ratio) - 2), 14, INK)
        text(
            0, 65, "Configured shares of new traffic • Actual throughput varies", MUTED
        )

    return canvas(parent, 78, paint)


def loss_history(parent, log):
    def paint(w, text, rect):
        step = (w - 54) / max(6, len(log))

        def loss(items):
            return (
                100
                * sum(x.sent - x.received for x in items[:3])
                / sum(x.sent for x in items[:3])
            )

        top = max(5, max(loss(s) for _, results, _ in log for s in results.values()))
        for i in range(3):
            y = 12 + i * 44
            text(0, y, f"{top * (2 - i) / 2:.1f}%", MUTED)
            rect(52, y, w - 54, 1, PALE)
        for i, (_, results, _) in enumerate(log):
            for j, (name, color) in enumerate((("WAN1", BLUE), ("WAN2", INK))):
                height = max(2, 88 * loss(results[name]) / top)
                rect(
                    54 + step * (i + 0.4 * j),
                    100 - height,
                    max(2, step * 0.38),
                    height,
                    color,
                )
        text(54, 122, caption(text, "■ WAN1", 14), BLUE, True)
        text(244, 122, caption(text, "■ WAN2", 14), INK, True)
        text(w, 122, "Latest on right", MUTED, False, "e")

    return canvas(parent, 138, paint)


def network_flow(parent, links, clients, on_devices=None):
    """Draw the logical path and distinguish policy from measured reachability."""
    expanded = False
    def toggle(event=None):
        nonlocal expanded
        expanded = not expanded
        on_devices(expanded)
        redraw()


    def paint(w, text, rect):
        green = "#057562"
        amber = "#9c5000"
        line = "#90b4ec"
        mid = 87
        router = w * 0.33
        fork = w * 0.52
        start = w * 0.57

        def centered(x, y, v, c=INK, bold=True):
            text(x, y, v, c, bold, "center")

        def wire(x, y, end):
            rect(x, y - 1, end - x, 3, line)
            centered(end - 4, y, "›", BLUE)

        left = w * 0.105
        wire(left + 26, mid, router - 30)
        wire(router + 32, mid, fork)
        rect.node(left, mid, "computer", BLUE)
        centered(left, mid + 36, ("Devices  ▴" if expanded else "Devices  ▾") if on_devices else "Devices", BLUE)
        centered(
            left,
            mid + 54,
            f"{clients} online" if clients is not None else "Local network",
            MUTED,
            False,
        )
        rect.node(router, mid, "router", BLUE)
        centered(router, mid + 36, "Router")
        centered(router, mid + 54, "Xiaomi", MUTED, False)
        for i, (name, role, summary) in enumerate(links):
            y = mid if len(links) == 1 else 45 + 84 * i
            rect(fork - 1, min(y, mid), 3, abs(mid - y) + 2, line)
            wire(fork, y, start)
            v4 = summary["IPv4 address"] not in ("—", "0.0.0.0")
            color = RED if summary["Link"] == "Disconnected" else green if v4 else amber
            rect(start, y - 35, w - start, 70, "#f1f6ff")
            rect(start, y - 35, 4, 70, color)
            limit = max(6, int((w - start - 96) / 12))
            caption = name if len(name) <= limit else name[:limit-1] + "…"
            text(start + 11, y - 21, caption, BLUE, True)
            text(w - 8, y - 21, role, INK, True, "e")
            text(start + 11, y, summary["Link"] + " link", MUTED)
            text(
                start + 11,
                y + 21,
                "IPv4 assigned" if v4 else "No IPv4 shown",
                color,
                True,
            )
            text(w - 8, y + 21, "IPv6 " + summary["IPv6"].lower(), MUTED, False, "e")

    if on_devices and hasattr(parent, "device_chart"):
        redraw = parent.device_chart(174, paint, toggle, lambda: expanded)
        return redraw
    redraw = canvas(parent, 174, paint)
    if on_devices:
        view = redraw.view
        scale = view.winfo_fpixels("1i") / 96
        def inside(event):
            return abs(event.x-view.winfo_width()*0.105) <= 54*scale and 49*scale <= event.y <= 162*scale
        view.configure(takefocus=True)
        view.bind("<Motion>", lambda e: view.configure(cursor="hand2" if inside(e) else ""))
        view.bind("<Button-1>", lambda e: toggle() if inside(e) else None)
        view.bind("<Return>", toggle)
        view.bind("<space>", toggle)
    return redraw


def link_path(parent, summary):
    def paint(w, text, rect):
        steps = [
            ("Ethernet", summary["Link"] == "Connected"),
            ("IPv4 address", summary["IPv4 address"] not in ("—", "0.0.0.0")),
            ("Gateway", summary["Gateway"] not in ("—", "0.0.0.0")),
            ("DNS listed", summary["DNS"] != "—"),
        ]
        rect(w / 8, 18, 3 * w / 4, 3, "#cddff7")
        for pos, (name, ok) in enumerate(steps):
            x = (pos + 0.5) * w / 4
            color = "#047663" if ok else "#995600"
            rect(x - 12, 7, 24, 24, color)
            text(x, 19, "✓" if ok else "?", "white", True, "center")
            text(x, 49, name, color, True, "center")

    return canvas(parent, 68, paint)
