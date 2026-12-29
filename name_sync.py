"""Opt-in label replication. No router API calls, credentials or network scans."""
import hashlib
import json
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager

import profiles
from router import address

LIMIT = 512 * 1024
MAX_NAMES = 1024
_workers = {}
_guard = threading.Lock()


def validate(values):
    if not isinstance(values, dict) or len(values) > MAX_NAMES:
        raise ValueError("Invalid name list.")
    for key, value in values.items():
        wan = key in ("WAN1", "WAN2")
        if not wan and (not key or profiles.device_key(key) != key):
            raise ValueError("Invalid device address.")
        if not isinstance(value, str) or len(value) > (24 if wan else 48) or not value.isprintable():
            raise ValueError("Invalid display name.")
    return values


def file():
    return profiles.location().with_name("display-names.sqlite3")


@contextmanager
def transaction():
    path = file()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS store (id TEXT PRIMARY KEY, data TEXT)")
            yield db
    finally:
        db.close()


def read(db, key):
    row = db.execute("SELECT data FROM store WHERE id=?", (key,)).fetchone()
    return json.loads(row[0]) if row else {}


def put(db, key, data):
    db.execute("INSERT OR REPLACE INTO store VALUES (?, ?)", (key, json.dumps(data)))


def legacy(host):
    names = {}
    for filename in ("device-names.json", "wan-names.json"):
        names.update(profiles._names(profiles.location().with_name(filename)).get(host, {}))
    return validate(names)


def state(db, host):
    return read(db, host) or {"names": legacy(host), "pending": {}}


def snapshot(host):
    if not isinstance(host, str):
        return {}
    if not file().exists():
        return {"names": legacy(host)}
    with transaction() as db:
        return state(db, host)


def names(host):
    try:
        return {k:v for k,v in snapshot(host).get("names", {}).items() if v}
    except (sqlite3.Error, OSError, ValueError):
        return {}


def save(host, key, value):
    validate({key:value})
    try:
        with transaction() as db:
            data = state(db, host)
            data["names"][key] = value
            validate(data["names"])
            if data.get("client"):
                data["pending"][key] = value
            put(db, host, data)
        if data.get("client"):
            start(host, wake=True)
    except (sqlite3.Error, OSError) as exc:
        raise ValueError("Could not save display names.") from exc


def issue(host, server, pin):
    # The hub stores only hashes. Revoking access invalidates every issued code.
    secret = secrets.token_hex(32)
    with transaction() as db:
        data = state(db, host)
        if data.get("client"):
            raise ValueError("Already connected to another hub.")
        keys = data.setdefault("keys", [])
        if len(keys) >= 32:
            raise ValueError("Disconnect clients before issuing more codes.")
        keys.append(hashlib.sha256(secret.encode()).hexdigest())
        put(db, host, data)
    return "|".join(("MX1", server, host, pin.lower().replace(":", ""), secret))


def parse(code, host):
    version, server, router, pin, secret = code.strip().split("|")
    if version != "MX1" or router != address(host) or not all(
            re.fullmatch("[0-9a-f]{64}", x) for x in (pin,secret)):
        raise ValueError("Use a sync code for this router.")
    return address(server), pin, secret


def disconnect(host):
    with transaction() as db:
        data = state(db, host)
        put(db, host, {"names":data["names"], "pending":{}})
    with _guard:
        event = _workers.get(host)
        if event:
            event.set()


def exchange(host, secret, packet):
    digest = hashlib.sha256(secret.encode()).hexdigest()
    with transaction() as db:
        data = read(db, address(host))
        if not any(secrets.compare_digest(key, digest) for key in data.get("keys", [])):
            raise PermissionError()
        if not isinstance(packet,dict) or type(packet.get("first")) is not bool:
            raise ValueError()
        for key, value in validate(packet.get("values")).items():
            if not packet["first"] or key not in data["names"]:
                data["names"][key] = value
        validate(data["names"])
        if packet["values"]:
            put(db, host, data)
        return data["names"]


def request_names(host, code, first, values):
    import urllib3
    server, pin, secret = parse(code, host)
    # urllib3 checks the exact certificate fingerprint before transmitting the header.
    with urllib3.HTTPSConnectionPool(server, 8443, assert_fingerprint=pin,
                                    cert_reqs="CERT_NONE", timeout=5) as pool:
        response = pool.urlopen("POST", "/api/names/"+host,
            body=json.dumps({"first":first, "values":values},ensure_ascii=False).encode(),
            headers={"Host":server+":8443","Authorization":"Bearer "+secret, "Content-Type":"application/json",
                     "Origin":"https://"+server+":8443"},
            redirect=False, retries=False, preload_content=False)
        try:
            if response.status != 200:
                raise ValueError("Hub rejected sync.")
            return validate(json.loads(response.read(LIMIT+1)))
        finally:
            response.close()


def sync(host, code=None):
    before = snapshot(host)
    if code is not None and not code.strip():
        raise ValueError('Missing sync code.')
    if code:
        if before.get("keys") or before.get("client"):
            raise ValueError("Disconnect before changing hubs.")
        code = code.strip()
    elif not before.get("client"):
        return
    first = bool(code)
    code = code or before["client"]
    updates = before["names"] if first else before["pending"]
    incoming = request_names(host, code, first, updates)
    with transaction() as db:
        current = state(db,host)
        if current.get("client") != before.get("client") or current.get("keys"):
            return
        pending = {k:v for k,v in current["pending"].items() if updates.get(k)!=v}
        if first:
            pending.update({k:v for k,v in current["names"].items() if before["names"].get(k)!=v})
        put(db,host,{"client":code,"names":{**incoming,**pending},"pending":pending})


def start(host, wake=False):
    try:
        if not snapshot(host).get("client"):
            return
    except (OSError, sqlite3.Error, ValueError):
        return
    with _guard:
        if host in _workers:
            if wake:
                _workers[host].set()
            return
        event = _workers[host] = threading.Event()
    def run():
        try:
            while snapshot(host).get("client"):
                try:
                    sync(host)
                except Exception:
                    pass  # Retry the persisted outbox. Never log a pairing credential.
                event.wait(30)
                event.clear()
        finally:
            with _guard:
                _workers.pop(host, None)
    threading.Thread(target=run, daemon=True, name="Label sync").start()


def status(host):
    data = snapshot(host)
    if data.get("keys"):
        return "Hosting name sync"
    if data.get("client"):
        return "Sync pending" if data.get("pending") else "Name sync enabled"
    return "Local names only"


def resume():
    if not file().exists():
        return
    with transaction() as db:
        clients = [k for k,v in db.execute("SELECT id,data FROM store")
                   if not k.startswith("tls:") and json.loads(v).get("client")]
    for host in clients:
        start(host)


def certificate(server, cert, key):
    """Reuse the pinned LAN identity only after a user enables hosting."""
    if file().exists():
        with transaction() as db:
            saved = read(db, "tls:"+server)
            if saved:
                return saved["crt"].encode(), saved["key"].encode()
    return cert, key


def remember_identity(server, cert, key):
    with transaction() as db:
        put(db, "tls:"+server, {"crt":cert.decode(), "key":key.decode()})
