"""Optional host-side Raspberry Pi OS printer setup. Run with sudo python3 -I."""
from pathlib import Path
import ipaddress
import os
import re
import subprocess
from urllib.parse import urlsplit


def run(*args):
    return subprocess.check_output(args, text=True, timeout=90).strip()


def choose(items):
    if not items:
        raise SystemExit("No matches. Check the USB cable or install the printer manufacturer's driver.")
    for i, item in enumerate(items, 1):
        print(i, item)
    selection = input("Select number: ")
    if not selection.isdecimal() or not 1 <= int(selection) <= len(items):
        raise SystemExit("Invalid selection.")
    return items[int(selection)-1]


def endpoint(uri):
    parsed = urlsplit(uri)
    if parsed.scheme not in ("ipp", "ipps") or not re.fullmatch(r"[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", parsed.netloc):
        raise ValueError("Use ipp://printer.local/ipp/print or a private IP address.")
    if not re.fullmatch(r"/[a-zA-Z0-9_./-]+", parsed.path) or parsed.query or parsed.fragment:
        raise ValueError("Invalid printer path.")
    if parsed.port == 0:
        raise ValueError("Invalid printer port.")
    if not parsed.hostname.endswith(".local"):
        ip = ipaddress.IPv4Address(parsed.hostname)
        if not any(ip in ipaddress.ip_network(n) for n in ("192.168.0.0/16","172.16.0.0/12","10.0.0.0/8")):
            raise ValueError("Use the printer's private IPv4 address.")
    return uri


def main():
    model = Path("/proc/device-tree/model")
    if not model.exists() or not model.read_bytes().startswith(b"Raspberry Pi"):
        raise SystemExit("Run on the Raspberry Pi host, outside Docker.")
    if os.geteuid():
        raise SystemExit("Run sudo python3 -I setup-print.py")
    os.environ.clear()
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LC_ALL="C", HOME="/root")
    if input("Install CUPS, printer drivers and Avahi on this Pi? [y/N] ").lower() != "y":
        return
    subprocess.run(["apt-get", "update"], check=True)
    subprocess.run(["apt-get", "install", "-y", "cups", "printer-driver-all", "avahi-daemon"], check=True)
    run("systemctl", "enable", "--now", "cups", "avahi-daemon")
    existing = run("lpstat", "-e")
    print(existing or "No queues configured")
    name = input("New queue name (example Office): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", name):
        raise SystemExit("Invalid name.")
    if name.lower() in {line.split()[0].lower() for line in existing.splitlines() if line}:
        raise SystemExit("Already configured. No existing queue was changed.")
    if choose(["USB", "Network (IPP Everywhere)"]) == "USB":
        uri = choose([s.split()[1] for s in run("lpinfo", "-v").splitlines() if s.startswith("direct usb://")])
        keyword = input("Driver model search: ").strip().lower()
        if not keyword:
            raise SystemExit("Enter a model name.")
        driver = choose([s for s in run("lpinfo", "-m").splitlines() if keyword in s.lower()]).split()[0]
    else:
        uri = endpoint(input("Network printer URI (ipp://192.168.1.40/ipp/print): ").strip())
        driver = "everywhere"
    print("Sharing allows printing from directly connected networks, including other queues marked shared.")
    if input(f"Create {name} and enable sharing on this trusted LAN? [y/N] ").lower() != "y":
        return
    run("lpadmin", "-p", name, "-E", "-v", uri, "-m", driver, "-o", "printer-is-shared=true")
    run("cupsctl", "--share-printers")
    print(run("lpstat", "-p", name))
    print(f"Use ipp://<Pi-IP>:631/printers/{name} or select the Pi in the MyXiaomiRouter map.")
    print(f"Stop sharing this queue with sudo lpadmin -p {name} -o printer-is-shared=false")


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError, ValueError, OSError) as error:
        raise SystemExit(str(error))
