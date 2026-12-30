"""Shared desktop and LAN diagnostics. Only local retention is editable here."""

import sqlite3
from datetime import datetime

import charts
import health_history


WINDOWS = {1: "24 hours", 7: "7 days", 30: "30 days"}
RETENTION = {**WINDOWS, 90: "90 days"}
SERIES = ("Network", "WAN1", "WAN2")


def timestamp(seconds):
    return datetime.fromtimestamp(seconds).strftime("%d %b %H:%M")


def plot(parent, scores, buckets, days):
    """One column per time bucket. Keep zero distinct from missing data."""
    def paint(width, text, rect):
        margin = 10
        span = width - 2 * margin
        step = span / max(1, len(buckets))
        for i, key in enumerate(SERIES):
            y = 4 + i * 86
            score = scores[key]
            text(margin, y + 10, charts.caption(text, key, 14 if width < 410 else 30), charts.INK, True)
            text(width - margin, y + 10, "No data" if score is None else f"{score} / 100",
                 charts.MUTED if score is None else charts.INK, True, "e")
            for j, row in enumerate(buckets):
                x = margin + step * j
                w = max(2, step - 2)
                value = row[i + 1]
                rect(x, y + 27, w, 45, "#eef3fb")
                if value is None:
                    rect(x + w * .25, y + 48, w * .5, 2, "#8fa3bb")
                else:
                    height = max(3, value * .45)
                    color = charts.BLUE if value >= 90 else "#c47813" if value > 0 else charts.RED
                    rect(x, y + 72 - height, w, height, color)
        text(margin, 270, WINDOWS[days] + " ago", charts.MUTED)
        text(width - margin, 270, "Now", charts.MUTED, False, "e")
    if hasattr(parent, "chart"):
        parent.chart(286, paint, responsive=True)
    else:
        charts.canvas(parent, 286, paint)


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

    card = app.card("IPv4 readiness")
    buttons = ui.panel(card)
    for period, name in WINDOWS.items():
        ui.button(buttons, name, lambda n=period: show(n), period == days, "left")
    latest = report["latest"]
    note = f"Last sample {timestamp(latest)}" if latest is not None else "Waiting for the first sample"
    ui.label(card, f"{note}   ·   {report['samples']} samples   ·   Host time", 10, wraplength=540)
    plot(card, report["scores"], report["buckets"], days)
    ui.label(card, "Link 40 + IPv4 address 35 + gateway 10 + DNS 15. Dual WAN uses the mean of both links. Even 100 cannot confirm internet access.",
             10, wraplength=540)
    ui.label(card, "Each bar averages one interval. A dash means no data. A red baseline means zero. Select a period again to refresh the graph.",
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
