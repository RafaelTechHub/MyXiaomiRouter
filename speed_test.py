"""Measure application-layer goodput from the machine running the app."""

from concurrent.futures import ThreadPoolExecutor
import secrets
from statistics import median
from threading import Event, Lock
from time import monotonic

import requests

BASE = "https://speed.cloudflare.com/"
RUNNING = Lock()


def transfer(client, upload, size, stop):
    if stop.is_set():
        raise InterruptedError
    path = "__up" if upload else f"__down?bytes={size}&nonce={secrets.token_hex(8)}"
    deadline = monotonic() + 20
    with client.request(
        "POST" if upload else "GET",
        BASE + path,
        data=bytes(size) if upload else None,
        stream=True,
        allow_redirects=False,
        timeout=(4, 8),
    ) as response:
        if (
            response.status_code != 200
            or response.headers.get("Content-Encoding", "identity") != "identity"
        ):
            raise ValueError("Unexpected speed test response.")
        mime = response.headers.get("Content-Type", "").split(";")[0]
        if (not upload and mime != "application/octet-stream") or (
            upload and mime not in ("text/plain", "application/octet-stream")
        ):
            raise ValueError("Unexpected speed test content.")
        received = 0
        for block in response.iter_content(128 * 1024):
            if stop.is_set():
                raise InterruptedError
            if monotonic() > deadline:
                raise ValueError("Transfer timed out.")
            received += len(block)
            if received > (4096 if upload else size):
                raise ValueError("Unexpected transfer size.")
        if not upload and received != size:
            raise ValueError("Incomplete speed test download.")
        return size


def phase(pool, clients, upload, stop, progress, seconds, budget):
    start = monotonic()

    def worker(client):
        count = 0
        block = 500_000 if upload else 1_000_000
        while count < budget and (not count or monotonic() - start < seconds):
            before = monotonic()
            count += transfer(client, upload, min(block, budget - count), stop)
            elapsed = monotonic() - before
            if elapsed < 0.55:
                block = min(block * 2, 4_000_000 if upload else 8_000_000)
            elif elapsed > 1.5:
                block = max(125000, block // 2)
        return count

    progress("Measuring upload…" if upload else "Measuring download…")
    tasks = [pool.submit(worker, client) for client in clients]
    try:
        total = sum(t.result() for t in tasks)
    except Exception:
        stop.set()
        raise
    elapsed = monotonic() - start
    if total <= 0 or elapsed <= 0:
        raise ValueError("No valid speed samples.")
    return total * 8 / elapsed / 1_000_000, total, elapsed


def measure(stop, progress, seconds=6, limits=(100_000_000, 40_000_000)):
    if not RUNNING.acquire(blocking=False):
        return {"error": "Another speed test is running on this host."}
    clients = []
    result = {}
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for _ in range(4):
                client = requests.Session()
                clients.append(client)
                client.trust_env = False
                client.headers.update(
                    {"Accept-Encoding": "identity", "Cache-Control": "no-store"}
                )
            progress("Connecting to Cloudflare…")
            list(pool.map(lambda c: transfer(c, False, 1024, stop), clients))
            times = []
            for _ in range(5):
                start = monotonic()
                transfer(clients[0], False, 256, stop)
                times.append(1000 * (monotonic() - start))
            result["latency"] = median(times)
            result["variation"] = sum(abs(a - b) for a, b in zip(times, times[1:])) / 4
            for i, key in enumerate(("Download", "Upload")):
                result[key] = phase(
                    pool, clients, bool(i), stop, progress, seconds, limits[i]
                )
    except InterruptedError:
        result["error"] = "Test stopped. Only completed measurements are shown."
    except (requests.RequestException, ValueError):
        result["error"] = (
            "Transfer failed or returned unexpected data. Check internet access and try again."
        )
    finally:
        for client in clients:
            client.close()
        RUNNING.release()
    return result


def render(app, parent):
    ui = app.ui
    import management as mg
    import dns_benchmark as bench
    policy = getattr(app, "data", {}).get(mg.MULTI, {})
    if isinstance(policy, dict) and policy.get("multiwan"):
        context = bench.router_policy(policy)
        if "Load balancing" in context:
            context += " · WAN1 / WAN2"
        ui.label(parent, context, 10, wraplength=560)
    controls = ui.panel(parent)
    output = ui.panel(parent)

    def start():
        if app.busy or not ui.messagebox.askokcancel(
            "Run speed test?",
            "Measure the connection from the computer running MyXiaomiRouter to Cloudflare over four HTTPS connections? This can use about 560 MB of test data and temporarily slow other devices. No settings change.",
            default="cancel",
        ):
            return
        ui.clear(output)
        stop = Event()
        status = ui.label(output, "Starting speed test…", 11, bold=True)
        cancel = ui.button(ui.panel(output), "Stop test", stop.set, False)
        messages = []

        def poll():
            if not cancel.winfo_exists():
                return
            if messages:
                status.config(text=messages[-1])
            app.after(300, poll)

        def done(result):
            ui.clear(output)
            if result.get("error"):
                ui.label(output, result["error"], 10, wraplength=510)
            for key in ("Download", "Upload"):
                if key in result:
                    mbps, n, elapsed = result[key]
                    ui.label(output, f"{key}   {mbps:.2f} Mbps", 15, "#185bc4", True)
                    ui.label(output, f"{n / 1e6:.1f} MB in {elapsed:.2f} seconds", 10)
            if "latency" in result:
                ui.label(
                    output,
                    f"Median HTTPS latency  {result['latency']:.1f} ms    ·    Variation  {result['variation']:.1f} ms",
                    10,
                )
            ui.label(
                output,
                "Host to Cloudflare · combined throughput over the current route. This does not isolate individual WANs.",
                10,
                wraplength=500,
                justify="left",
            )

        app.run(lambda: measure(stop, messages.append), done, "Speed test in progress…")
        poll()

    ui.button(controls, "Run speed test", start)
