"""Guided RN02 failover observation. Never disconnect an ISP or change DNS."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event
from time import monotonic, sleep

import dns_benchmark as bench
import management as mg
from settings import require


@dataclass(frozen=True)
class Point:
    second: int
    phase: str
    wan1: bool
    wan2: bool
    dns: bool
    web: bool


class Controls:
    def __init__(self):
        self.paused = Event()
        self.resumed = Event()
        self.stop = Event()


def web_check():
    # Use a new IPv4 connection each time, without a proxy or curl configuration.
    exe = (
        "/usr/bin/curl"
        if os.name == "posix"
        else os.path.join(os.environ["SystemRoot"], "System32", "curl.exe")
    )
    try:
        reply = subprocess.run(
            [
                exe,
                "-q",
                "-4",
                "--noproxy",
                "*",
                "-s",
                "-I",
                "--max-time",
                "3",
                "-o",
                os.devnull,
                "-w",
                "%{http_code}",
                "https://www.microsoft.com/",
            ],
            check=False,
            capture_output=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return reply.returncode == 0 and reply.stdout[:1] in (b"2", b"3")
    except (OSError, subprocess.TimeoutExpired):
        return False


def sample(r, start, phase):
    bench.check_gateway(r.host, ["8.8.8.8"])
    with ThreadPoolExecutor(max_workers=2) as jobs:
        web = jobs.submit(web_check)
        dns = jobs.submit(bench.probe, "8.8.8.8", "www.microsoft.com.")
        links = [int(r.api(k)["info"]["link"]) == 1 for k in bench.PATHS.values()]
    return Point(
        round(monotonic() - start),
        phase,
        *links,
        dns.result() is not None,
        web.result(),
    )


def verdict(points, health):
    if any(not x.wan1 or not x.wan2 for x in points):
        return "Inconclusive • Ethernet link lost. This test requires both cables connected."
    if health.get("WAN2") != "Online" or health.get("WAN1") not in (
        mg.ERRORS[5],
        mg.ERRORS[10],
        mg.ERRORS[19],
    ):
        return (
            "Inconclusive • Xiaomi did not confirm WAN1 internet loss with WAN2 online."
        )
    if len(points) < 3:
        return "Inconclusive • Too few samples during the confirmed outage."
    if all(x.web and x.dns for x in points[-3:]):
        if all(x.web and x.dns for x in points):
            return "Service stayed available • All sampled DNS and HTTPS requests succeeded while WAN1 was down."
        return "Service recovered • DNS and HTTPS succeeded in the last three outage samples after earlier failures."
    if not any(x.web for x in points):
        return "No web access observed during the WAN1 outage."
    return "Intermittent connectivity • DNS or HTTPS failed in the last three outage samples."


def run(r, expected, control, emit):
    start = monotonic()
    initial = r.api(mg.MULTI)
    state = initial["multiwan"]
    original = mg.dual_configuration(state)
    require(
        original == expected and original[0],
        "Dual WAN changed or is disabled. Refresh first.",
    )
    require(original[1] in (0, 1, 2), "Unsupported routing mode.")
    require(
        mg.mac(r.client_mac) not in mg.policy_state(r.api(mg.RULES)),
        "The app host has a device routing rule. The test cannot isolate failover.",
    )
    if original[1]:
        active = "WAN" + str(original[1])
        require(
            bench.active_wan(state["policy"]) == active,
            "The preferred WAN must be active before testing.",
        )
        ports = r.api(mg.PORTS)

        def plan(mode):
            return mg.dual(
                state,
                ports,
                True,
                next(k for k, v in mg.MODES.items() if v == mode),
                dict(original[2])["WAN2"],
                *original[3],
            )

        target, restore = plan(0), plan(original[1])
        require(mg.dual_matches(initial, restore), "Port assignments changed.")
    temporary = (1, 0, *original[2:])

    def take(phase):
        point = sample(r, start, phase)
        emit("point", point)
        return point

    def healthy(p):
        return p.wan1 and p.wan2 and p.web and p.dns

    emit("step", "Checking both lines. Keep WAN1 online.")
    require(
        healthy(take("Baseline")),
        "Baseline failed. Check Ethernet, DNS and internet access.",
    )
    if control.stop.is_set():
        return "Cancelled before changing the policy."
    if not original[1]:
        health = mg.diagnose(r)
        require(
            all(health.get(x) == "Online" for x in bench.PATHS),
            "Both WANs must be online.",
        )
    changed = False
    points = []
    try:
        if original[1]:
            emit("step", "Preparing load balancing. Keep both lines online.")
            captured = mg.google_targets(r, state)
            changed = True
            mg.save_dual(r, target, initial, captured=captured)
        for _ in range(8):
            if control.stop.wait(2):
                return "Test stopped."
            current = mg.dual_configuration(r.api(mg.MULTI)["multiwan"])
            if current == temporary and healthy(take("Baseline")):
                break
        else:
            raise RuntimeError("Load balancing did not stabilize. Test cancelled.")
        emit(
            "pause",
            "Pause WAN1 internet upstream now. Keep both Ethernet links and the modem powered. Then click ‘WAN1 paused’.",
        )
        until = monotonic() + 90
        while not control.paused.is_set():
            if control.stop.wait(0.2) or monotonic() > until:
                return "No outage confirmed. Test stopped."
        if control.stop.is_set():
            return "Test stopped."
        emit(
            "measure",
            "Measuring IPv4 access. Resume upstream service any time, then click ‘WAN1 resumed’.",
        )
        until = monotonic() + 45
        health = {}
        while (
            monotonic() < until
            and not control.stop.is_set()
            and not control.resumed.is_set()
        ):
            point = take("Outage")
            if control.resumed.is_set():
                break
            points.append(point)
            if not point.wan1 or not point.wan2:
                break
            if len(points) == 2:
                emit(
                    "step",
                    "Checking Xiaomi uplink diagnostics. You can resume service at any time.",
                )
                health = mg.diagnose(r)
                if control.resumed.is_set():
                    health = {}
                emit("health", health)
                emit(
                    "step",
                    "Continue observing. Resume WAN1 within 45 seconds of pausing it, even if the app is waiting.",
                )
            if control.stop.wait(1.5):
                break
        emit("resume", "Restore WAN1 internet now, then click ‘WAN1 resumed’.")
        until = monotonic() + 60
        while (
            not control.resumed.is_set()
            and not control.stop.is_set()
            and monotonic() < until
        ):
            control.stop.wait(0.25)
        if control.stop.is_set():
            return "Stopped. Restore upstream service if still paused."
        require(
            control.resumed.is_set(),
            "Upstream restoration was not confirmed. Resume WAN1 service now.",
        )
        require(
            mg.dual_configuration(r.api(mg.MULTI)["multiwan"]) == temporary,
            "Routing changed during the test. Discarding results.",
        )
        return verdict(points, health)
    finally:
        emit(
            "finish", "Keep upstream service on. Verifying the original routing policy…"
        )
        if changed:
            bench.restore_policy(r, active, original, temporary, restore, captured)
        else:
            require(
                mg.dual_configuration(r.api(mg.MULTI)["multiwan"]) == original,
                "Router policy changed externally.",
            )
        emit("step", "Original routing policy verified. Checking connectivity…")
        for _ in range(5):
            if healthy(take("Recovery")):
                break
            sleep(2)
        else:
            raise RuntimeError(
                "Policy verified but connectivity has not recovered. Restore WAN1 upstream and check both links."
            )
