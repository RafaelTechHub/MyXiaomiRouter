"""Explicit, bounded health tests. Passive sampling never changes a route."""
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from threading import Event
from time import time

import requests
import adaptive
import dns_benchmark as bench
import health_history
import health_monitor
import management as mg
import native_wan
import settings as s
import speed_test

TARGETS = ("1.1.1.1", "8.8.8.8")


def reachable(ip):
    # No DNS or proxy dependency. Validate the HTTPS identity and response.
    url = ("https://1.1.1.1/cdn-cgi/trace" if ip == TARGETS[0]
           else "https://8.8.8.8/resolve?name=example.com&type=A")
    try:
        with requests.Session() as session:
            session.trust_env = False
            with session.get(url, timeout=(3, 4), allow_redirects=False) as response:
                if response.status_code != 200:
                    return False
                if ip == TARGETS[0]:
                    return "ip=" in response.text and "colo=" in response.text
                return response.json().get("Status") == 0
    except (requests.RequestException, ValueError, AttributeError):
        return False


def aggregate(samples, https, diagnostic):
    replies = sum(v.received for v in samples)
    sent = sum(v.sent for v in samples)
    valid = [v.latency for v in samples if v.received]
    jitter = [v.jitter for v in samples if v.received >= 2]
    available = None
    if https:
        available = True
    elif not replies and diagnostic in ("Internet access error", "Gateway unreachable", "Cable disconnected"):
        available = False
    return dict(available=available, stamp=int(time()),
                loss=100 * (sent - replies) / sent if sent else None,
                latency=median(valid) if valid else None,
                jitter=median(jitter) if jitter else None)


def measure(r, wan, check, stop):
    check()
    bench.check_gateway(r.host, TARGETS)
    with ThreadPoolExecutor(max_workers=5) as pool:
        tests = [pool.submit(reachable, ip) for ip in TARGETS]
        local = pool.submit(adaptive.ping, r.host, 10, stop)
        echoes = [pool.submit(adaptive.ping, ip, 10, stop) for ip in TARGETS]
        samples = [job.result() for job in echoes]
        https = any(job.result() for job in tests)
        s.require(local.result().received == 10,
                  "Local router ping lost replies. Check Wi-Fi or Ethernet before attributing loss to a WAN.")
    check()
    if stop.is_set():
        raise InterruptedError("Measurement cancelled.")
    try:
        diagnostic = None if https else mg.diagnose(r).get(wan)
    except (KeyError, ValueError, RuntimeError, TypeError):
        diagnostic = None
    return aggregate(samples, https, diagnostic)


def mode_for(state, both):
    if not both:
        s.require(not int(state["enable"]) or int(state["policy"]["mode"]) in (1,2),
                  "A balanced connection requires measuring both WANs.")
        return "active"
    s.require(int(state["enable"]), "Enable dual WAN before measuring both links.")
    return "rules" if int(state["policy"]["mode"]) == 0 else "switch"


def measure_routes(r, mode, progress=lambda msg: None):
    s.require(speed_test.RUNNING.acquire(blocking=False), "Another speed test is running.")
    try:
        stop = Event()
        original = r.api(mg.MULTI)["multiwan"]
        expected = mg.dual_configuration(original)
        s.require(mode == mode_for(original, mode != "active"), "Routing mode changed. Refresh before testing.")
        paths = [s.WAN, mg.WAN2] if int(original["enable"]) else [s.WAN]
        before = {key: bench.config(r.api(key)["info"]) for key in paths}

        def one(wan, check):
            return measure(r, wan, check, stop)

        if mode == "rules":
            result = adaptive.compare(r, expected, progress=progress, stop=stop, assess=one)
        else:
            result = bench.benchmark(r, TARGETS, 0, mode == "switch", progress,
                                     assess=one, cancelled=stop)
        current = r.api(mg.MULTI)["multiwan"]
        s.require(mg.dual_configuration(current) == expected and
                  all(bench.config(r.api(key)["info"]) == before[key] for key in paths),
                  "WAN configuration changed. Check routing, connection types and DNS before retrying.")
        return result
    finally:
        speed_test.RUNNING.release()


def run_ui(app, both=True):
    if app.busy:
        return
    ui = app.ui
    if app.balance:
        ui.messagebox.showwarning("Internet quality", "Stop automatic balancing before measuring.")
        return
    mode = mode_for(app.data[mg.MULTI]["multiwan"], both)
    warning = {
        "active": "Test the current WAN without changing routing.",
        "rules": "Temporarily route this host over each WAN, check public exits with ipify and remove the test rule. Host connections may drop.",
        "switch": "Temporarily switch WAN preference for ALL devices. Connections may drop. The app will attempt to restore and verify the original policy.",
    }[mode]
    if not ui.messagebox.askokcancel("Measure internet quality?",
            warning + "\n\nSends HTTPS checks and 10 IPv4 pings each to the router, Cloudflare and Google per link from the app host. Keep the app open until finished.",
            default="cancel"):
        return

    def work():
        results = measure_routes(app.r, mode)
        snapshot = health_monitor.sample(app.r, lambda: True)
        s.require(s.WAN in snapshot, "Could not refresh WAN status after testing.")
        health_history.record(app.r.host, {**snapshot, "_quality": results})

    def done(_):
        app.show("Network health")
    app.run(work, done, "Measuring internet quality · keep the app open…")


def automatic(r, data, allowed):
    """Only read Xiaomi status and the current path. Never invoke a switch or rule helper."""
    if not s.validated(data) or not allowed() or not speed_test.RUNNING.acquire(False):
        return
    try:
        state = data[mg.MULTI]["multiwan"]
        if not health_history.automatic(r.host, claim=True):
            return
        dual = bool(int(state["enable"]))
        names = ("WAN1", "WAN2") if dual else ("WAN1",)
        complete = {k for k, row in native_wan.detect(data, time()).items() if row["jitter"] is not None}
        if complete.issuperset(names):
            return
        down = {"Internet access error", "Gateway unreachable", "Cable disconnected"}
        report = mg.diagnose(r)
        repeat = {}
        if any(report.get(k) in down for k in names) and allowed():
            repeat = mg.diagnose(r)
        readings = {}
        for name in names:
            if report.get(name) == "Online" or (report.get(name) in down and repeat.get(name) in down):
                readings[name] = dict(router_only=True, available=report[name] == "Online", stamp=int(time()))
        data["_quality"] = readings
        if not allowed() or (dual and int(state["policy"]["mode"]) not in (1, 2)):
            return
        target = bench.active_wan(state["policy"]) if dual else "WAN1"
        if target not in names or target in complete:
            return
        expected = mg.dual_configuration(state)

        def verify():
            s.require(allowed(), "Session busy or ended.")
            actual, current = bench.route(r)
            s.require(actual == target and mg.dual_configuration(current["multiwan"]) == expected,
                      "Active path changed.")
            bench.check_gateway(r.host, TARGETS)

        try:
            result = measure(r, target, verify, Event())
            verify()
            if result["available"] is not None or target not in readings:
                readings[target] = result
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            # A VPN, route change or missing ping permission cannot invalidate
            # the independent observations made by the router itself.
            pass
    finally:
        speed_test.RUNNING.release()
