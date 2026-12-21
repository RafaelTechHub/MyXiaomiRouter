"""Headless LAN service for Raspberry Pi OS."""

import argparse
import json
import os
from pathlib import Path
import signal
import socket
import getpass
import threading

import segno

import lan
import router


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
                        ip, pw = json.loads(stream.readline(4096))
                    try:
                        link = server.wsgi_app.issue_login(ip, pw)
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
    parser.add_argument("action", choices=["serve", "pair", "login", "health"])
    parser.add_argument(
        "--address", type=router.address, default=os.environ.get("LAN_ADDRESS")
    )
    parser.add_argument("--router", type=router.address, default="192.168.31.1")
    args = parser.parse_args()
    state = Path(os.environ.get("RUNTIME_DIRECTORY", "/run/myxiaomi")) / "pair.json"
    if args.action == "health":
        import ssl
        import hashlib
        import http.client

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
                json.dumps([args.router, getpass.getpass("Router password: ")]).encode()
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
            print("Single use. Expires in 90 seconds.")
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
