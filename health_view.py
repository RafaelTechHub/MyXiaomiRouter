"""Shared desktop and LAN diagnostics with opt-in WAN measurements."""

import sqlite3
from datetime import datetime

import charts
import health_history
import management as mg
import settings as s


WINDOWS = {1: "24 hours", 7: "7 days", 30: "30 days"}
RETENTION = {**WINDOWS, 90: "90 days"}
SERIES = ("Network", "WAN1", "WAN2")


def timestamp(seconds):
    return datetime.fromtimestamp(seconds).strftime("%d %b %H:%M")


def score_sources(report):
    """Label current scores independently when only one path was tested."""
    scores = report["scores"]
    measured = {wan for wan, item in report["quality"].items() if item["measured"]}
    wan_count = 2 if report["dual"] else 1
    sources = {}
    for key in SERIES:
        if scores[key] is None:
            sources[key] = "Score unavailable"
        elif key == "Network" and len(measured) == 1 and wan_count == 2:
            sources[key] = "Mixed · one measured link"
        elif key in measured or (key == "Network" and measured):
            sources[key] = "Measured quality"
        else:
            sources[key] = "IPv4 readiness only"
    return sources


def plot(parent, scores, buckets, days, sources):
    """One column per time bucket. Keep zero distinct from missing data."""
    def paint(width, text, rect):
        margin = 10
        span = width - 2 * margin
        step = span / max(1, len(buckets))
        for i, key in enumerate(SERIES):
            y = 4 + i * 104
            score = scores[key]
            text(margin, y + 10, charts.caption(text, key, 14 if width < 410 else 30), charts.INK, True)
            text(width - margin, y + 10, "No data" if score is None else f"{score} / 100",
                 charts.MUTED if score is None else charts.INK, True, "e")
            text(margin, y + 29, sources[key], charts.MUTED)
            for j, row in enumerate(buckets):
                x = margin + step * j
                w = max(2, step - 2)
                value = row[i + 1]
                rect(x, y + 45, w, 45, "#eef3fb")
                if value is None:
                    rect(x + w * .25, y + 66, w * .5, 2, "#8fa3bb")
                else:
                    height = max(3, value * .45)
                    color = charts.BLUE if value >= 90 else "#c47813" if value > 0 else charts.RED
                    rect(x, y + 90 - height, w, height, color)
        text(margin, 324, WINDOWS[days] + " ago", charts.MUTED)
        text(width - margin, 324, "Now", charts.MUTED, False, "e")
    if hasattr(parent, "chart"):
        parent.chart(340, paint, responsive=True)
    else:
        charts.canvas(parent, 340, paint)


def measurements(app, report):
    ui = app.ui
    card = app.card("Internet quality")
    dual = report["dual"]
    raw = app.data.get(mg.MULTI)
    multi = raw.get("multiwan") if isinstance(raw, dict) else None
    multi = multi if isinstance(multi, dict) else {}
    enabled = str(multi.get("enable")) == "1"
    policy = multi.get("policy")
    mode = str(policy.get("mode")) if isinstance(policy, dict) else ""
    balanced = enabled and mode == "0"
    if s.validated(app.data):
        enabled_auto = health_history.automatic(app.r.host)
        def toggle():
            health_history.automatic(app.r.host, not enabled_auto)
            app.show("Network health")
        ui.button(ui.panel(card), "Pause automatic checks" if enabled_auto else "Resume automatic checks",
                  toggle, False, "left")
        ui.label(card, "Every ~4 min while signed in · router availability for each WAN. "
                 "Google and Cloudflare probes follow the active route only. No switching or rules."
                 if enabled_auto else "Automatic internet checks paused. Local readiness monitoring continues.",
                 10, wraplength=540)
    for wan in SERIES[1:]:
        if wan == "WAN2" and not (dual or enabled or wan in report["quality"] or wan in report.get("native", {})):
            continue
        native = report.get("native", {}).get(wan)
        if native:
            jitter = native["jitter"]
            detail = "Jitter unavailable" if jitter is None else f"Jitter {jitter:.1f} ms"
            ui.label(card, f"{wan} · Native WAN monitoring", 11, charts.INK, True, wraplength=530)
            ui.label(card, f"Loss {native['loss']:.1f}% · Latency {native['latency']:.1f} ms · {detail}",
                     10, wraplength=530)
        else:
            ui.label(card, f"{wan} · No fresh native metrics · using standard checks",
                     10, charts.MUTED, wraplength=530)
        item = report["quality"].get(wan)
        if item and item.get("native"):
            ui.label(card, "Score source · Router tracker", 10, wraplength=530)
            continue
        if not item:
            ui.label(card, f"{wan}   ·   Internet unmeasured", 11, charts.MUTED, True, wraplength=530)
            continue
        status = {True: "Internet reachable", False: "Internet unreachable", None: "Inconclusive"}[item["available"]]
        if item.get("router_only"):
            status = "Router reports online" if item["available"] else "Router reports offline"
        clock = datetime.fromtimestamp(item["stamp"]).strftime("%H:%M")
        ui.label(card, f"{wan}   ·   {status}   ·   {clock}", 11,
                 charts.RED if item["available"] is False else charts.INK, True, wraplength=530)
        if item.get("router_only"):
            ui.label(card, "Availability only · no isolated performance sample", 10, wraplength=530)
            continue
        metrics = []
        for title, key, unit in (("Packet loss", "loss", "%"), ("Latency", "latency", " ms"),
                                 ("Jitter", "jitter", " ms")):
            value = item.get(key)
            metrics.append(title + " " + ("—" if value is None else f"{value:.1f}{unit}"))
        ui.label(card, "  ·  ".join(metrics), 10, wraplength=530)
    if (not s.validated(app.data) or s.WAN not in app.data
            or str(multi.get("enable")) not in ("0", "1")
            or (enabled and (mg.WAN2 not in app.data or mode not in ("0", "1", "2")))):
        ui.label(card, "No verified test route. Refresh Internet settings to check support.", 10, wraplength=530)
        return

    def probe(both):
        import quality_probe
        quality_probe.run_ui(app, both=both)

    ui.label(card, "Measured quality affects scores for up to five minutes. Select a time range to refresh.",
             10, wraplength=530)
    buttons = ui.panel(card)
    if not balanced:
        ui.button(buttons, "Measure active WAN", lambda: probe(False), True, "left")
    if enabled:
        ui.button(buttons, "Measure both WANs", lambda: probe(True), balanced, "left")
        ui.label(card, "Testing both links may temporarily change routing. Review the confirmation before starting.",
                 10, wraplength=530)


def render(app):
    ui = app.ui
    host = app.r.host
    days = getattr(app, "health_days", 1)
    try:
        report = health_history.report(host, days)
    except (sqlite3.Error, OSError, ValueError):
        ui.label(app.card("History unavailable"),
                 "Check permissions and free space in the app data folder, then refresh.", wraplength=530)
        return

    def show(period):
        app.health_days = period
        app.show("Network health")

    measurements(app, report)
    card = app.card("Health scores")
    buttons = ui.panel(card)
    for period, name in WINDOWS.items():
        ui.button(buttons, name, lambda n=period: show(n), period == days, "left")
    latest = report["latest"]
    note = f"Last sample {timestamp(latest)}" if latest is not None else "Waiting for the first sample"
    ui.label(card, f"{note}   ·   {report['samples']} samples   ·   Host time", 10, wraplength=540)
    plot(card, report["scores"], report["buckets"], days, score_sources(report))
    ui.label(card, "Readiness checks the link, IPv4 address, gateway and DNS. Fresh tests adjust scores for availability, loss, latency and jitter. Dual WAN averages both links.",
             10, wraplength=540)
    ui.label(card, "Bars average the scores recorded in each interval, including readiness-only samples. A dash means no data. A red baseline means zero. Select a period to refresh.",
             10, wraplength=540)

    advice = app.card("Diagnostics")
    if not report["diagnoses"]:
        ui.label(advice, "No diagnostic findings for the available data.", wraplength=540)
    for confidence, title, action in report["diagnoses"]:
        ui.label(advice, f"{title}   ·   {confidence} confidence", 11, charts.BLUE, True, wraplength=530)
        ui.label(advice, action, wraplength=530)
    if "Internet" in app.links:
        ui.button(ui.panel(advice), "Review Internet", lambda: app.show("Internet"), False)

    events = app.card("Outage timeline")
    ui.label(events, "Up to 40 recent events. Monitoring gaps do not count as outages.", 10, wraplength=530)
    if not report["timeline"]:
        ui.label(events, "No events recorded in this period.")
    for when, label, detail in report["timeline"]:
        ui.label(events, f"{timestamp(when)}   ·   {label}", 11, charts.BLUE, True, wraplength=530)
        ui.label(events, detail, wraplength=530)

    storage = app.card("Local history")
    ui.label(storage, f"Saved on this host for router {host}. Shortening retention deletes older samples.",
             10, wraplength=530)
    current = report["retention"]
    duration = ui.field(storage, "Keep samples for", RETENTION[current], list(RETENTION.values()))

    def save():
        keep = next((n for n, title in RETENTION.items() if duration.get() == title), None)
        if keep is None or keep == current:
            return
        if not ui.messagebox.askokcancel(
                "Change local history", f"Keep {RETENTION[keep]} of history for {host}? "
                "Samples outside that period will be permanently removed.", default="cancel"):
            return
        try:
            health_history.set_retention(host, keep)
        except (sqlite3.Error, OSError, ValueError):
            ui.messagebox.showwarning("Local history", "Could not save retention. Check the app data folder.")
            return
        show(days)

    ui.button(ui.panel(storage), "Save retention", save)
