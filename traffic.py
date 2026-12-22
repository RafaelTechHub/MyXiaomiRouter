"""Live throughput chart using actual sample times and a shared linear scale."""

from datetime import datetime
from math import ceil, floor, isfinite, log10

DOWN = "#3285ef"
UP = "#0ca889"


def series(samples):
    """Keep the most recent measurement when timestamps repeat."""
    unique = {}
    for stamp, down, up in samples:
        try:
            t, d, u = float(stamp), float(down) * 8, float(up) * 8
            if not all(isfinite(v) and v >= 0 for v in (t, d, u)):
                continue
            datetime.fromtimestamp(t)
        except (ValueError, TypeError, OverflowError, OSError):
            continue
        unique[t] = (d, u)
    return [(t, *unique[t]) for t in sorted(unique)]


def layout(rows):
    peak = max(1000, max(max(d, u) for _, d, u in rows))
    unit, scale = next(
        (name, factor)
        for name, factor in (("Gbps", 1e9), ("Mbps", 1e6), ("kbps", 1e3))
        if peak >= factor
    )
    step = 10 ** floor(log10(peak / scale))
    ceiling = ceil(peak / scale / step) * step
    first, last = rows[0][0], rows[-1][0]
    span = last - first
    ticks = [
        (x, datetime.fromtimestamp(first + span * x).strftime("%H:%M:%S"))
        for x in ((0, 0.5, 1) if span >= 2 else (1,))
    ]
    paths = []
    for i, label, color in ((1, "Download", DOWN), (2, "Upload", UP)):
        points = [
            ((r[0] - first) / span if span else 1, 1 - r[i] / scale / ceiling)
            for r in rows
        ]
        paths.append((label, color, f"{rows[-1][i] / scale:.2f} {unit}", points))
    return ceiling, ticks, paths


def svg(rows):
    # Leave text in CSS pixels so labels remain legible on small screens.
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Live router throughput" style="min-width:0;width:100%;height:220px;background:transparent" fill="currentColor" font-size="12" font-family="system-ui,sans-serif">'
    ]
    if not rows:
        return (
            out[0]
            + '<text x="50%" y="50%" text-anchor="middle">Waiting for traffic data…</text></svg>'
        )
    ceiling, ticks, paths = layout(rows)
    for j in range(5):
        y = 60 + 32 * j
        out.append(
            f'<text x="15%" y="{y + 4}" text-anchor="end">{ceiling * (4 - j) / 4:g}</text><line x1="18%" x2="97%" y1="{y}" y2="{y}" stroke="currentColor" opacity=".17"/>'
        )
    for x, stamp in ticks:
        anchor = {0: "start", 0.5: "middle", 1: "end"}[x]
        out.append(
            f'<text x="{18 + x * 79:g}%" y="211" text-anchor="{anchor}">{stamp}</text>'
        )
    for i, (label, color, rate, points) in enumerate(paths):
        x = 3 + i * 50
        out.append(
            f'<circle cx="{x}%" cy="13" r="4" fill="{color}"/><text x="{x + 4}%" y="17">{label}</text><text x="{x + 4}%" y="38" font-size="14" font-weight="bold">{rate}</text>'
        )
        coords = " ".join(f"{a * 1000:.2f},{b * 128:.2f}" for a, b in points)
        out.append(
            '<svg x="18%" y="60" width="79%" height="128" viewBox="0 0 1000 128" preserveAspectRatio="none" overflow="visible" style="min-width:0;width:79%">'
        )
        if not i and len(points) > 1:
            out.append(
                f'<polygon points="0,128 {coords} 1000,128" fill="{color}" opacity=".11"/>'
            )
        if len(points) > 1:
            dash = ' stroke-dasharray="6 4"' if i else ""
            out.append(
                f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"{dash}/>'
            )
        out.append(
            f'</svg><circle cx="97%" cy="{60 + 128 * points[-1][1]:.2f}" r="4" fill="{color}"/>'
        )
    return "".join(out) + "</svg>"


def render(app, parent, samples):
    rows = series(samples)
    if hasattr(app.ui, "traffic"):
        return app.ui.traffic(parent, svg(rows))
    import tkinter as tk

    scale = parent.winfo_fpixels("1i") / 96
    view = tk.Canvas(
        parent, bg=parent["bg"], height=int(220 * scale), width=1, highlightthickness=0
    )
    view.traffic_plot = True
    view.pack(fill="x", pady=4)

    def paint(event):
        dark = getattr(app, "dark", False)
        fg, grid = ("#e3edff", "#354969") if dark else ("#173452", "#d9e5f3")
        view.delete("all")
        w = event.width / scale

        def text(x, y, value, anchor="w", bold=False):
            view.create_text(
                x * scale,
                y * scale,
                text=value,
                fill=fg,
                anchor=anchor,
                font=("Segoe UI", 10 if bold else 9, "bold" if bold else "normal"),
            )

        if not rows:
            text(w / 2, 110, "Waiting for traffic data…", "center")
            return
        if w < 230:
            return
        ceiling, ticks, paths = layout(rows)
        width = w - 58
        for j in range(5):
            y = 60 + 32 * j
            text(39, y, f"{ceiling * (4 - j) / 4:g}", "e")
            view.create_line(
                46 * scale, y * scale, (w - 12) * scale, y * scale, fill=grid
            )
        for x, stamp in ticks:
            text(46 + x * width, 207, stamp, {0: "w", 0.5: "center", 1: "e"}[x])
        for i, (label, color, rate, points) in enumerate(paths):
            x = 8 + i * w / 2
            text(x + 11, 12, label)
            text(x + 11, 34, rate, bold=True)

            def dot(a, b, color=color):
                view.create_oval(
                    (a - 4) * scale,
                    (b - 4) * scale,
                    (a + 4) * scale,
                    (b + 4) * scale,
                    fill=color,
                    outline="",
                )

            dot(x, 12)
            coords = [
                ((46 + a * width) * scale, (60 + b * 128) * scale) for a, b in points
            ]
            if len(coords) > 1:
                view.create_line(
                    *coords, fill=color, width=2.5 * scale, dash=(6, 4) if i else ()
                )
            dot(w - 12, 60 + points[-1][1] * 128)

    view.bind("<Configure>", paint)
    return view
