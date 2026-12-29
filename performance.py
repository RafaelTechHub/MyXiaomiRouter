"""IPv4 WAN diagnostics shared by the desktop and LAN/Pi clients."""

import math
import socket
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from ipaddress import IPv4Address
from statistics import median
from threading import Event
from time import monotonic

import requests
import adaptive
import charts
import dns_benchmark as bench
import management as mg
import speed_test
from settings import require

PUBLIC = ("1.1.1.1", "8.8.8.8")
SERVER = "speed.cloudflare.com"
PHASES = ("Idle", "Download", "Upload")


@dataclass(frozen=True)
class Stats:
    sent: int
    received: int
    typical: float | None
    p95: float | None
    jitter: float | None

    @property
    def loss(self):
        return 100 * (self.sent - self.received) / self.sent if self.sent else None


def stats(values):
    good = [v for v in values if v is not None]
    diffs = [abs(b-a) for a, b in zip(values, values[1:]) if None not in (a, b)]
    return Stats(len(values), len(good), median(good) if good else None,
                 sorted(good)[math.ceil(.95*len(good))-1] if good else None,
                 sum(diffs)/len(diffs) if diffs else None)


class IPv4Adapter(requests.adapters.HTTPAdapter):
    """Pin the transport address while retaining TLS SNI and certificate validation."""
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, server_hostname=SERVER, assert_hostname=SERVER, **kwargs)


def client(ip):
    session = requests.Session()
    session.trust_env = False
    session.mount("https://", IPv4Adapter())
    session.headers.update({"Host": SERVER, "Accept-Encoding": "identity", "Cache-Control": "no-store"})
    return Pinned(session, ip)


class Pinned:
    def __init__(self, session, ip):
        self.session, self.ip = session, ip

    def request(self, method, url, **kwargs):
        require(url.startswith(speed_test.BASE), "Unexpected speed test destination.")
        return self.session.request(method, url.replace(speed_test.BASE, "https://" + self.ip + "/", 1), **kwargs)

    def close(self):
        self.session.close()


def running(stop):
    if stop.is_set():
        raise InterruptedError


def monitor(host, done, stop):
    samples = []
    while not done.is_set() and not stop.is_set():
        start = monotonic()
        reply = adaptive.ping(host, 1, stop)
        if not done.is_set():
            samples.append(reply.latency if reply.received else None)
        done.wait(max(0, .25 - (monotonic()-start)))
    return stats(samples)


def observe(hosts, stop, action):
    done = Event()
    with ThreadPoolExecutor(len(hosts)) as pool:
        jobs = [pool.submit(monitor, host, done, stop) for host in hosts]
        try:
            speed = action()
        finally:
            done.set()
        running(stop)
        return speed, [job.result() for job in jobs]


def measure(r, wan, check, stop, progress):
    running(stop)
    ip = socket.gethostbyname(SERVER)
    require(IPv4Address(ip).is_global, "No public IPv4 speed test endpoint.")
    hosts = (*PUBLIC, r.host)
    def guard():
        running(stop)
        bench.check_gateway(r.host, (*PUBLIC, ip))
        check()
    guard()
    progress(wan + " · Measuring idle loss and jitter…")
    result = {"Idle": observe(hosts, stop, lambda: stop.wait(10))}
    guard()
    clients = [client(ip) for _ in range(4)]
    try:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda c: speed_test.transfer(c, False, 1024, stop), clients))
            for key, upload, budget in (("Download", False, 90_000_000), ("Upload", True, 36_000_000)):
                guard()
                progress(wan + " · Single connection " + key.lower() + "…")
                result["Single " + key] = speed_test.phase(
                    pool, clients[:1], upload, stop, lambda _: None, 4,
                    16_000_000 if upload else 40_000_000)
                stop.wait(1)
                guard()
                progress(wan + " · " + key + " under load…")
                result[key] = observe(hosts, stop, lambda: speed_test.phase(
                    pool, clients, upload, stop, lambda _: None, 6, budget))
                guard()
                stop.wait(.8)
    finally:
        for c in clients:
            c.close()
    guard()
    return result


def assess(r, mode, stop, progress):
    require(speed_test.RUNNING.acquire(blocking=False), "Another speed test is running.")
    try:
        running(stop)
        live = r.api(mg.MULTI)["multiwan"]
        dual = int(live.get("enable", 0))
        balanced = dual and int(live["policy"]["mode"]) == 0
        require(mode in ("active", "switch", "rules"), "Unknown assessment mode.")
        require(bool(balanced) == (mode == "rules"), "Routing mode changed. Refresh before testing.")
        def one(wan, check):
            return measure(r, wan, check, stop, progress)
        if balanced:
            return adaptive.compare(r, adaptive.configuration(r), progress=progress, stop=stop, assess=one)
        if mode == "switch":
            require(dual, "Dual WAN is disabled.")
        return bench.benchmark(r, PUBLIC, 0, mode == "switch", progress, assess=one, cancelled=stop)
    finally:
        speed_test.RUNNING.release()


def delta(report, phase, idx):
    a, b = report["Idle"][1][idx], report[phase][1][idx]
    if min(a.received, b.received) < 5:
        return None
    return b.typical - a.typical


def advice(report):
    notes = []
    rows = [report[key][1] for key in PHASES]
    if any(x[2].loss or (x[2].typical or 0) > 10 for x in rows):
        notes.append("Local gateway replies were delayed or missing. Retest over Ethernet and check LAN errors before blaming the ISP.")
    if any(not x.received for row in rows for x in row):
        notes.append("Some probes received no replies. ICMP filtering or a short test can hide latency. Repeat before drawing conclusions.")
    if any(all((x.loss or 0) >= 2 and x.sent >= 10 for x in row[:2]) for row in rows):
        notes.append("Both public targets missed replies. Repeat at another time and compare modem error counters and the other WAN.")
    elif any(x.loss for row in rows for x in row[:2]):
        notes.append("Isolated missed replies may reflect ping rate limits. Confirm with a longer run before changing routing.")
    for phase in PHASES[1:]:
        changes = [delta(report, phase, i) for i in range(2)]
        if None in changes:
            notes.append(phase + " bufferbloat estimate is incomplete. Repeat for more samples.")
        elif min(changes) >= 20:
            notes.append(phase + " increased median latency by ≥20 ms on both targets. Check for competing traffic and consider queue management if supported.")
    if any((x.jitter or 0) >= 15 for row in rows for x in row[:2]):
        notes.append("High jitter can disrupt calls. Compare both links during peak hours.")
    if any(0 < report.get("Single " + key, (0,))[0] < report[key][0][0] * .6 for key in PHASES[1:]):
        notes.append("Parallel transfers were much faster than one stream. Retest with a second server before adjusting WAN limits.")
    if not notes:
        notes.append("No strong loss or queueing signal in this sample. Compare throughput with your plan and repeat during busy hours.")
    return notes


def fmt(value, unit="", signed=False):
    if value is None:
        return "—"
    return (f"{value:+.1f}" if signed else f"{value:.1f}") + unit


def bars(parent, entries, unit):
    def paint(width, text, rect):
        scale = max([1] + [v for _, v, _ in entries if v is not None])
        left = 235 if any(str(t).startswith(("WAN1", "WAN2")) for t, _, _ in entries) else 116
        span = max(24, width - left - 114)
        for i, (title, value, color) in enumerate(entries):
            y = 16 + 28*i
            text(3, y, charts.caption(text, title, 14), charts.INK, True)
            rect(left, y-5, span, 10, charts.PALE)
            if value is not None:
                rect(left, y-5, span*value/scale, 10, color)
            text(width-4, y, fmt(value, unit), color, True, "e")
    charts.canvas(parent, len(entries)*28+6, paint)


def display(app, area, reports):
    ui = app.ui
    ui.label(area, "Throughput · four IPv4 transfers", 13, bold=True)
    bars(area, [(wan + " " + label, row[key][0][0], color)
                for wan, row in sorted(reports.items())
                for key, label, color in (("Download", "down", charts.BLUE), ("Upload", "up", "#078178"))], " Mbps")
    for wan, report in sorted(reports.items()):
        if "Single Download" in report:
            ui.label(area, wan + " · One connection: " + fmt(report["Single Download"][0], " Mbps down") +
                     " / " + fmt(report["Single Upload"][0], " Mbps up"), 11, bold=True)

        ui.label(area, wan + " · Bufferbloat and jitter", 13, bold=True)
        ui.label(area, "Median round-trip time to Cloudflare and Google. Added delay compares each loaded phase with idle.", 10, wraplength=540)
        bars(area, [(key + " · " + label, report[key][1][i].typical, color)
                    for key in PHASES for i, label, color in ((0, "CF", charts.BLUE), (1, "G", "#078178"))], " ms")
        rows = []
        for key in PHASES:
            for i, sample in enumerate(report[key][1]):
                rows.append((key, ("Cloudflare", "Google", "Router")[i],
                             f"{sample.received}/{sample.sent}", fmt(sample.loss, "%"),
                             fmt(sample.typical), fmt(sample.p95), fmt(sample.jitter),
                             fmt(delta(report, key, i), signed=True) if key != "Idle" else "—"))
        app.table(("Phase", "Target", "Replies", "Loss", "Median", "P95", "Jitter", "Added"), rows, parent=area)
        ui.label(area, "Times in ms. Added delay requires five replies in each phase. Jitter is the mean change between consecutive replies.", 10, wraplength=540)
        ui.label(area, "Jitter · Cloudflare and Google", 11, bold=True)
        bars(area, [(key + " · " + label, report[key][1][i].jitter, color)
                    for key in PHASES for i, label, color in ((0, "CF", charts.BLUE), (1, "G", "#078178"))], " ms")
        ui.label(area, "Missed replies · Cloudflare and Google", 11, bold=True)
        bars(area, [(key + " · " + label, report[key][1][i].loss, color)
                    for key in PHASES for i, label, color in ((0, "CF", charts.BLUE), (1, "G", "#078178"))], "%")
        for note in advice(report):
            ui.label(area, "• " + note, 11, wraplength=540, justify="left")
    ui.label(area, "Short synthetic test from the app host. A slow server, Wi-Fi or other traffic may limit speed. Results do not prove an ISP fault.", 10, wraplength=540)


def render(app, parent):
    ui = app.ui
    multi = app.data.get(mg.MULTI, {}).get("multiwan", {})
    if "enable" not in multi:
        return
    enabled = str(multi["enable"]) == "1"
    balanced = enabled and str(multi.get("policy", {}).get("mode")) == "0"
    ui.label(parent, "WAN performance assessment", 13, bold=True)
    ui.label(parent, "Compare speed, packet loss, jitter and loaded latency. Tests run sequentially on the computer hosting this app.", 10, wraplength=540)
    buttons = ui.panel(parent)
    area = ui.panel(parent)

    def start(mode):
        if app.busy:
            return
        if app.balance:
            ui.messagebox.showwarning("Assessment", "Stop automatic balancing before measuring.")
            return
        warning = {
            "active": "Only the current WAN will be tested. No router settings change.",
            "switch": "Temporarily switches the preferred WAN for ALL devices. Connections may drop. The app will attempt to restore and verify your original preference.",
            "rules": "Temporarily routes this host through each WAN, checks public exits via ipify and removes the temporary rule. Host connections may drop.",
        }[mode]
        if not ui.messagebox.askokcancel("Run WAN assessment?",
                warning + "\n\nUses up to about 560 MB per WAN with Cloudflare and pings Cloudflare, Google and the router. Keep the app open until finished.",
                default="cancel"):
            return
        ui.clear(area)
        status = ui.label(area, "Verifying routing…", 11, bold=True)
        stop = Event()
        finished = Event()
        messages = []
        ui.button(ui.panel(area), "Stop test", stop.set, False)

        def poll():
            if finished.is_set() or not status.winfo_exists():
                return
            if messages:
                status.config(text=messages[-1])
            app.after(350, poll)

        def task():
            try:
                return assess(app.r, mode, stop, messages.append), ""
            except InterruptedError:
                return {}, "Assessment stopped. No incomplete scores displayed."
            except (requests.RequestException, OSError):
                return {}, "Network measurement failed. Verify connectivity and routing before retrying."
            except (ValueError, RuntimeError) as exc:
                return {}, str(exc)
            except Exception:
                return {}, "Unexpected response. Check Multi-WAN settings before retrying."
            finally:
                finished.set()

        def done(result):
            ui.clear(area)
            reports, error = result
            if error:
                ui.label(area, error, 11, wraplength=540)
            else:
                if mode != "active":
                    ui.label(area, "Original routing verified.", 11, bold=True)
                display(app, area, reports)

        app.run(task, done, "Assessing WAN performance…")
        poll()

    if not balanced:
        ui.button(buttons, "Assess active WAN", lambda: start("active"), False, "left")
    if enabled:
        ui.button(buttons, "Compare WAN1 and WAN2", lambda: start("rules" if balanced else "switch"))
