"""Read-only background monitoring. No print submission or router credentials."""

import secrets
import threading
from concurrent.futures import ThreadPoolExecutor

import printer_mdns
import printer_snmp

INTERVAL = 300


def problems(data):
    alerts = set(data.get("alerts", []))
    result = {}
    if alerts & {"Out of toner", "Supply empty"}:
        result["empty"] = "Toner or supply empty"
    elif "Toner low" in alerts or data.get("percent", 101) <= 20:
        percent = data.get("percent")
        result["low"] = "Low toner or supply" + (
            f" · {percent}%" if percent is not None else ""
        )
    if alerts & {"Paper tray empty", "Out of paper"}:
        result["paper"] = "Out of paper"
    if "Paper jam" in alerts:
        result["jam"] = "Paper jam"
    if "Offline" in alerts:
        result["offline"] = "Printer reports offline"
    return result


class Watch:
    def __init__(self, host):
        self.host = host
        self.known = {}
        self.misses = {}
        self.active = {}
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.worker = None

    def start(self):
        self.worker = threading.Thread(
            target=self.loop, name="Printer status", daemon=True
        )
        self.worker.start()

    def loop(self):
        while not self.stop.is_set():
            try:
                self.poll()
            except Exception:
                # A network or history failure must not stop the next check.
                import logging

                logging.getLogger(__name__).warning("Printer status check failed")
            if self.stop.wait(INTERVAL):
                break

    def poll(self):
        found = printer_mdns.discover(self.host)
        if self.stop.is_set():
            return
        for ip, info in found.items():
            if ip not in self.known and len(self.known) >= 8:
                continue
            self.known[ip] = info["name"]
        hosts = list(self.known)
        if not hosts:
            return
        with ThreadPoolExecutor(max_workers=8) as pool:
            for ip, data in zip(hosts, pool.map(printer_snmp.read, hosts)):
                if self.stop.is_set():
                    return
                self.update(ip, self.known[ip], data, ip in found)

    def update(self, ip, name, data, advertised):
        missed = not data and not advertised
        self.misses[ip] = self.misses.get(ip, 0) + 1 if missed else 0
        if self.misses[ip] == 1:
            return
        status = (
            "Offline or unreachable"
            if missed
            else data.get("state", "SNMP status unavailable")
        )
        faults = problems(data)
        if missed:
            faults["offline"] = status
        with self.lock:
            previous = self.active.get(ip, {})
            # Missing readings cannot establish that a supply fault cleared.
            if "percent" not in data and not faults.keys() & {"low", "empty"}:
                for key in previous.keys() & {"low", "empty"}:
                    faults[key] = previous[key]["detail"]
            if "state" not in data:
                for key in previous.keys() & {"jam", "paper"}:
                    faults.setdefault(key, previous[key]["detail"])
            current = {}
            for kind, detail in faults.items():
                old = previous.get(kind, {})
                ident = old.get("id") if old.get("name") == name else None
                current[kind] = dict(
                    id=ident or secrets.token_hex(12),
                    name=name,
                    detail=detail,
                    ip=ip,
                    kind=kind,
                )
            self.active[ip] = current
        printer_snmp.remember(
            self.host, ip, {"name": name, "snmp": data, "status": status}
        )

    def alerts(self):
        with self.lock:
            return [
                dict(event)
                for events in self.active.values()
                for event in events.values()
            ]


def desktop(app, watch):
    """Deliver nonmodal, non-activating Tk notifications, even when minimized."""
    import tkinter as tk

    seen = set()

    timer = None

    def closed(event):
        if event.widget is app:
            watch.stop.set()
            if timer:
                app.after_cancel(timer)

    app.bind("<Destroy>", closed, add="+")

    def check():
        nonlocal timer
        if watch.stop.is_set():
            return
        events = watch.alerts()
        fresh = [event for event in events if event["id"] not in seen]
        seen.clear()
        seen.update(event["id"] for event in events)
        if fresh:
            window = tk.Toplevel(app)
            window.withdraw()
            window.overrideredirect(True)
            window.attributes("-topmost", True)
            window.configure(bg="#13325b")
            tk.Label(
                window,
                text="MyXiaomiRouter   ·   Printer alert",
                font=("Segoe UI", 11, "bold"),
                bg="#13325b",
                fg="white",
                padx=14,
                pady=8,
            ).pack(anchor="w")
            for event in fresh[:6]:
                tk.Label(
                    window,
                    text=f"{event['name']}   ·   {event['detail']}",
                    wraplength=330,
                    justify="left",
                    bg="#13325b",
                    fg="#ffda94",
                    padx=14,
                    pady=4,
                ).pack(anchor="w")
            tk.Button(window, text="Dismiss", command=window.destroy).pack(
                anchor="e", padx=12, pady=8
            )
            window.geometry("-24-80")
            window.deiconify()
            window.after(15000, window.destroy)
        timer = app.after(5000, check)

    timer = app.after(1000, check)
