"""Opt-in LAN HTTPS companion. One authenticated router session per browser."""

import datetime as dt
import ipaddress
import secrets
import socket
import sys
import segno
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, abort, redirect, render_template, request

import management as mg
import monitoring
import traffic
import profiles
import network_icons
import name_sync
import router
import settings as s

COOKIE = "__Host-mxr"


def routers():
    book = profiles.read()
    book.setdefault("192.168.31.1", {"name": "Xiaomi default", "https": False})
    return {
        ip: (item["name"], item["https"] or router.pin_path(ip).exists())
        for ip, item in book.items()
    }


def read_data(r):
    status = r.api(s.STATUS)
    if not isinstance(status, dict):
        raise RuntimeError("Unsupported status")
    d = {s.STATUS: status}
    paths = [s.NAME, s.DEV, s.WIFI, s.WAN, s.DHCP, s.BIND]
    if s.validated(d):
        paths.extend([mg.MULTI, mg.WAN2])
    for key in paths:
        try:
            payload = r.api(key)
            if isinstance(payload, dict):
                d[key] = payload
        except RuntimeError:
            continue
    return d


def fmt(v):
    if isinstance(v, list):
        return ", ".join(fmt(i) for i in v) or "—"
    if isinstance(v, dict):
        return fmt(v.get("ip"))
    return str(v) if isinstance(v, (str, int, float)) and v != "" else "—"


def view(r, d, peer):
    devices = []
    names = profiles.device_names(r.host)
    for x in d.get(s.DEV, {}).get("list") or []:
        if not isinstance(x, dict):
            continue
        mac = x.get("mac", "")
        ip = fmt(x.get("ip"))
        permission = None
        if s.validated(d) and peer not in ip.split(", ") and ip != "—":
            try:
                permission = mg.device_permission({"list": [x]}, mac, r.client_mac)
            except (ValueError, TypeError, KeyError, AttributeError):
                pass
        devices.append(
            (
                names.get(profiles.device_key(mac)) or x.get("name") or x.get("oname") or "Unknown",
                ip,
                mac,
                str(x.get("online")) == "1",
                permission,
            )
        )
    devices.sort(key=lambda x: not x[3])
    info = d[s.STATUS]
    wan = info.get("wan") or {}

    def speed(key):
        try:
            return f"{float(wan[key]) * 8 / 1e6:.2f}"
        except (KeyError, ValueError, TypeError):
            return "—"

    multi = d.get(mg.MULTI, {}).get("multiwan") or {}
    links = []
    for name, path in (("WAN1", s.WAN), ("WAN2", mg.WAN2)):
        if path not in d or (name == "WAN2" and str(multi.get("enable")) != "1"):
            continue
        summary = s.wan_summary(d.get(path))
        mode = str((multi.get("policy") or {}).get("mode"))
        dual = str(multi.get("enable")) == "1"
        role = (
            "Primary"
            if not dual
            else "Sharing"
            if mode == "0"
            else "Preferred"
            if name == "WAN" + mode
            else "Backup"
            if mode in ("1", "2")
            else ""
        )
        links.append(
            (
                profiles.wan_label(r.host, name),
                summary["Link"],
                summary["IPv4 address"],
                summary["DNS"],
                summary["IPv6"],
                role,
            )
        )

    def rows(key, field, columns):
        return [
            [fmt(x.get(c)) for c in columns]
            for x in d.get(key, {}).get(field) or []
            if isinstance(x, dict)
        ]

    return {
        "model": " · ".join(s.identity(d)),
        "resources": monitoring.resource_rows(),
        "editable": s.validated(d),
        "host": r.host,
        "name": d.get(s.NAME, {}).get("name") or r.host,
        "rename": "locale" in d.get(s.NAME, {}),
        "down": speed("downspeed"),
        "up": speed("upspeed"),
        "online": sum(x[3] for x in devices) if s.DEV in d else "—",
        "devices": devices,
        "reported": {x.get("mac",""): x.get("name") or x.get("oname") or "Unknown"
                     for x in d.get(s.DEV, {}).get("list") or [] if isinstance(x,dict)},
        "links": links,
        "path_icon": network_icons.svg,
        "wireless": rows(s.WIFI, "info", ["ssid", "channel", "encryption"]),
        "reservations": rows(s.BIND, "list", ["name", "ip", "mac"]),
        "lan": fmt((d.get(s.DHCP, {}).get("info") or {}).get("lanIp")),
    }


def change(r, form, peer):
    d = read_data(r)
    s.require(s.validated(d), "Unverified firmware")
    if form.get("action") == "rename":
        n = form["name"].strip()
        s.require(
            n
            and len(n.encode()) <= 31
            and n.isprintable()
            and not set("<>&").intersection(n),
            "Invalid name",
        )
        s.save(
            r,
            s.NAME,
            "misystem/set_router_name",
            {"name": n, "locale": d[s.NAME]["locale"]},
            lambda v: v["name"] == n,
            True,
        )
    elif form.get("action") == "access":
        mac = mg.mac(form["mac"])
        target = int(form["target"])
        s.require(
            target in (0, 1)
            and any(
                row[2] == mac and row[4] == 1 - target
                for row in view(r, d, peer)["devices"]
            ),
            "Unavailable client",
        )
        payload = {"mac": mac, "wan": target}
        mg.preflight(r, s.DEV, "xqsystem/set_mac_filter", payload, d[s.DEV])
        s.save(
            r,
            s.DEV,
            "xqsystem/set_mac_filter",
            payload,
            lambda x: mg.device_permission(x, mac, r.client_mac) == target,
            True,
        )
    else:
        abort(400)


def create_app(host, code):
    app = Flask(__name__, static_folder=None)
    app.jinja_env.globals["machine"] = (
        "Windows PC" if sys.platform == "win32" else "LAN server"
    )
    app.config["MAX_CONTENT_LENGTH"] = 4096
    from flask import g, send_file
    from werkzeug.datastructures import MultiDict

    from web_screens import BrowserScreens

    sessions = {}
    health_monitors = {}

    def monitor_health(key, client, initial=None):
        import health_monitor
        if key in health_monitors or app.testing:
            return

        def active():
            entry = sessions.get(key)
            screen = screens.get(key)
            return (entry is not None and entry[0] is client
                    and entry[1] > time.monotonic()
                    and not (screen and (screen.busy or screen.executing or screen.signed_out)))

        client._health_monitoring = True
        health_monitors[key] = health_monitor.Monitor(client, active).start(initial)

    # Only devices paired with the host code can return to the router picker.
    # A single-use QR sign-in is limited to its original router.
    paired_sessions = set()
    app.printer_watches = {}

    def watch_printers(ip):
        import printer_watch
        with lock:
            if ip not in app.printer_watches:
                monitor = printer_watch.Watch(ip)
                app.printer_watches[ip] = monitor
                monitor.start()

    app.watch_printers = watch_printers
    screens = {}
    issues = []
    pending = {}
    messages = {}
    lock = threading.RLock()
    authority = f"{host}:8443"

    ticket = None

    def revoke():
        nonlocal ticket
        with lock:
            if ticket:
                ticket[2].session.close()
                ticket = None

    def issue(ip, password, username="admin"):
        nonlocal ticket
        ip = router.address(ip)
        book = routers()
        if not password or ip not in book:
            raise ValueError("Choose a configured router and enter its password.")
        client = router.Router(ip, book[ip][1])
        try:
            client.login(password, username)
            client.api(s.STATUS)
        except Exception:
            client.session.close()
            raise
        with lock:
            if time.monotonic() < draining_until:
                client.session.close()
                raise RuntimeError("Dashboard update in progress")
            revoke()
            secret = secrets.token_urlsafe(32)
            ticket = (secret, time.monotonic() + 90, client)
            return f"https://{authority}/signin#{secret}"

    app.issue_login = issue
    app.cancel_login = revoke
    app.login_available = lambda: ticket is not None and time.monotonic() < ticket[1]

    @app.route("/signin", methods=["GET", "POST"])
    def signin():
        nonlocal ticket
        if request.method == "GET":
            return render_template("signin.html")
        with lock:
            expire()
            if not ticket or not secrets.compare_digest(
                request.form.get("ticket", "").encode(), ticket[0].encode()
            ):
                return (
                    "Login QR expired or already used. Generate another on the host.",
                    403,
                )
            if len(sessions) >= 12 or request.cookies.get(COOKIE) in sessions:
                return (
                    "Sign out of the current dashboard or close an active session first.",
                    409,
                )
            client = ticket[2]
            ticket = None
            token = secrets.token_urlsafe(32)
            sessions[token] = (
                client,
                time.monotonic() + 900,
                secrets.token_urlsafe(24),
            )
            response = redirect("/", 303)
            response.set_cookie(
                COOKIE, token, secure=True, httponly=True, samesite="Strict"
            )
            return response

    def discard(key):
        paired_sessions.discard(key)
        messages.pop(key, None)
        monitor = health_monitors.pop(key, None)
        if monitor:
            monitor.stop.set()
        item = sessions.pop(key, None)
        if item:
            screen = screens.pop(key, None)
            try:
                if screen:
                    screen.close()
            except Exception:
                issues.append(
                    f"Check routing policy on {item[0].host}. Cleanup unconfirmed."
                )
            finally:
                item[0].session.close()

    def shutdown():
        with lock:
            for monitor in app.printer_watches.values():
                monitor.stop.set()
            revoke()
            for key in list(sessions):
                discard(key)
            return list(issues)

    app.shutdown = shutdown

    def expire():
        with lock:
            if ticket and not app.login_available():
                revoke()
            for token, deadline in list(pending.items()):
                if deadline <= time.monotonic():
                    pending.pop(token)
            for key, (_, deadline, _) in list(sessions.items()):
                if deadline <= time.monotonic():
                    discard(key)

    app.expire = expire
    draining_until = 0.0

    def prepare_update():
        nonlocal draining_until
        with lock:
            expire()
            if sessions or pending or ticket or issues:
                return False
            draining_until = time.monotonic() + 180
            return True

    app.prepare_update = prepare_update

    @app.after_request
    def secure(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                # Browser form POSTs need the same-origin Origin header.
                "Referrer-Policy": "same-origin",
                "Content-Security-Policy": f"default-src 'none'; connect-src 'self'; script-src 'nonce-{getattr(g, 'nonce', 'none')}'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    @app.errorhandler(403)
    def denied(_):
        return (
            "MyXiaomiRouter declined this request. Open the exact HTTPS address displayed on the host in your regular browser on the same LAN. Allow cookies and pair again.",
            403,
        )

    @app.before_request
    def check_request():
        if request.endpoint == "exchange_names":
            request.max_content_length = name_sync.LIMIT
        g.nonce = secrets.token_hex(16)
        if request.host != authority:
            return (
                "MyXiaomiRouter • Wrong address. Use the exact IP and port shown on the LAN host.",
                403,
            )
        if not ipaddress.ip_address(request.remote_addr).is_private:
            return (
                "MyXiaomiRouter • Local access only. Connect to the same LAN and open the link directly.",
                403,
            )
        post = request.method == "POST"
        if post and request.headers.get("Origin") != "https://" + authority:
            return (
                "MyXiaomiRouter • Browser origin mismatch. Open the HTTPS address directly in a regular browser and retry.",
                403,
            )

    @app.post("/api/names/<ip>")
    def exchange_names(ip):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or len(auth) != 71:
            abort(403)
        try:
            return name_sync.exchange(ip, auth[7:], request.get_json())
        except PermissionError:
            abort(403)
        except (ValueError, TypeError):
            abort(400)

    @app.get("/names/current")
    def current_names():
        with lock:
            expire()
            entry = sessions.get(request.cookies.get(COOKIE, ""))
            if not entry:
                abort(403)
            return name_sync.names(entry[0].host)

    @app.route("/names", methods=["GET","POST"])
    def manage_names():
        session = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            if session not in sessions:
                return redirect("/",303)
            client, _, csrf = sessions[session]
            ip = client.host
        code = notice = ""
        if request.method == "POST":
            if request.form.get("csrf") != csrf:
                abort(403)
            action = request.form.get("action")
            try:
                if action == "host":
                    pin, cert, key = app.sync_identity
                    name_sync.remember_identity(host, cert, key)
                    code = name_sync.issue(ip, host, pin)
                elif action == "disconnect":
                    name_sync.disconnect(ip)
                    notice = "Disconnected. Local names were kept."
                elif action == "join":
                    name_sync.sync(ip,request.form.get("code","").strip())
                    name_sync.start(ip)
                    notice = "Names synchronized."
                else:
                    abort(400)
            except Exception:
                notice = "Could not connect. Check the sync code, router address and host."
        return render_template("names.html",csrf=csrf,host=ip,code=code,
                               sync_qr=segno.make_qr(code, error="m").svg_inline(
                                   scale=5, border=4, light="white", dark="black", omitsize=True) if code else None,
                               notice=notice,status=name_sync.status(ip))

    scan_lock = threading.Lock()

    @app.post("/discover")
    def discover():
        from discovery import find_routers
        key = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            if key not in pending:
                abort(403)
        if not scan_lock.acquire(False):
            return "Discovery already running. Try again shortly.", 429
        try:
            found = find_routers()
        except ValueError as exc:
            return render_template("lan.html", book=routers(), error=str(exc))
        finally:
            scan_lock.release()
        return render_template("lan.html", book=routers(), found=found)

    @app.post("/printer-alerts")
    def printer_alerts():
        key = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            if key not in sessions or request.form.get("csrf") != sessions[key][2]:
                abort(403)
            host = sessions[key][0].host
        watch_printers(host)
        return app.printer_watches[host].alerts()

    @app.post("/traffic")
    def sample_traffic():
        # Polling must never prolong an idle administrator session.
        key = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            screen = screens.get(key)
            if not screen or key not in sessions or request.form.get("csrf") != sessions[key][2]:
                abort(403)
        with screen.cv:
            samples = getattr(screen, "traffic_samples", None)
            if (screen.closing or screen.signed_out or screen.current != "Overview"
                    or not screen.revision or request.form.get("revision") != screen.revision
                    or samples is None):
                abort(409)
            if screen.busy or screen.executing or screen.modal:
                abort(503)
            now = time.monotonic()
            if now - getattr(screen, "last_sample", -10) >= 4:
                screen.last_sample = now
                try:
                    if not monitoring.record(samples, screen.r.api(s.STATUS)):
                        abort(503)
                except (RuntimeError, ValueError, AttributeError):
                    abort(503)
            return traffic.svg(traffic.series(samples)), 200, {"Content-Type": "image/svg+xml"}

    @app.route("/settings", methods=["GET", "POST"])
    def settings_page():
        key = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            if key not in sessions:
                return redirect("/", 303)
            r, _, csrf = sessions[key]
            monitor_health(key, r)
            screen = screens.get(key)
            if any(
                other.r.host == r.host and other is not screen
                for other in screens.values()
            ):
                return (
                    "Another browser is managing this router. Return to its dashboard first.",
                    409,
                )
            if not screen:
                try:
                    supported = s.validated({s.STATUS: r.api(s.STATUS)})
                except (RuntimeError, ValueError, TypeError, AttributeError):
                    discard(key)
                    return redirect("/", 303)
                if request.method != "GET":
                    abort(403)
                screen = screens[key] = BrowserScreens(
                    r, request.remote_addr, compatibility=not supported
                )
                with screen.cv:
                    screen.current = request.args.get("page", "Overview")
                    screen.refresh()
            if request.method == "POST":
                request.max_content_length = 128 * 1024
                if screen.modal and screen.modal[0] == "upload":
                    request.max_content_length = 129 * 1024**2
                if request.form.get("csrf") != csrf:
                    abort(403)
                if request.form.get("cmd") == "download":
                    pair = screen.downloads.get(request.form.get("file"))
                    if not pair or screen.busy or not pair[0].is_file():
                        abort(404)
                    from io import BytesIO

                    return send_file(
                        BytesIO(pair[0].read_bytes()),
                        as_attachment=True,
                        download_name=pair[1],
                    )
                screen.dispatch(MultiDict(request.form), request.files.get("upload"))
                sessions[key] = (r, time.monotonic() + 900, csrf)
                return redirect("/settings", 303)
            sessions[key] = (r, time.monotonic() + 900, csrf)
            return screen.render(csrf)

    @app.route("/", methods=["GET", "POST"])
    def home():
        post = request.method == "POST"
        key = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            entry = sessions.get(key)
            if post and time.monotonic() < draining_until:
                return "Dashboard update in progress. Try again shortly.", 503
            action = request.form.get("action") if post else None
            if action in ("pair", "connect") and (
                entry or (key in pending and action == "pair")
            ):
                return redirect("/", 303)
            if not entry:
                if key not in pending:
                    if (
                        post
                        and action == "pair"
                        and secrets.compare_digest(
                            request.form.get("code", "").strip().encode(), code.encode()
                        )
                        and len(pending) < 50
                    ):
                        token = secrets.token_urlsafe(32)
                        pending[token] = time.monotonic() + 300
                        response = redirect("/", 303)
                        response.set_cookie(
                            COOKIE, token, secure=True, httponly=True, samesite="Strict"
                        )
                        return response
                    return render_template(
                        "lan.html",
                        pair=True,
                        error="Check the pairing code or pair again." if post else "",
                    ), 403 if post else 200
                book = routers()
                error = ""
                if post:
                    if action != "connect":
                        abort(403)
                    ip = request.form.get("host")
                    if ip not in book or len(sessions) >= 12:
                        abort(403)
                    r = None
                    try:
                        r = router.Router(ip, book[ip][1])
                        r.login(request.form["password"], request.form.get("username", "admin"))
                        r.api(s.STATUS)
                    except (RuntimeError, ValueError, KeyError, OSError) as exc:
                        if r:
                            r.session.close()
                        error = str(exc) if isinstance(exc, router.UnsupportedLogin) else "Connection failed. Check the username, password and router certificate on the LAN host."
                    else:
                        token = secrets.token_urlsafe(32)
                        pending.pop(key, None)
                        paired_sessions.add(token)
                        sessions[token] = (
                            r,
                            time.monotonic() + 900,
                            secrets.token_urlsafe(24),
                        )
                        response = redirect("/", 303)
                        response.set_cookie(
                            COOKIE, token, secure=True, httponly=True, samesite="Strict"
                        )
                        return response
                return render_template("lan.html", book=book, error=error)
            r, _, csrf = entry
            if post and request.form.get("csrf") != csrf:
                abort(403)
            if action == "logout":
                discard(key)
                if issues:
                    return issues[-1], 503
                response = redirect("/", 303)
                response.delete_cookie(
                    COOKIE, secure=True, httponly=True, samesite="Strict"
                )
                return response
            if key in screens:
                screen = screens[key]
                if (
                    screen.busy
                    or screen.executing
                    or screen.modal
                    or screen.balance
                    or screen.signed_out
                ):
                    return redirect("/settings", 303)
                screen.close()
                screens.pop(key)
            if post and any(other.r.host == r.host for other in screens.values()):
                abort(409)
            if action == "switch-router":
                if key not in paired_sessions or len(pending) >= 50:
                    abort(403)
                discard(key)
                token = secrets.token_urlsafe(32)
                pending[token] = time.monotonic() + 300
                response = redirect("/", 303)
                response.set_cookie(
                    COOKIE, token, secure=True, httponly=True, samesite="Strict"
                )
                return response
            sessions[key] = (r, time.monotonic() + 900, csrf)
            notice = messages.pop(key, "")
            if post:
                try:
                    change(r, request.form, request.remote_addr)
                    notice = "Change verified on the router."
                except (ValueError, TypeError, KeyError, RuntimeError, AttributeError):
                    notice = "Change unconfirmed. Refresh and check the router before retrying."
                messages[key] = notice
                return redirect("/", 303)
            try:
                readings = read_data(r)
                if not app.testing and key not in health_monitors and s.validated(readings) and s.WAN in readings:
                    readings[s.WAN] = s.primary_status(r, readings[s.WAN])
                monitor_health(key, r, readings)
                data = view(r, readings, request.remote_addr)
            except (ValueError, TypeError, KeyError, RuntimeError, AttributeError):
                discard(key)
                return redirect("/", 303)
            return render_template(
                "lan.html", csrf=csrf, notice=notice,
                switchable=key in paired_sessions and len(routers()) > 1, **data
            )

    return app


def tls(host, folder):
    import ssl

    from cheroot.ssl.builtin import BuiltinSSLAdapter
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name(
        [x509.NameAttribute(x509.NameOID.COMMON_NAME, "MyXiaomiRouter LAN")]
    )
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=1095))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(host))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    c = Path(folder) / "lan.crt"
    k = Path(folder) / "lan.key"
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    k.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    crt, private = name_sync.certificate(host, c.read_bytes(), k.read_bytes())
    if x509.load_pem_x509_certificate(crt).not_valid_after_utc <= now:
        crt,private = c.read_bytes(), k.read_bytes()
        name_sync.remember_identity(host, crt, private)
    c.write_bytes(crt)
    k.write_bytes(private)
    cert = x509.load_pem_x509_certificate(crt)
    adapter = BuiltinSSLAdapter(str(c), str(k))
    adapter.context.minimum_version = ssl.TLSVersion.TLSv1_2
    return adapter, cert.fingerprint(hashes.SHA256()).hex(":").upper()


def lan_addresses():
    """Ask Windows for the local interface used for Xiaomi traffic, without sending packets."""
    candidates = []

    def add(addr):
        try:
            ip = router.address(addr)
            if ip not in candidates:
                candidates.append(ip)
        except ValueError:
            pass

    try:
        targets = list(routers())
    except ValueError:
        targets = []
    for target in dict.fromkeys(["192.168.31.1", *targets]):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect((target, 443))
                add(sock.getsockname()[0])
        except OSError:
            continue
    try:
        for addr in socket.gethostbyname_ex(socket.gethostname())[2]:
            add(addr)
    except OSError:
        pass
    return candidates


def check_page(server):
    import http.client

    host, port = server.bind_addr
    conn = http.client.HTTPSConnection(
        host, port, context=server.check_context, timeout=5
    )
    try:
        conn.request("GET", "/", headers={"Host": host + ":8443"})
        response = conn.getresponse()
        if response.status != 200 or b"Pair with " not in response.read():
            raise RuntimeError("Pairing page unavailable.")
    finally:
        conn.close()


def start_service(host, port=8443):
    import ssl
    from cheroot.wsgi import Server

    code = secrets.token_hex(8)
    service = create_app(host, code)
    for template in ("lan.html", "manage.html"):
        service.jinja_env.get_template(template)
    server = Server((host, port), service)
    # Windowed PyInstaller builds have no stderr. A browser declining the
    # certificate must not kill Cheroot's accept loop while logging the alert.
    if sys.stderr is None:
        server.error_log = lambda *args, **kwargs: None
    with TemporaryDirectory() as folder:
        server.ssl_adapter, fingerprint = tls(host, folder)
        service.sync_identity = (fingerprint, (Path(folder)/"lan.crt").read_bytes(),
                                 (Path(folder)/"lan.key").read_bytes())
        server.check_context = ssl.create_default_context(
            cafile=str(Path(folder) / "lan.crt")
        )
        server.prepare()
    if port:
        name_sync.resume()
    server.worker = threading.Thread(target=server.serve, daemon=True)
    server.worker.start()
    try:
        check_page(server)
    except Exception:
        server.stop()
        raise
    if port and host != "127.0.0.1":
        try:
            service.watch_printers(next(iter(routers())))
        except ValueError:
            pass  # Profile errors are reported at sign-in.
    return server, code, fingerprint


def pairing_qr(host):
    url = f"https://{router.address(host)}:8443"
    return url, segno.make_qr(url, error="m").png_data_uri(scale=5, border=4).split(
        ",", 1
    )[1]


def main(share=None):
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    import appearance
    import lan_profiles
    root.title("MyXiaomiRouter | LAN browser access")
    root.configure(bg="#eff5ff", padx=26, pady=24)
    appearance.install(root)

    def text(value, size=11):
        tk.Label(
            root,
            text=value,
            bg="#eff5ff",
            fg="#12396d",
            font=("Segoe UI", size),
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=6)

    text("MyXiaomiRouter   /   LAN access", 19)
    text(
        "Choose the address on your trusted private LAN. The first choice follows the Windows route to the Xiaomi."
    )
    row = ttk.Frame(root)
    row.pack(anchor="w")
    address = ttk.Combobox(row, width=27)
    address.pack(side="left")

    def refresh():
        ips = lan_addresses()
        address.configure(values=ips)
        address.set(ips[0] if ips else "")

    refresh()
    rescan = ttk.Button(row, text="Refresh addresses", command=refresh)
    rescan.pack(side="left", padx=6)
    controls = ttk.Frame(root)
    controls.pack(anchor="w", pady=4)
    ttk.Button(controls, text="Router profiles", command=lambda: lan_profiles.open_dialog(root)).pack(side="left")
    ttk.Button(controls, text="Light / dark", command=root.toggle_theme).pack(side="left", padx=6)
    text("Only share with trusted administrators. Close this window to stop sharing.")
    details = tk.StringVar()
    url = tk.StringVar()
    server = None

    def probe():
        if not server:
            return
        try:
            check_page(server)
        except (OSError, RuntimeError) as exc:
            messagebox.showerror(
                "Local check failed",
                f"Stop sharing, refresh the address and start again.\n{exc}",
            )
        else:
            messagebox.showinfo(
                "Local HTTPS verified",
                "The pairing page works on this PC. Phone access also requires the same LAN and inbound TCP 8443 on the active firewall profile.",
            )

    def copy_url():
        if url.get():
            root.clipboard_clear()
            root.clipboard_append(url.get())

    def copy_pairing():
        if not server or not pairing.cget("text"):
            return
        try:
            root.clipboard_clear()
            root.clipboard_append(pairing.cget("text"))
        except tk.TclError:
            messagebox.showerror("Clipboard busy", "Try copying the code again.")
            return
        copy_code.config(text="Copied!", state="disabled")
        root.after(
            1800, lambda: copy_code.config(text="Copy pairing code", state="normal")
        )

    def stop():
        nonlocal server
        if server:
            server.stop()
            for issue in server.wsgi_app.shutdown():
                messagebox.showwarning("Router cleanup", issue)
            server = None
        card.pack_forget()
        qr.configure(image="")
        qr.image = None
        pairing.configure(text="")
        details.set("")
        url.set("")
        copy.config(state="disabled")
        check.config(state="disabled")
        rescan.config(state="normal")
        address.config(state="normal")
        toggle.config(text="Start HTTPS sharing")

    def normal_qr():
        if not server:
            return
        server.wsgi_app.cancel_login()
        _, png = pairing_qr(server.bind_addr[0])
        qr.image = tk.PhotoImage(master=root, data=png)
        qr.configure(image=qr.image)
        hint.configure(text="The QR code opens the address only.", fg="#12396d")
        login.config(text="Sign in by QR", state="normal", command=login_qr)

    def login_qr():
        from tkinter import simpledialog

        srv = server
        book = routers()
        ip = next(iter(book))
        if len(book) > 1:
            ip = simpledialog.askstring(
                "Router",
                "Choose a router IP: " + ", ".join(book),
                initialvalue=ip,
                parent=root,
            )
        if not ip or ip not in book:
            return
        protocol = "HTTPS" if book[ip][1] else "HTTP (unencrypted router link)"
        username = simpledialog.askstring("One-time admin QR", "Router username", initialvalue="admin", parent=root)
        if username is None:
            return
        password = simpledialog.askstring(
            "One-time admin QR",
            f"{ip} • {protocol}\nAnyone who scans first gets admin access.\nRouter password",
            show="*",
            parent=root,
        )
        if not password:
            return
        login.config(state="disabled")
        hint.configure(text="Signing in…")
        result = []

        def authenticate():
            try:
                link = srv.wsgi_app.issue_login(ip, password, username)
                if not srv.ready:
                    srv.wsgi_app.cancel_login()
                result.append(
                    segno.make_qr(link, error="m")
                    .png_data_uri(scale=4, border=4)
                    .split(",", 1)[1]
                )
            except Exception:
                result.append(None)

        def poll():
            if server is not srv:
                return
            if not result:
                root.after(150, poll)
                return
            if not result[0]:
                normal_qr()
                messagebox.showerror(
                    "Login failed",
                    "Check the router password, connection and certificate.",
                )
                return
            qr.image = tk.PhotoImage(master=root, data=result[0])
            qr.configure(image=qr.image)
            login.config(text="Cancel login QR", state="normal", command=normal_qr)

            def watch():
                if server is not srv or qr.image is not image:
                    return
                if not srv.wsgi_app.login_available():
                    normal_qr()
                    return
                hint.configure(
                    text="Admin login • Single use • 90 seconds", fg="#a03616"
                )
                root.after(500, watch)

            image = qr.image
            watch()

        threading.Thread(target=authenticate, daemon=True).start()
        poll()

    def start():
        nonlocal server
        if server:
            stop()
            return
        try:
            host = router.address(address.get())
            link, _ = pairing_qr(host)

            server, code, fingerprint = start_service(host)
            import printer_watch
            for watch in list(server.wsgi_app.printer_watches.values()):
                printer_watch.desktop(root, watch)
            normal_qr()
            pairing.configure(text=code)
            card.pack(fill="x", pady=6, before=verification)
            srv = server
            url.set(link)
            copy.config(state="normal")
            check.config(state="normal")
            rescan.config(state="disabled")

            def cleanup():
                if server is srv:
                    threading.Thread(target=srv.wsgi_app.expire, daemon=True).start()
                    root.after(60000, cleanup)

            cleanup()
            details.set(
                f"Verify certificate SHA-256 before pairing\n{fingerprint[:47]}\n{fingerprint[48:]}"
            )
            address.config(state="disabled")
            toggle.config(text="Stop sharing")
        except (OSError, ValueError, RuntimeError, tk.TclError) as e:
            stop()
            advice = {
                10048: "Port 8443 is already in use. Close any other LAN launcher first.",
                10049: "This address is no longer assigned to this PC. Refresh addresses.",
            }
            messagebox.showerror(
                "Cannot start sharing", advice.get(getattr(e, "winerror", 0), str(e))
            )

    toggle = ttk.Button(root, text="Start HTTPS sharing", command=start)
    toggle.pack(anchor="w", pady=8)
    tools = ttk.Frame(root)
    tools.pack(anchor="w")
    ttk.Entry(tools, textvariable=url, width=30, state="readonly").pack(side="left")
    copy = ttk.Button(tools, text="Copy URL", command=copy_url, state="disabled")
    copy.pack(side="left", padx=6)
    check = ttk.Button(tools, text="Check server", command=probe, state="disabled")
    check.pack(side="left")
    text(
        "Use the same trusted LAN. If only the phone fails, check Wi-Fi isolation and firewall access for TCP 8443.",
        10,
    )
    card = tk.Frame(root, bg="white")
    qr = tk.Label(card, bg="white", borderwidth=0)
    qr.pack(side="left", padx=5)

    def caption(value, size, color="#12396d"):
        label = tk.Label(
            card,
            text=value,
            font=("Segoe UI", size),
            fg=color,
            bg="white",
            justify="left",
        )
        label.pack(anchor="w", pady=2)
        return label

    caption("Local HTTPS verified on this PC", 10, "#086854")
    caption("Scan with your phone", 14)
    hint = caption("The QR code opens the address only.", 10)
    caption("Pairing code", 10)
    pairing = caption("", 14, "#1454be")
    actions = tk.Frame(card, bg="white")
    actions.pack(anchor="w", pady=4)
    copy_code = ttk.Button(actions, text="Copy pairing code", command=copy_pairing)
    copy_code.pack(side="left", padx=(0, 6))
    login = ttk.Button(actions, text="Sign in by QR", command=login_qr)
    login.pack(side="left")
    verification = tk.Label(
        root,
        textvariable=details,
        bg="#eff5ff",
        fg="#103971",
        font=("Consolas", 12),
        justify="left",
        wraplength=510,
    )
    verification.pack(anchor="w")
    root.protocol("WM_DELETE_WINDOW", lambda: (stop(), root.destroy()))
    if sys.platform == "win32":
        import windows_updates

        windows_updates.attach(root, "MyXiaomiRouter-LAN.exe")
    if share:
        address.set(share)
        root.after_idle(start)
    root.mainloop()


def self_test():
    """Exercise the same startup and shutdown sequence as the Windows launcher."""
    import ssl

    pairing_qr("192.168.31.50")
    server, _, _ = start_service("127.0.0.1", 0)
    try:
        with socket.create_connection(server.bind_addr, timeout=3) as sock:
            with ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).wrap_socket(
                sock, server_hostname="127.0.0.1"
            ):
                raise RuntimeError("Unexpected certificate trust")
    except ssl.SSLCertVerificationError:
        pass
    try:
        check_page(server)
    finally:
        server.stop()
        server.wsgi_app.shutdown()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        try:
            self_test()
        except Exception:
            sys.exit(1)
    elif len(sys.argv) == 3 and sys.argv[1] == "--share":
        main(sys.argv[2])
    else:
        main()
