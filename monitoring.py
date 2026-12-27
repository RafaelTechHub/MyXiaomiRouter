"""Read-only, process-local telemetry for the shared dashboard."""

import os
import shutil
import sys
import time
from pathlib import Path
from collections import deque

import profiles
import settings as s
import traffic


def size(n):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:.1f} {unit}"
        n /= 1024


def disk_usage(root):
    """Count allocated file blocks, ignoring links and external mounts."""
    if not root.exists() or root.is_symlink():
        return 0
    total = 0
    remaining = 30000
    device = root.stat().st_dev
    for folder, dirs, files in os.walk(root, onerror=raise_io):
        remaining -= len(dirs) + len(files)
        if remaining < 0:
            raise OSError("Too many files")
        dirs[:] = [d for d in dirs if (Path(folder) / d).lstat().st_dev == device]
        for name in files:
            path = Path(folder) / name
            if not path.is_symlink():
                total += path.lstat().st_blocks * 512
    return total


def raise_io(error):
    raise error


def resource_rows():
    if not sys.platform.startswith("linux"):
        return []
    result = []
    try:
        rss = next(
            int(x.split()[1]) * 1024
            for x in Path("/proc/self/status").read_text().splitlines()
            if x.startswith("VmRSS:")
        )
        result.append(("Service RAM (RSS)", size(rss)))
    except (OSError, StopIteration, ValueError):
        pass
    root = Path(__file__).resolve().parent
    state = profiles.location().parent
    try:
        if root == Path("/opt/myxiaomi"):
            result.append(("App files on disk", size(disk_usage(root))))
        result.append(("Profiles and certificates", size(disk_usage(state))))
        disk = shutil.disk_usage(state if state.exists() else root)
        result.append(
            ("Free on shared disk", f"{size(disk.free)} of {size(disk.total)}")
        )
    except OSError:
        result.append(("Storage", "Could not measure all files"))
    return result


def record(samples, status, stamp=None):
    wan = status.get("wan") or {}
    point = (
        time.time() if stamp is None else stamp,
        wan.get("downspeed"),
        wan.get("upspeed"),
    )
    if not traffic.series([point]):
        return False
    if samples and (point[0] - samples[-1][0] > 20 or point[0] < samples[-1][0]):
        samples.clear()
    samples.append(point)
    return True


def live(app):
    ui = app.ui
    samples = app.traffic_samples = deque(maxlen=60)
    if not record(samples, app.data[s.STATUS]):
        return
    card = app.card("Live internet traffic")
    ui.label(
        card,
        "Both directions across the router · 5-second samples · up to 5 minutes",
        10,
        wraplength=520,
    )
    plot = ui.panel(card)
    traffic.render(app, plot, samples)
    if hasattr(ui, "traffic"):
        return
    state = ui.label(card, "", 10)

    def tick():
        if not plot.winfo_exists() or app.current != "Overview":
            return
        if app.busy:
            app.after(1000, tick)
            return

        def read():
            try:
                return app.r.api(s.STATUS)
            except (RuntimeError, ValueError):
                return {}

        def done(status):
            if not plot.winfo_exists():
                return
            if isinstance(status, dict) and record(samples, status):
                ui.clear(plot)
                traffic.render(app, plot, samples)
                state.config(text="")
            else:
                state.config(text="Last reading shown. Waiting for the router…")
            app.after(5000, tick)

        app.run(read, done, "Sampling traffic…")

    app.after(5000, tick)


def report(app):
    from router_health import findings

    rows = findings(app.data)
    if not rows:
        return
    ui = app.ui
    card = app.card("Network health")
    ui.label(card, "Configuration snapshot · Refresh to check again", 10)
    for level, title, detail in rows:
        line = ui.panel(card)
        ui.label(
            line,
            f"{level}   ·   {title}",
            11,
            {"OK": "#107959", "Warning": "#bb4628"}.get(level, "#185bc4"),
            True,
            wraplength=550,
        )
        ui.label(line, detail, 10, wraplength=550, justify="left")


def top_clients(app, devices):
    """Compare recent client rates; LAN traffic may also appear in these counters."""
    import charts
    import html

    rows = []
    for item in devices:
        if not isinstance(item, dict) or str(item.get("online")) != "1":
            continue
        stats = item.get("statistics")
        if not isinstance(stats, dict):
            continue
        values = traffic.series([(0, stats.get("downspeed"), stats.get("upspeed"))])
        if not values:
            continue
        _, down, up = values[0]
        name = html.unescape(
            str(item.get("_alias") or item.get("name") or item.get("oname") or item.get("mac") or "Device")
        )
        rows.append((down + up, name, down, up))
    if not rows:
        return
    rows = sorted(rows, reverse=True)[:5]
    peak = max(rows[0][0], 1)
    card = app.card("Most active devices")
    app.ui.label(
        card,
        "Blue · download     Green · upload     Refresh for a new snapshot.",
        10,
        wraplength=510,
    )

    def paint(width, text, rect):
        for i, (total, name, down, up) in enumerate(rows):
            y = i * 47 + 11
            text(1, y, name[:24], charts.INK, True)
            rate = (
                f"{total / 1e6:.2f} Mbps" if total >= 1e6 else f"{total / 1e3:.1f} kbps"
            )
            text(width - 3, y, rate, charts.MUTED, True, "e")
            rect(0, y + 14, width, 8, charts.PALE)
            rect(0, y + 14, width * down / peak, 8, charts.BLUE)
            rect(width * down / peak, y + 14, width * up / peak, 8, "#0ca889")

    charts.canvas(card, 47 * len(rows), paint)
