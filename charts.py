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

        paint(width, text, rect)

    view.bind("<Configure>", redraw)
    return redraw


def uplinks(parent, rows):
    def paint(w, text, rect):
        for i, (name, state, role) in enumerate(rows):
            y = i * 53 + 3
            color = {True: BLUE, False: RED, None: MUTED}[state]
            rect(0, y, w, 46, "#f2f7ff")
            rect(0, y, 4, 46, color)
            text(16, y + 22, name, INK, True)
            text(85, y + 22, role, MUTED)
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
        start = 112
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
            text(0, y, title, MUTED, True)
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
        text(0, 16, f"WAN1    {first} Mbps    {ratio:.1%}", BLUE, True)
        text(w, 16, f"WAN2    {second} Mbps    {1 - ratio:.1%}", INK, True, "e")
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
        text(54, 122, "■ WAN1", BLUE, True)
        text(140, 122, "■ WAN2", INK, True)
        text(w, 122, "Latest on right", MUTED, False, "e")

    return canvas(parent, 138, paint)
