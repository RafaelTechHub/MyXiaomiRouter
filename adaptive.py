"""Measure the app host on each RN02 uplink without changing global routing."""

import itertools
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from ipaddress import IPv4Address
from statistics import median
from time import sleep

import dns_benchmark as bench
import management as mg
from settings import NET, require, save

TARGETS = ("8.8.8.8", "1.1.1.1", "9.9.9.9")
WRITE = NET + "set_multiwan_dev_policy"


@dataclass(frozen=True)
class Sample:
    sent: int
    received: int
    latency: float
    jitter: float

    @property
    def loss(self):
        return 100 * (self.sent - self.received) / self.sent


def parse_ping(output, count):
    values = []
    for line in output.splitlines():
        if b"TTL=" not in line.upper():
            continue
        match = re.search(rb"([=<])\s*(\d+(?:\.\d+)?)\s*ms", line, re.IGNORECASE)
        require(match, "The host returned an unfamiliar ping format.")
        values.append(0.5 if match[1] == b"<" else float(match[2]))
    require(len(values) <= count, "Unexpected number of ping replies.")
    diffs = [abs(a - b) for a, b in itertools.pairwise(values)]
    return Sample(
        count,
        len(values),
        median(values) if values else 0,
        sum(diffs) / len(diffs) if diffs else 0,
    )


def system_tool(name, *args, timeout):
    try:
        if os.name == "posix":
            return subprocess.run(
                ["/usr/bin/" + name.removesuffix(".exe"), *args],
                env={**os.environ, "LC_ALL": "C"},
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        return subprocess.run(
            [os.path.join(os.environ["SystemRoot"], "System32", name), *args],
            capture_output=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Network measurement did not complete.") from None


def ping(host, count, stop=None):
    outputs = []
    for i in range(0, count, 10):
        if stop and stop.is_set():
            raise InterruptedError("Measurement cancelled.")
        result = system_tool(
            "ping.exe",
            "-4",
            *(
                ["-n", str(min(count - i, 10)), "-w", "900"]
                if os.name == "nt"
                else ["-n", "-c", str(min(count - i, 10)), "-W", "1"]
            ),
            host,
            timeout=25,
        )
        require(
            result.returncode in (0, 1),
            "Ping failed. Check that the app host can send IPv4 pings.",
        )
        outputs.append(result.stdout)
    return parse_ping(b"\n".join(outputs), count)


def exit_ip():
    result = system_tool(
        "curl.exe",
        "-q",
        "-4",
        "-fsS",
        "--noproxy",
        "*",
        "--max-time",
        "5",
        "https://api.ipify.org",
        timeout=7,
    )
    try:
        addr = IPv4Address(result.stdout.strip().decode("ascii"))
        require(addr.is_global and not result.returncode, "No public IPv4 address.")
        return addr
    except ValueError:
        raise RuntimeError(
            "Could not verify the public IPv4 exit. No weights changed."
        ) from None


def configuration(r):
    state = r.api(mg.MULTI)["multiwan"]
    cfg = mg.dual_configuration(state)
    require(cfg[:2] == (1, 0), "Enable dual WAN load balancing first.")
    return cfg


def set_rule(r, addr, wan, before, delete=False, manual=False, allowed=None):
    payload = mg.policy(
        mg.policies(before), addr, wan, "MyXiaomiRouter test", manual, delete
    )
    expected = mg.policy_state(before)
    if delete:
        expected.pop(addr)
    else:
        expected[addr] = wan
    mg.preflight(r, mg.RULES, WRITE, payload, before)
    if allowed is not None:
        allowed.add(wan)
    save(r, mg.RULES, WRITE, payload, lambda x: mg.policy_state(x) == expected)


def remove_temporary(r, addr, allowed):
    for delay in (0, 1, 3):
        sleep(delay)
        try:
            current = r.api(mg.RULES)
            target = mg.policy_state(current).get(addr)
            if target is None:
                return
            require(target in allowed, "Preference changed outside the test.")
            set_rule(r, addr, target, current, True)
            return
        except RuntimeError:
            if delay == 3:
                raise


def compare(r, expected, count=30, progress=lambda message: None, stop=None, *, assess=None):
    require(count in (30, 50, 100), "Unsupported sample size.")
    mg.supported(r)
    addr = mg.mac(r.client_mac)
    bench.check_gateway(r.host, TARGETS)
    require(configuration(r) == expected, "Multi-WAN settings changed. Refresh first.")
    original = mg.policy_state(r.api(mg.RULES))
    require(
        addr not in original,
        "The app host already has a WAN preference. It was left untouched.",
    )
    manual = not any(x["mac"].upper() == addr for x in r.api(mg.CLIENTS)["info"])
    health = mg.diagnose(r)
    require(
        all(health.get(k) == "Online" for k in bench.PATHS),
        "Both WANs must pass diagnostics.",
    )
    if os.name == "posix":
        # Pi services can lack permission for ICMP. Catch this before routing
        # the dashboard host through a different WAN or creating a policy.
        try:
            sample = ping("127.0.0.1", 1, stop)
        except (RuntimeError, ValueError):
            sample = None
        require(
            sample and sample.received,
            "Local ping failed. Check iputils-ping and the service user's ping permissions. No routing changes made.",
        )
    reports = {}
    exits = []
    allowed = set()
    previous = None
    try:
        for wan in bench.PATHS:
            if stop and stop.is_set():
                raise InterruptedError("Measurement cancelled.")
            before = r.api(mg.RULES)
            expected_rules = original.copy()
            if previous:
                expected_rules[addr] = previous
            require(
                mg.policy_state(before) == expected_rules
                and configuration(r) == expected,
                "Router configuration changed mid-test.",
            )
            progress("Routing the app host through " + wan)
            set_rule(r, addr, wan, before, manual=manual, allowed=allowed)
            allowed = {wan}
            previous = wan
            sleep(3)
            source = exit_ip()
            if source in exits:
                sleep(4)
                source = exit_ip()
            require(
                source not in exits,
                "Both WANs showed the same public IP. Separate loss cannot be verified.",
            )
            exits.append(source)
            if assess:
                def verify():
                    require(configuration(r) == expected and
                            mg.policy_state(r.api(mg.RULES)).get(addr) == wan,
                            "Host route changed during assessment.")
                verify()
                samples = assess(wan, verify)
            else:
                progress(f"Testing {wan} • {count} pings per target")
                hosts = (*TARGETS, r.host)
                with ThreadPoolExecutor(max_workers=4) as pool:
                    samples = list(pool.map(lambda h: ping(h, count, stop), hosts))
            bench.check_gateway(r.host, TARGETS)
            require(
                exit_ip() == source
                and mg.policy_state(r.api(mg.RULES)).get(addr) == wan
                and configuration(r) == expected,
                "WAN path changed mid-test. Results discarded.",
            )
            reports[wan] = samples
            progress(wan + " complete")
    finally:
        if allowed:
            progress("Removing temporary host preference")
            try:
                remove_temporary(r, addr, allowed)
            except Exception as exc:
                raise RuntimeError(
                    "Cleanup unconfirmed. Check Multi-WAN → Device routing policies for the app host."
                ) from exc
    require(
        mg.policy_state(r.api(mg.RULES)) == original and configuration(r) == expected,
        "Router state changed. Review Multi-WAN.",
    )
    return reports


def combined(samples):
    sent = sum(s.sent for s in samples[:3])
    return 100 * sum(s.sent - s.received for s in samples[:3]) / sent


def assessment(reports, threshold=3):
    """Return the weaker link, 'healthy' or 'hold' when evidence is mixed."""
    a, b = reports["WAN1"], reports["WAN2"]
    if a[-1].loss or b[-1].loss or any(not x.received for x in a + b):
        return "hold"

    def worse(x, y):
        return (
            y.loss <= 1
            and y.jitter < 15
            and y.latency < 100
            and (
                x.loss >= threshold
                or (x.jitter >= 30 and x.jitter > 2 * y.jitter)
                or (x.latency >= 100 and x.latency > 2 * y.latency)
            )
        )

    for name, x, y in (("WAN1", a, b), ("WAN2", b, a)):
        if sum(worse(left, right) for left, right in zip(x[:3], y[:3])) >= 2:
            return name
    if all(x.loss <= 1 and x.jitter < 15 and x.latency < 100 for x in a[:3] + b[:3]):
        return "healthy"
    return "hold"


@dataclass
class Controller:
    baseline: tuple
    threshold: int = 3
    last: str = ""
    count: int = 0
    adjusted: str = ""
    changed_at: float | None = None

    def weights(self, degraded):
        speeds = list(map(int, self.baseline[3]))
        if degraded:
            pos = 0 if degraded == "WAN1" else 1
            speeds[pos] = max(1, speeds[pos] // 2)
        return tuple(map(str, speeds))

    def expected(self):
        return (*self.baseline[:3], self.weights(self.adjusted))

    def decide(self, reports, now):
        decision = assessment(reports, self.threshold)
        self.count = self.count + 1 if self.last == decision else 1
        self.last = decision
        if decision == "hold":
            return None
        if self.changed_at is not None and now - self.changed_at < 600:
            return None
        if decision == "healthy":
            return "" if self.adjusted and self.count >= 3 else None
        if decision != self.adjusted and self.count >= 2:
            return decision
        return None

    def apply(self, r, target, now):
        require(target in ("", "WAN1", "WAN2"), "Invalid target.")
        live = r.api(mg.MULTI)
        state = live["multiwan"]
        cfg = self.expected()
        require(
            mg.dual_configuration(state) == cfg,
            "Router policy changed externally. No automatic write sent.",
        )
        require(
            mg.mac(r.client_mac) not in mg.policy_state(r.api(mg.RULES)),
            "Check the app host's routing rule first.",
        )
        plan = mg.dual(
            state,
            r.api(mg.PORTS),
            True,
            "Load balancing",
            dict(cfg[2])["WAN2"],
            *self.weights(target),
        )
        require(plan["port_map[0][port]"] == dict(cfg[2])["WAN1"], "WAN1 port changed.")
        mg.save_dual(r, plan, live)
        self.adjusted = target
        self.changed_at = now
        self.count = 0
        require(
            configuration(r) == self.expected(),
            "Router did not retain the requested weights. Review Multi-WAN.",
        )
