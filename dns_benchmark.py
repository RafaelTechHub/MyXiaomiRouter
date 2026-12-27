"""Direct IPv4 DNS measurements and guarded RN02 routing for benchmark runs."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from ipaddress import IPv4Address
from math import ceil
from statistics import median
from time import monotonic, sleep

import dns.exception
import dns.message
import dns.query
import dns.rcode
import dns.rdatatype

import advanced as adv
import management as mg
from settings import DHCP, NET, WAN, require, save

SERVERS = {
    "8.8.8.8": "Google",
    "8.8.4.4": "Google",
    "1.1.1.1": "Cloudflare",
    "1.0.0.1": "Cloudflare",
    "9.9.9.9": "Quad9",
    "149.112.112.112": "Quad9",
}
HOSTS = (
    "www.microsoft.com.",
    "www.wikipedia.org.",
    "www.apple.com.",
    "www.mozilla.org.",
    "www.amazon.com.",
)
PATHS = {"WAN1": WAN, "WAN2": mg.WAN2}


def candidates(text):
    servers = list(dict.fromkeys(text.replace(",", " ").split()))
    require(1 <= len(servers) <= 10, "Enter 1–10 distinct IPv4 DNS servers.")
    for ip in servers:
        adv.unicast(ip)
    return servers


def probe(ip, host):
    query = dns.message.make_query(host, "A")
    start = monotonic()
    try:
        reply = dns.query.udp_with_fallback(query, ip, timeout=1.5)[0]
        answer = reply.resolve_chaining().answer
        if (
            reply.rcode() == dns.rcode.NOERROR
            and answer
            and answer.rdtype == dns.rdatatype.A
            and any(IPv4Address(x.address).is_global for x in answer)
        ):
            return (monotonic() - start) * 1000
    except (dns.exception.DNSException, OSError, ValueError):
        pass
    return None


@dataclass(frozen=True)
class Score:
    ip: str
    passed: int
    total: int
    typical: float
    tail: float


def measure(ips, rounds=2, check=lambda: None):
    times = {ip: [] for ip in ips}
    require(times and rounds in (1, 2, 4), "Invalid benchmark settings.")
    with ThreadPoolExecutor(max_workers=len(times)) as pool:
        for i in range(rounds):
            check()
            for j in range(len(HOSTS)):
                jobs = {
                    ip: pool.submit(probe, ip, HOSTS[(j + i) % len(HOSTS)])
                    for ip in times
                }
                for ip, job in jobs.items():
                    elapsed = job.result()
                    if elapsed is not None:
                        times[ip].append(elapsed)
        check()
    scores = []
    for ip, values in times.items():
        values.sort()
        scores.append(
            Score(
                ip,
                len(values),
                rounds * len(HOSTS),
                median(values) if values else float("inf"),
                values[ceil(0.95 * len(values)) - 1] if values else float("inf"),
            )
        )
    return sorted(scores, key=lambda row: (-row.passed, row.typical, row.tail))


def usable(scores):
    return [s.ip for s in scores if s.passed == s.total and IPv4Address(s.ip).is_global]


def check_gateway(host, ips):
    # Windows GetBestRoute returns MIB_IPFORWARDROW. Its fourth DWORD is the next hop.
    import ctypes
    import sys

    if sys.platform.startswith("linux"):
        import json, shutil, subprocess

        tool = shutil.which("ip", path="/usr/sbin:/usr/bin:/sbin:/bin")
        require(tool, "Install iproute2 on the app host to verify Linux routes.")
        for ip in ips:
            try:
                reply = subprocess.run(
                    [tool, "-j", "route", "get", str(IPv4Address(ip))],
                    timeout=4,
                    capture_output=True,
                    check=True,
                )
                gateway = json.loads(reply.stdout)[0].get("gateway")
            except (
                OSError,
                subprocess.SubprocessError,
                ValueError,
                IndexError,
                TypeError,
                AttributeError,
                KeyError,
            ):
                raise RuntimeError("Cannot verify the Linux route.") from None
            require(gateway == host, f"Linux does not route {ip} through {host}.")
        return
    for ip in ips:
        row = (ctypes.c_uint32 * 14)()
        destination = int.from_bytes(IPv4Address(ip).packed, sys.byteorder)
        error = ctypes.windll.iphlpapi.GetBestRoute(
            ctypes.c_uint32(destination), 0, ctypes.byref(row)
        )
        require(
            not error and bytes(row)[12:16] == IPv4Address(host).packed,
            f"Windows does not route {ip} through {host}. Check your VPN or remove that candidate.",
        )


def active_wan(policy):
    return {"wan": "WAN1", "wan_2": "WAN2", "wan1": "WAN1", "wan2": "WAN2"}.get(
        str(policy.get("currwan", "")).lower()
    )


def router_policy(state):
    d = state.get("multiwan", {})
    if "enable" not in d:
        return "Router policy unavailable"
    if not int(d["enable"]):
        return "Router policy • WAN1 only"
    policy = d.get("policy", {})
    mode = str(policy.get("mode", ""))
    name = next((k for k, v in mg.MODES.items() if str(v) == mode), "Unknown")
    active = active_wan(policy) if mode in ("1", "2") else None
    return (
        "Router policy • "
        + name
        + ("    Active • " + (active or "Unknown") if mode != "0" else "")
    )


def route(r):
    state = r.api(mg.MULTI)
    d = state["multiwan"]
    if not int(d["enable"]):
        return "WAN1", state
    policy = d["policy"]
    require(
        int(policy["mode"]) in (1, 2),
        "Load balancing cannot identify one active WAN. Use a failover policy for per-WAN measurements.",
    )
    active = active_wan(policy)
    require(active, "The router did not identify the active WAN.")
    # RN02 keeps saved load-balancing policies in failover mode, where
    # the stock UI hides policy-routing and reports the active link via currwan.
    return active, state


def wait_route(r, target, expected):
    for delay in (1, 2, 3, 4, 5):
        sleep(delay)
        try:
            active, state = route(r)
        except (RuntimeError, ValueError):
            continue
        if active == target and mg.dual_configuration(state["multiwan"]) == expected:
            return
    raise RuntimeError(f"Could not confirm {target} as active.")


def config(info):
    d = info.get("details") or {}
    require(
        str(d.get("wanType", "")).lower() in adv.MODES.values(),
        "WAN type unavailable. Check WAN settings and refresh before benchmarking.",
    )
    return (
        info.get("mac"),
        d["wanType"],
        tuple(d.get("dns") or []),
        d.get("peerdns"),
        *(d.get(k) for k in ("ipaddr", "netmask", "gateway", "username", "service")),
        info.get("mtu"),
        info.get("special"),
    )


def benchmark(r, ips, rounds, both=False, progress=lambda msg: None, *, assess=None, cancelled=None):
    check_gateway(r.host, ips)
    active, initial = route(r)
    state = initial["multiwan"]
    original = mg.dual_configuration(state)
    results = {}

    def run(wan, expected):
        progress("Testing " + wan + "…")

        def check():
            check_gateway(r.host, ips)
            actual, current = route(r)
            require(
                actual == wan
                and mg.dual_configuration(current["multiwan"]) == expected,
                "Route changed during the test. Results discarded.",
            )

        info = r.api(PATHS[wan])["info"]
        require(int(info["status"]) == 1, wan + " is disconnected.")
        if assess is not None:
            check()
            result = assess(wan, check)
            check()
            results[wan] = result
            return
        scores = measure(ips, rounds, check)
        results[wan] = (scores, config(info), monotonic())

    if both:
        require(
            original[0] and active == "WAN" + str(original[1]),
            "Both WANs require stable dual-WAN failover with the preferred link active.",
        )
        progress("Checking both links before testing…")
        health = mg.diagnose(r)
        require(
            all(health.get(k) == "Online" for k in PATHS),
            "Both WANs must pass Xiaomi diagnostics. No switch sent.",
        )
    run(active, original)
    if not both:
        return results
    if cancelled and cancelled.is_set():
        raise InterruptedError
    other = "WAN2" if active == "WAN1" else "WAN1"
    ports = r.api(mg.PORTS)

    def preference(wan):
        return mg.dual(
            state,
            ports,
            True,
            next(k for k, v in mg.MODES.items() if v == int(wan[-1])),
            dict(original[2])["WAN2"],
            "",
            "",
        )

    outbound, restore = preference(other), preference(active)
    temporary = (1, int(other[-1]), *original[2:])
    require(
        mg.dual_matches(initial, restore),
        "Unexpected port assignments. No switch sent.",
    )
    captured = mg.google_targets(r, state)
    progress("Temporarily preferring " + other + "…")
    try:
        if cancelled and cancelled.is_set():
            raise InterruptedError
        mg.save_dual(r, outbound, initial, captured=captured)
        wait_route(r, other, temporary)
        run(other, temporary)
    finally:
        progress("Restoring and verifying " + active + "…")
        restore_policy(r, active, original, temporary, restore, captured)
    return results


def restore_policy(r, active, original, temporary, restore, captured):
    """Rollback only our own temporary routing change and verify the original uplink."""
    try:
        for delay in (0, 2, 4):
            try:
                sleep(delay)
                current = r.api(mg.MULTI)
                break
            except RuntimeError:
                if delay == 4:
                    raise
        observed = mg.dual_configuration(current["multiwan"])
        require(
            observed in (original, temporary),
            "Another configuration change was detected.",
        )
        if observed == temporary:
            # A resolver failure during the test must not prevent rollback
            # to the verified pre-test policy. Never reassign ports.
            mg.supported(r)
            mg.preflight(r, mg.MULTI, mg.SET_PS, restore, current)
            require(
                mg.dual_configuration(r.api(mg.MULTI)["multiwan"]) == temporary,
                "WAN configuration changed during recovery.",
            )
            try:
                r.api(
                    mg.SET_PS,
                    {k: v for k, v in restore.items() if not k.startswith("port_map[")},
                )
            except RuntimeError:
                # A network reload may discard the response. Verify by reading.
                pass
        if observed == temporary and captured:
            for delay in (1, 2, 4, 6):
                sleep(delay)
                try:
                    if mg.dual_matches(r.api(mg.MULTI), restore):
                        break
                except RuntimeError:
                    continue
            mg.verify_google(r, restore, captured)
        wait_route(r, active, original)
    except Exception as exc:  # noqa: BLE001 - surface any failed restoration to the operator
        raise RuntimeError(
            "RESTORE UNCONFIRMED. Check Multi-WAN immediately. Original preference was "
            + active
            + ". "
            + str(exc)
        ) from None


def apply_pair(r, wan, result, pair, password=""):
    scores, previous, stamp = result
    check_gateway(r.host, pair)
    require(
        0 <= monotonic() - stamp <= 300, "Results expired. Repeat the benchmark first."
    )
    require(
        len(pair) == 2 and len(set(pair)) == 2 and set(pair) <= set(usable(scores)),
        "Select two distinct public servers that passed every query.",
    )
    active, state = route(r)
    require(wan == "WAN1" or int(state["multiwan"]["enable"]), "WAN2 is disabled.")
    path = PATHS[wan]
    if active == wan:

        def check():
            require(route(r)[0] == wan, "WAN changed during final check.")

        require(
            len(usable(measure(pair, 1, check))) == 2,
            "Final DNS check failed. No DNS changes sent.",
        )
    info = r.api(path)["info"]
    require(
        config(info) == previous and int(info["status"]) == 1,
        "WAN settings or connection changed. Refresh and retest.",
    )
    d = info["details"]
    if list(pair) == d.get("dns") and str(d.get("peerdns", "0")) == "0":
        return False
    mode = next((k for k, v in adv.MODES.items() if v == d["wanType"].lower()), None)
    require(mode, "Unsupported WAN connection type.")
    values = {
        "dns1": pair[0],
        "dns2": pair[1],
        "ip": d.get("ipaddr"),
        "mask": d.get("netmask"),
        "gateway": d.get("gateway"),
        "username": d.get("username"),
        "password": password,
        "service": d.get("service", ""),
        "mtu": str(info.get("mtu", "")),
        "special": "Yes" if int(info.get("special", 0)) else "No",
    }
    payload = adv.wan_payload(mode, values, r.api(DHCP)["info"]["lanIp"][0])
    if wan == "WAN2":
        payload.update(wan_name="WAN2", wanMode="2.5G")
    save(
        r,
        path,
        NET + "set_wan",
        payload,
        lambda reply: (
            adv.wan_matches(reply, payload)
            and str(reply["info"]["details"].get("peerdns", "0")) != "1"
        ),
    )
    return True
