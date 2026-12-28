"""Headless LAN service for Raspberry Pi OS."""

import argparse
import getpass
import json
import os
import shutil
import signal
import socket
import threading
from pathlib import Path

import segno

import lan
import router


def control(app, action):
    if action == "prepare-update":
        return "ready" if app.prepare_update() else "busy"
    if action == "cancel-login":
        app.cancel_login()
        return "Unused admin QR codes cancelled."
    if action == "status":
        return "Pending" if app.login_available() else "None"
    raise ValueError("Unknown dashboard command")


def command(state, action):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(10)
        conn.connect(str(state.with_suffix(".sock")))
        conn.sendall(json.dumps(action).encode() + b"\n")
        with conn.makefile("rb") as stream:
            result = stream.read(128).decode()
    if not result:
        raise RuntimeError("Dashboard command failed.")
    return result


def run(host, state):
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    os.umask(0o077)
    state.unlink(missing_ok=True)
    server, code, fingerprint = lan.start_service(host)
    path = state.with_suffix(".sock")
    path.unlink(missing_ok=True)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(str(path))
        listener.listen(1)
        listener.settimeout(1)
        temp = state.with_suffix(".tmp")
        temp.write_text(json.dumps([host, code, fingerprint]))
        temp.replace(state)
        while not stop.is_set():
            if not server.worker.is_alive():
                raise RuntimeError("HTTPS worker stopped")
            server.wsgi_app.expire()
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            with conn:
                conn.settimeout(5)
                try:
                    with conn.makefile("rb") as stream:
                        payload = json.loads(stream.readline(4096))
                    if isinstance(payload, str):
                        conn.sendall(control(server.wsgi_app, payload).encode())
                        continue
                    ip, pw, username = [*payload, "admin"] if len(payload)==2 else payload
                    del payload
                    try:
                        link = server.wsgi_app.issue_login(ip, pw, username)
                    finally:
                        del pw
                    conn.sendall(link.encode())
                    del link
                except Exception:
                    server.wsgi_app.cancel_login()
    finally:
        listener.close()
        path.unlink(missing_ok=True)
        state.unlink(missing_ok=True)
        server.stop()
        server.wsgi_app.shutdown()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "serve",
            "pair",
            "login",
            "health",
            "status",
            "addresses",
            "cancel-login",
            "prepare-update",
            "profiles",
            "save-profile",
            "remove-profile",
        ],
    )
    parser.add_argument(
        "--address", type=router.address, default=os.environ.get("LAN_ADDRESS")
    )
    parser.add_argument("--router", type=router.address, default="192.168.31.1")
    parser.add_argument("--username", type=router.account, default="admin")
    parser.add_argument("--name")
    parser.add_argument("--https-fingerprint")
    args = parser.parse_args()
    if args.action == "addresses":
        addresses = lan.lan_addresses()
        if not addresses:
            parser.error("No private IPv4 address found. Check Ethernet or Wi-Fi.")
        for ip in addresses:
            print(ip)
        return
    if args.action in ("profiles", "save-profile", "remove-profile"):
        import profiles

        if Path(__file__).parent == Path("/opt/myxiaomi") and not os.environ.get(
            "LOCALAPPDATA"
        ):
            if os.geteuid() == 0 and args.action != "profiles":
                parser.error("Run profile changes as myxiaomi with sudo -u myxiaomi.")
            os.environ["LOCALAPPDATA"] = "/var/lib/myxiaomi"

        if args.action == "remove-profile":
            if (
                not args.name
                or profiles.read().get(args.router, {}).get("name") != args.name
            ):
                parser.error(
                    "Specify the saved profile name and router address to remove it."
                )
            profiles.update(args.router, None)
        elif args.action == "save-profile":
            item = profiles.profile(
                args.name,
                bool(args.https_fingerprint) or router.pin_path(args.router).exists(),
            )
            if args.https_fingerprint:
                pem = router.certificate(args.router)
                if router.fingerprint(pem) != args.https_fingerprint.lower().replace(
                    ":", ""
                ):
                    parser.error(
                        "Verify the router certificate fingerprint independently before saving."
                    )
                router.trust(args.router, pem)
            profiles.update(args.router, item)
        for ip, (name, secure) in lan.routers().items():
            print(ip, "HTTPS" if secure else "HTTP", name)
        return
    state = Path(os.environ.get("RUNTIME_DIRECTORY", "/run/myxiaomi")) / "pair.json"
    if args.action in ("prepare-update", "cancel-login"):
        try:
            print(command(state, args.action))
        except (OSError, RuntimeError):
            parser.error(
                "Dashboard control unavailable. Check service status and permissions."
            )
        return
    if args.action in ("status", "health"):
        import hashlib
        import http.client
        import ssl

        if not state.exists():
            parser.error("Sharing is offline. Check the myxiaomi service or container.")
        host, _, fingerprint = json.loads(state.read_text())
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        conn = http.client.HTTPSConnection(host, 8443, timeout=4, context=context)
        try:
            conn.connect()
            cert = conn.sock.getpeercert(binary_form=True)
            if hashlib.sha256(cert).hexdigest().upper() != fingerprint.replace(":", ""):
                raise RuntimeError("Unexpected LAN certificate")
            conn.request("GET", "/")
            response = conn.getresponse()
            if response.status != 200 or b"Pair with " not in response.read():
                raise RuntimeError("Pairing page unavailable")
        finally:
            conn.close()
        if args.action == "status":
            print(f"Dashboard reachable locally at https://{host}:8443")
            print("Certificate SHA-256", fingerprint)
            print("Unused admin login QR:", command(state, "status"))
            for tool, label in (("ip", "Route checks"), ("ping", "Link quality tests")):
                print(
                    label, "—", tool, "installed" if shutil.which(tool) else "missing"
                )
        return
    if args.action in ("pair", "login"):
        if not state.exists():
            parser.error("Sharing is offline. Check systemctl status myxiaomi.")
        host, code, fingerprint = json.loads(state.read_text())
        url, _ = lan.pairing_qr(host)
        if args.action == "login":
            import sys

            if not sys.stdin.isatty() or not sys.stdout.isatty():
                parser.error("Use an interactive terminal for admin login.")
            print("Verify SHA-256 before opening", fingerprint)
            print(
                "Anyone scanning first gets admin access. Default router link uses HTTP."
            )
            payload = (
                json.dumps([args.router, getpass.getpass("Router password: "), args.username]).encode()
                + b"\n"
            )
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
                conn.settimeout(40)
                conn.connect(str(state.with_suffix(".sock")))
                conn.sendall(payload)
                del payload
                with conn.makefile("rb") as stream:
                    link = stream.read(512).decode()
            if not link.startswith(url + "/signin#"):
                parser.error(
                    "Login failed. Check the router profile, password and certificate."
                )
            segno.make_qr(link, error="m").terminal(compact=True)
            print(
                "Single use. Expires in 90 seconds. Run cancel-login to revoke it sooner."
            )
            return
        segno.make_qr(url, error="m").terminal(compact=True)
        print(
            url, "\nVerify SHA-256 before pairing", fingerprint, "\nPairing code", code
        )
        return
    if not args.address:
        parser.error("Supply --address with the Pi's LAN IPv4 address.")
    run(args.address, state)


if __name__ == "__main__":
    main()
