"""Per-router IPv4 readiness and attributed internet probes, with no network calls.

A sample is the most recent observation in a UTC minute. Missing observations
do not count against scores or establish an outage. Timestamps are Unix seconds.
"""
from collections import deque
from contextlib import contextmanager
from ipaddress import IPv4Address
import hashlib
import json
import math
import sqlite3
import time

import management as mg
import native_wan
import profiles
from router import address
import router_health
import settings as s

DAY = 86400
STALE = 300
RETENTION = (1, 7, 30, 90)
KEYS = ("Network", "WAN1", "WAN2")


def file():
    return profiles.location().with_name("network-health.sqlite3")


@contextmanager
def _store():
    path = file()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=2)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS samples (
                host TEXT, minute INTEGER, stamp INTEGER, overall INTEGER,
                wan1 INTEGER, wan2 INTEGER, dual INTEGER, PRIMARY KEY(host,minute)
            ) WITHOUT ROWID""")
            db.execute("""CREATE TABLE IF NOT EXISTS options (
                host TEXT PRIMARY KEY, keep INTEGER DEFAULT 30, stamp INTEGER, notes TEXT
            )""")
            # Keep v1.1.0 link scores intact. Zero from a failed internet
            # probe must never be interpreted as a disconnected cable.
            db.execute("""CREATE TABLE IF NOT EXISTS quality (
                host TEXT, minute INTEGER, stamp INTEGER, scores INTEGER,
                first INTEGER, second INTEGER, details TEXT,
                PRIMARY KEY(host,minute)
            ) WITHOUT ROWID""")
            db.execute("""CREATE TABLE IF NOT EXISTS automatic (
                host TEXT PRIMARY KEY, enabled INTEGER, checked INTEGER)""")
            yield db
    finally:
        db.close()


def _time(now):
    return int(time.time() if now is None else now)


def automatic(host, enabled=None, *, claim=False, now=None):
    """Share the opt-out and a four-minute probe budget across sessions."""
    host = address(host)
    with _store() as db:
        db.execute("BEGIN IMMEDIATE")
        if enabled is not None:
            db.execute("INSERT OR REPLACE INTO automatic VALUES(?,?,0)", (host, int(enabled)))
        row = db.execute("SELECT enabled,checked FROM automatic WHERE host=?", (host,)).fetchone()
        if row and not row[0]:
            return False
        if claim:
            stamp = _time(now)
            if row and 0 <= stamp - row[1] < 240:
                return False
            db.execute("INSERT OR REPLACE INTO automatic VALUES(?,1,?)", (host, stamp))
        return True


def _prune(db, host, stamp, keep):
    cutoff = stamp - keep * DAY
    db.execute("DELETE FROM samples WHERE host=? AND minute<=? AND stamp<=?",
               (host, cutoff // 60, cutoff))
    db.execute("DELETE FROM quality WHERE host=? AND minute<=? AND stamp<=?",
               (host, cutoff // 60, cutoff))
    db.execute("UPDATE options SET notes=NULL, stamp=NULL WHERE host=? AND stamp<=?",
               (host, cutoff))


def set_retention(host, days, *, now=None):
    host = address(host)
    if type(days) is not int or days not in RETENTION:
        raise ValueError("Choose 1, 7, 30 or 90 days.")
    with _store() as db:
        db.execute("""INSERT INTO options(host,keep) VALUES (?,?)
            ON CONFLICT(host) DO UPDATE SET keep=excluded.keep""", (host, days))
        _prune(db, host, _time(now), days)


def _present(value):
    for item in value.replace(",", " ").split():
        try:
            ip = IPv4Address(item.split("/")[0])
        except ValueError:
            continue
        if not (ip.is_unspecified or ip.is_loopback or ip.is_multicast
                or ip.is_link_local or ip.is_reserved):
            return True
    return False


def _score(name, raw, notes):
    row = s.wan_summary(raw)
    if row["Link"] == "Disconnected":
        notes.append(("High", name + " link down",
                      "Check the Ethernet cable, modem power and WAN port. Verify the link before testing the ISP."))
        return 0
    if row["Link"] != "Connected":
        notes.append(("Low", name + " status unavailable",
                      "Refresh Internet settings. Missing telemetry cannot confirm a disconnection."))
        return None
    score = 40
    for field, points, action in (
        ("IPv4 address", 35, "Check the modem and the DHCP lease or PPPoE status if IPv4 service is expected."),
        ("Gateway", 10, "Inspect the route in Internet settings. Some point-to-point links omit a gateway."),
        ("DNS", 15, "Compare DNS benchmark results with IP connectivity before changing resolvers."),
    ):
        if _present(row[field]):
            score += points
        else:
            notes.append(("Medium", f"{name} {field} missing or invalid", action))
    return score


def _assess(data):
    obj = router_health.obj
    multi = obj(obj(data.get(mg.MULTI)).get("multiwan"))
    flag = str(multi.get("enable")).lower()
    dual = flag in ("1", "true") or (flag not in ("0", "false") and bool(data.get(mg.WAN2)))
    # A failed dual-WAN query on a known dual-capable router does not
    # establish that a configured second link was disabled.
    uncertain = flag not in ("0", "1", "true", "false") and (
        s.validated({s.STATUS: obj(data.get(s.STATUS))}) or dual or not data.get(s.WAN))
    notes = []
    first = _score("WAN1", data.get(s.WAN), notes)
    second = _score("WAN2", data.get(mg.WAN2), notes) if dual else None
    overall = first
    if dual:
        overall = None if None in (first, second) else (first + second + 1) // 2
    if uncertain:
        overall = None
        if first is not None:
            notes.append(("Low", "WAN configuration unavailable",
                          "Refresh Multi-WAN to verify which links are enabled."))
    if overall == 0:
        notes.insert(0, ("High", "No active uplink reported",
                         "Check modem power and cables. Compare a wired client with Wi-Fi once a link returns."))
    for severity, title, action in router_health.findings(data):
        if severity == "OK" or title.endswith((" unavailable", " disconnected",
                                                " IPv4 missing", " DNS not reported")):
            continue
        notes.append(("High" if severity == "Warning" else "Medium", title, action))
    if overall and not notes:
        notes.append(("Medium", "IPv4 settings present",
                      "If only Wi-Fi drops, compare Ethernet and check signal strength. If both drop, test each WAN and DNS before contacting the ISP."))
    return overall, first, second, None if uncertain else int(dual), notes[:12]


def _metric(value, limit):
    if type(value) in (int, float) and 0 <= value <= limit:
        return float(value)
    return None


def _reading(raw, stamp):
    """Whitelist numerical results only. Never persist URLs, peer IDs or errors."""
    raw = router_health.obj(raw)
    when = raw.get("stamp", stamp)
    if type(when) not in (int, float) or not stamp - STALE <= when <= stamp + 1:
        return None
    available = raw.get("available")
    if available is not None and type(available) is not bool:
        return None
    loss = _metric(raw.get("loss"), 100)
    latency = _metric(raw.get("latency"), 60000)
    jitter = _metric(raw.get("jitter"), 60000)
    complete = None not in (loss, latency, jitter) and loss < 100
    return dict(available=available, loss=loss, latency=latency, jitter=jitter,
                router_only=raw.get('router_only') is True, stamp=int(when), measured=available is False or (available is True and complete))


def _collect(data, stamp, previous, one, two, dual):
    native = native_wan.detect(data, stamp)
    incoming = router_health.obj(data.get("_quality"))
    multi = router_health.obj(router_health.obj(data.get(mg.MULTI)).get("multiwan"))
    mode = str(router_health.obj(multi.get("policy")).get("mode"))
    result = {}
    for key, path, ready in (("WAN1", s.WAN, one), ("WAN2", mg.WAN2, two)):
        if key in native and ready != 0 and not (key == "WAN2" and dual == 0):
            result.setdefault("_native", {})[key] = native[key]
        if not ready:
            continue
        row = s.wan_summary(data[path])
        identity = [dual, mode, *(row[k] for k in ("Type", "IPv4 address", "Gateway", "DNS", "MAC"))]
        signature = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        old = previous.get(key, {})
        prior = _reading(old, stamp) if not old.get("native") and old.get("signature") == signature else None
        reading = _reading(incoming[key], stamp) if key in incoming else None
        if prior and (not reading or prior["stamp"] > reading["stamp"]
                      or (reading["router_only"] and reading["available"] is True
                          and prior["available"] is True and prior["measured"])):
            reading = prior
        if key in native and native[key]["jitter"] is not None and not (
                reading and reading["available"] is False):
            reading = dict(native[key], native=True, available=True, measured=True, router_only=False)
        if reading:
            result[key] = dict(reading, signature=signature)
    return result


def _adjust(net, one, two, dual, quality):
    values = [one, two]
    for i, name in enumerate(KEYS[1:]):
        result = quality.get(name)
        if not values[i] or not result or not result["measured"]:
            continue
        if not result["available"]:
            values[i] = 0
            continue
        penalty = (min(50, result["loss"] * 5)
                   + min(25, max(0, result["latency"] - 40) / 4)
                   + min(25, max(0, result["jitter"] - 5)))
        values[i] = max(1, math.floor(values[i] - penalty + .5))
    if net is not None:
        net = (sum(values) + 1) // 2 if dual else values[0]
    return net, *values


def _advice(quality):
    for name, row in quality.items():
        if row.get("router_only") and row["available"] is True:
            continue
        if row.get("router_only") and row["available"] is False:
            yield ("Medium", name + " router reports internet failure",
                   "Two router checks failed. Check the upstream modem and retest.")
        elif row["available"] is False:
            yield ("Medium", name + " internet probes failed",
                   "The Ethernet link is up. Check the upstream modem and repeat the test to rule out filtering.")
        elif not row["measured"]:
            yield ("Low", name + " incomplete internet test",
                   "Repeat with a verified route. Blocked pings alone cannot establish an internet outage.")
        else:
            if row["loss"] > 0:
                yield ("Medium", name + " missed replies",
                       "Compare a wired test with the router gateway. Probe filtering may also cause missed replies.")
            if row["latency"] > 40 or row["jitter"] > 5:
                yield ("Medium", name + " elevated latency or jitter",
                       "Compare idle and loaded delay in WAN performance. Check for saturated uploads.")


def record(host, data, *, now=None):
    """Store derived scores and fixed guidance only. Raw snapshots can contain secrets."""
    host = address(host)
    stamp = _time(now)
    data = router_health.obj(data)
    net, one, two, dual, notes = _assess(data)
    with _store() as db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT q.details FROM samples s LEFT JOIN quality q USING(host,minute,stamp) "
                           "WHERE s.host=? AND s.stamp BETWEEN ? AND ? ORDER BY s.minute DESC LIMIT 1",
                           (host, stamp - STALE, stamp)).fetchone()
        quality = _collect(data, stamp, json.loads(prior[0]) if prior and prior[0] else {}, one, two, dual)
        db.execute("""INSERT INTO options(host,stamp,notes) VALUES (?,?,?)
            ON CONFLICT(host) DO UPDATE SET stamp=excluded.stamp, notes=excluded.notes
            WHERE stamp IS NULL OR stamp<=excluded.stamp""",
                   (host, stamp, json.dumps(notes)))
        keep, latest = db.execute("SELECT keep,stamp FROM options WHERE host=?", (host,)).fetchone()
        written = db.execute("""INSERT INTO samples VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(host,minute) DO UPDATE SET stamp=excluded.stamp, overall=excluded.overall,
            wan1=excluded.wan1, wan2=excluded.wan2, dual=excluded.dual
            WHERE stamp<=excluded.stamp""", (host, stamp // 60, stamp, net, one, two, dual))
        if written.rowcount:
            if quality:
                db.execute("INSERT OR REPLACE INTO quality VALUES(?,?,?,?,?,?,?)",
                           (host, stamp // 60, stamp, *_adjust(net, one, two, dual, quality),
                            json.dumps(quality)))
            else:
                db.execute("DELETE FROM quality WHERE host=? AND minute=?", (host, stamp // 60))
        _prune(db, host, latest, keep)


def _events(rows, now):
    recent = deque(maxlen=40)
    previous = None
    for stamp, net, one, two, dual in rows:
        if previous and stamp - previous[0] > STALE:
            recent.append((stamp, "Monitoring resumed", "No observations during the gap. Link state unknown."))
            previous = None
        if previous and previous[3] is not None and dual is not None and previous[3] != dual:
            recent.append((stamp, "WAN configuration", "Dual WAN" if dual else "Single WAN"))
        for i, value in enumerate((one, two), 1):
            if i == 2 and (dual == 0 or (dual is None and two is None and not (previous and previous[2] is not None))):
                continue
            old = previous[i] if previous else None
            if value == 0 and old != 0:
                recent.append((stamp, KEYS[i] + " link down", "Router reported a disconnected link."))
            elif value is None and old is not None:
                recent.append((stamp, KEYS[i] + " status unknown", "Link data unavailable."))
            elif value and old == 0:
                recent.append((stamp, KEYS[i] + " link restored", "Verify internet access separately."))
            elif value and previous and old is None and (i == 1 or previous[3]):
                recent.append((stamp, KEYS[i] + " status available", "Router reports a connected link."))
        previous = stamp, one, two, dual
    if previous and now - previous[0] > STALE:
        recent.append((previous[0] + STALE, "Monitoring gap", "No recent router observation."))
    return list(reversed(recent))


def report(host, days=1, *, now=None):
    """Return 24 equal rolling buckets. Each series averages only observed values."""
    host = address(host)
    if type(days) is not int or days not in (1, 7, 30):
        raise ValueError("Choose a 1, 7 or 30 day window.")
    stamp = _time(now)
    width = days * DAY // 24
    start = stamp - days * DAY + 1
    with _store() as db:
        db.execute("BEGIN")
        keep, noted, notes = db.execute("SELECT keep,stamp,notes FROM options WHERE host=?",
                                        (host,)).fetchone() or (30, None, None)
        cutoff = max(start, stamp - keep * DAY + 1)
        args = (host, cutoff // 60, stamp // 60, cutoff, stamp)
        scope = (" FROM samples LEFT JOIN quality USING(host,minute,stamp) "
                 "WHERE host=? AND minute BETWEEN ? AND ? AND stamp BETWEEN ? AND ?")
        points = db.execute("""SELECT (stamp-?)/?, ROUND(AVG(COALESCE(scores,overall))),
                             ROUND(AVG(COALESCE(first,wan1))), ROUND(AVG(COALESCE(second,wan2))),
                             COUNT(*)""" + scope + " GROUP BY 1",
                            (start, width, *args)).fetchall()
        rows = db.execute("SELECT stamp,overall,wan1,wan2,dual" + scope + " ORDER BY minute", args)
        timeline = _events(rows, stamp)
        last = db.execute("SELECT stamp,overall,wan1,wan2,dual,details" + scope + " ORDER BY minute DESC LIMIT 1",
                          args).fetchone()
    buckets = [(start + i * width, None, None, None) for i in range(24)]
    count = 0
    for i, net, one, two, n in points:
        buckets[i] = (start + i * width, *(None if v is None else int(v) for v in (net, one, two)))
        count += n
    latest = last[0] if last else None
    fresh = last and stamp - latest <= STALE
    diagnoses = [tuple(note) for note in json.loads(notes)] if fresh and noted == latest else [
        ("Low", "Waiting for a fresh sample", "Connect to the router and refresh. A sampling gap is not an outage.")
    ]
    quality, native = {}, {}
    if fresh and last[5]:
        stored = json.loads(last[5])
        native = {k: v for k, v in stored.pop("_native", {}).items() if stamp-v["stamp"] <= STALE}
        for key, raw in stored.items():
            reading = _reading(raw, stamp)
            if reading:
                if raw.get("native"):
                    reading["native"] = True
                quality[key] = reading
    base = last[1:4] if fresh else (None,) * 3
    dual = last[4] if last else None
    guidance = list(_advice(quality))
    if guidance:
        diagnoses = guidance + [d for d in diagnoses if d[1] != "IPv4 settings present"]
    return dict(scores=dict(zip(KEYS, _adjust(*base, dual, quality))),
                readiness=dict(zip(KEYS[1:], base[1:])), quality=quality, native=native,
                dual=None if dual is None else bool(dual),
                diagnoses=diagnoses, timeline=timeline, buckets=buckets,
                samples=count, retention=keep, latest=latest)
