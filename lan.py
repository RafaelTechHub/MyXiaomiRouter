"""Opt-in LAN HTTPS companion. One authenticated router session per browser."""

import datetime as dt
import ipaddress
import secrets
import socket
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from flask import Flask, abort, redirect, render_template, request

import management as mg
import profiles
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
                x.get("name") or x.get("oname") or "Unknown",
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
                name,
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
        "editable": s.validated(d),
        "host": r.host,
        "name": d.get(s.NAME, {}).get("name") or r.host,
        "rename": "locale" in d.get(s.NAME, {}),
        "down": speed("downspeed"),
        "up": speed("upspeed"),
        "online": sum(x[3] for x in devices) if s.DEV in d else "—",
        "devices": devices,
        "links": links,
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
    app.config["MAX_CONTENT_LENGTH"] = 4096
    from flask import g, send_file
    from werkzeug.datastructures import MultiDict

    from web_screens import BrowserScreens

    sessions = {}
    screens = {}
    issues = []
    pending = {}
    messages = {}
    lock = threading.RLock()
    authority = f"{host}:8443"

    def discard(key):
        messages.pop(key, None)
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
            for key in list(sessions):
                discard(key)
            return list(issues)

    app.shutdown = shutdown

    def expire():
        with lock:
            for token, deadline in list(pending.items()):
                if deadline <= time.monotonic():
                    pending.pop(token)
            for key, (_, deadline, _) in list(sessions.items()):
                if deadline <= time.monotonic():
                    discard(key)

    app.expire = expire

    @app.after_request
    def secure(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{getattr(g, 'nonce', 'none')}'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    @app.before_request
    def check_request():
        g.nonce = secrets.token_hex(16)
        if (
            request.host != authority
            or not ipaddress.ip_address(request.remote_addr).is_private
        ):
            abort(403)
        post = request.method == "POST"
        if post and request.headers.get("Origin") != "https://" + authority:
            abort(403)

    @app.route("/settings", methods=["GET", "POST"])
    def settings_page():
        key = request.cookies.get(COOKIE, "")
        with lock:
            expire()
            if key not in sessions:
                return redirect("/", 303)
            r, _, csrf = sessions[key]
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
                if request.method != "GET" or not supported:
                    abort(403)
                screen = screens[key] = BrowserScreens(r, request.remote_addr)
                with screen.cv:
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
            action = request.form.get("action") if post else None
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
                        r.login(request.form["password"])
                        r.api(s.STATUS)
                    except (RuntimeError, ValueError, KeyError, OSError):
                        if r:
                            r.session.close()
                        error = "Connection failed. Check your password and the router certificate in the Windows app."
                    else:
                        token = secrets.token_urlsafe(32)
                        pending.pop(key, None)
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
                data = view(r, read_data(r), request.remote_addr)
            except (ValueError, TypeError, KeyError, RuntimeError, AttributeError):
                discard(key)
                return redirect("/", 303)
            return render_template("lan.html", csrf=csrf, notice=notice, **data)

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
        .not_valid_after(now + dt.timedelta(days=30))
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
        if response.status != 200 or b"Pair with Windows PC" not in response.read():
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
    with TemporaryDirectory() as folder:
        server.ssl_adapter, fingerprint = tls(host, folder)
        server.check_context = ssl.create_default_context(
            cafile=str(Path(folder) / "lan.crt")
        )
        server.prepare()
    server.worker = threading.Thread(target=server.serve, daemon=True)
    server.worker.start()
    try:
        check_page(server)
    except Exception:
        server.stop()
        raise
    return server, code, fingerprint


def main():
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("MyXiaomiRouter | LAN browser access")
    root.configure(bg="#eff5ff", padx=26, pady=24)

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
                "The pairing page works on this PC. Phone access also requires the same LAN and inbound TCP 8443 on the Private firewall profile.",
            )

    def copy_url():
        if url.get():
            root.clipboard_clear()
            root.clipboard_append(url.get())

    def stop():
        nonlocal server
        if server:
            server.stop()
            for issue in server.wsgi_app.shutdown():
                messagebox.showwarning("Router cleanup", issue)
            server = None
        details.set("")
        url.set("")
        copy.config(state="disabled")
        check.config(state="disabled")
        rescan.config(state="normal")
        address.config(state="normal")
        toggle.config(text="Start HTTPS sharing")

    def start():
        nonlocal server
        if server:
            stop()
            return
        try:
            host = router.address(address.get())
            server, code, fingerprint = start_service(host)
            srv = server
            url.set(f"https://{host}:8443")
            copy.config(state="normal")
            check.config(state="normal")
            rescan.config(state="disabled")

            def cleanup():
                if server is srv:
                    threading.Thread(target=srv.wsgi_app.expire, daemon=True).start()
                    root.after(60000, cleanup)

            cleanup()
            details.set(
                f"Local HTTPS verified on this PC\n\nPairing code    {code}\n\nSelf-signed certificate • Verify SHA-256 before signing in\n{fingerprint}"
            )
            address.config(state="disabled")
            toggle.config(text="Stop sharing")
        except (OSError, ValueError, RuntimeError) as e:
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
        "On another device, use the same private LAN and the full https:// address. If the local check passes but the phone cannot connect, check Wi-Fi isolation and the Private firewall profile. No firewall settings are changed.",
        10,
    )
    tk.Label(
        root,
        textvariable=details,
        bg="#eff5ff",
        fg="#103971",
        font=("Consolas", 12),
        justify="left",
        wraplength=510,
    ).pack(anchor="w")
    root.protocol("WM_DELETE_WINDOW", lambda: (stop(), root.destroy()))
    root.mainloop()


def self_test():
    """Exercise the same startup and shutdown sequence as the Windows launcher."""
    server, _, _ = start_service("127.0.0.1", 0)
    try:
        check_page(server)
    finally:
        server.stop()
        server.wsgi_app.shutdown()


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--self-test"]:
        try:
            self_test()
        except Exception:
            sys.exit(1)
    else:
        main()
