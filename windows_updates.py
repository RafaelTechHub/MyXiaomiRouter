"""GitHub release updates for the two portable Windows executables only."""

import hashlib
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

VERSION = "v1.0.18"
REPO = "RafaelTechHub/MyXiaomiRouter"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
TESTS = {
    "MyXiaomiRouter.exe": "--credential-self-test",
    "MyXiaomiRouter-LAN.exe": "--self-test",
}
MAX_EXE = 192 * 1024 * 1024


class UpdateError(Exception):
    pass


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(
        r"v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", tag
    ):
        raise UpdateError("Unexpected release version.")
    return tuple(map(int, tag[1:].split(".")))


def asset(release, tag, name, limit):
    matches = [a for a in release["assets"] if a["name"] == name]
    if len(matches) != 1:
        raise UpdateError(f"Release is missing a unique {name}.")
    item = matches[0]
    expected = f"https://github.com/{REPO}/releases/download/{tag}/{name}"
    if (
        item["browser_download_url"] != expected
        or item["state"] != "uploaded"
        or not 0 < item["size"] <= limit
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", item.get("digest") or "")
    ):
        raise UpdateError("Release file metadata could not be verified.")
    return item


def download(session, item, output):
    url = item["browser_download_url"]
    deadline = time.monotonic() + 180
    for _ in range(4):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in {
            "github.com",
            "release-assets.githubusercontent.com",
            "objects.githubusercontent.com",
        }:
            raise UpdateError("Unexpected GitHub download location.")
        with session.get(
            url, allow_redirects=False, stream=True, timeout=(5, 15)
        ) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code != 200:
                raise UpdateError(
                    f"GitHub download failed (HTTP {response.status_code})."
                )
            digest = hashlib.sha256()
            size = 0
            for chunk in response.iter_content(128 * 1024):
                size += len(chunk)
                if size > item["size"] or time.monotonic() > deadline:
                    raise UpdateError("Update exceeded the size or time limit.")
                digest.update(chunk)
                output.write(chunk)
            if size != item["size"] or "sha256:" + digest.hexdigest() != item["digest"]:
                raise UpdateError("Downloaded file failed SHA-256 verification.")
            return
    raise UpdateError("Too many GitHub redirects.")


def test_build(path, name):
    # Run the new one-file bootloader independently of the current PyInstaller bundle.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    result = subprocess.run(
        [str(path), TESTS[name]],
        cwd=path.parent,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=90,
        check=False,
    )
    if result.returncode:
        raise UpdateError("New executable failed its self-test.")


def install(target, staged, initial):
    # Keep both names in the same directory. Windows can rename a running
    # application, but typically does not allow overwriting a mapped image.
    previous = target.with_suffix(".previous.exe")
    if not os.path.samestat(initial, target.stat()) or target.is_symlink():
        raise UpdateError("Another instance changed the application. Reopen it.")
    # Do not overwrite someone else's backup or a second running copy.
    if os.path.lexists(previous):
        previous = target.with_suffix(f".{VERSION}.previous.exe")
        if os.path.lexists(previous):
            raise UpdateError("Move the existing version backup and try again.")
    target.rename(previous)
    if not os.path.samestat(initial, previous.stat()):
        previous.rename(target)
        raise UpdateError("The executable changed. Reopen the application.")
    try:
        staged.rename(target)
    except OSError:
        if not target.exists():
            previous.rename(target)
        raise


def check(target, name, initial, progress, cancelled):
    import io

    if name not in TESTS:
        raise UpdateError("Unknown Windows application.")
    with requests.Session() as session:
        session.trust_env = False
        session.headers["User-Agent"] = f"MyXiaomiRouter/{VERSION}"
        with session.get(API, timeout=(5, 12), allow_redirects=False) as response:
            if response.status_code != 200:
                raise UpdateError(f"GitHub check failed (HTTP {response.status_code}).")
            release = response.json()
        tag = release["tag_name"]
        if (
            release["draft"]
            or release["prerelease"]
            or version(tag) <= version(VERSION)
        ):
            return None
        binary = asset(release, tag, name, MAX_EXE)
        manifest = asset(release, tag, "SHA256SUMS.txt", 65536)
        if cancelled.is_set():
            return None
        progress(f"Verifying {tag}…")
        sums = io.BytesIO()
        download(session, manifest, sums)
        lines = [line.split() for line in sums.getvalue().decode("ascii").splitlines()]
        if [line for line in lines if line and line[-1] == name] != [
            [binary["digest"][7:], name]
        ]:
            raise UpdateError("The release checksums do not match GitHub.")
        with tempfile.TemporaryDirectory(prefix=".mxr-", dir=target.parent) as folder:
            staged = Path(folder) / name
            progress(f"Downloading {tag}…")
            with staged.open("xb") as out:
                download(session, binary, out)
                out.flush()
                os.fsync(out.fileno())
            if cancelled.is_set():
                return None
            progress(f"Testing {tag}…")
            test_build(staged, name)
            if cancelled.is_set():
                return None
            if hashlib.sha256(staged.read_bytes()).hexdigest() != binary["digest"][7:]:
                raise UpdateError("The staged executable changed.")
            install(target, staged, initial)
            return tag


def attach(root, name):
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    import tkinter as tk
    from tkinter import messagebox

    target = Path(sys.executable)
    initial = target.stat()
    disabled = (
        Path(os.environ.get("LOCALAPPDATA", Path.home()))
        / "MyXiaomiRouter"
        / (name + ".updates-off")
    )
    bar = tk.Menu(root, tearoff=False)
    menu = tk.Menu(bar, tearoff=False)
    bar.add_cascade(label=f"Updates  ·  {VERSION}", menu=menu)
    root.config(menu=bar)
    enabled = tk.BooleanVar(root, value=not disabled.exists())
    events = queue.Queue()
    running = False
    installed = False
    manual = False
    cancel = threading.Event()
    status = "No check yet"

    def toggle():
        try:
            if enabled.get():
                disabled.unlink(missing_ok=True)
                start()
            else:
                disabled.parent.mkdir(parents=True, exist_ok=True)
                disabled.touch()
                if not manual:
                    cancel.set()
        except OSError:
            enabled.set(not disabled.exists())
            messagebox.showerror(
                "Updates", "Could not save your update preference.", parent=root
            )

    def worker():
        try:
            tag = check(
                target, name, initial, lambda msg: events.put(("progress", msg)), cancel
            )
            events.put(
                (
                    "installed" if tag else "done",
                    tag or ("Check cancelled" if cancel.is_set() else "Up to date"),
                )
            )
        except UpdateError as exc:
            events.put(("error", str(exc)))
        except requests.RequestException:
            events.put(
                ("error", "Cannot reach GitHub. Check your internet connection.")
            )
        except PermissionError:
            events.put(
                (
                    "error",
                    "Cannot replace the executable. Use a writable folder and check for locked files.",
                )
            )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            subprocess.SubprocessError,
        ):
            events.put(
                ("error", "Update failed. Check the installation folder and try again.")
            )

    def poll():
        nonlocal running, installed, status
        try:
            kind, value = events.get_nowait()
        except queue.Empty:
            root.after(250, poll)
            return
        status = value
        if kind == "installed":
            installed = True
            status = f"{value} installed. Reopen to use it."
            bar.entryconfigure(0, label=f"Updates  ·  {value} ready")
        menu.entryconfigure(0, label=status)
        if kind == "progress":
            root.after(100, poll)
            return
        running = False
        if not installed:
            menu.entryconfigure(1, state="normal")
        if manual:
            messagebox.showinfo("Windows application updates", status, parent=root)

    def start(user=False):
        nonlocal running, manual
        if running or installed or not (user or enabled.get()):
            return
        running = True
        manual = user
        cancel.clear()
        menu.entryconfigure(1, state="disabled")
        menu.entryconfigure(0, label="Checking GitHub…")
        threading.Thread(target=worker, name="Windows updates", daemon=False).start()
        root.after(250, poll)

    def daily():
        start()
        root.after(24 * 60 * 60 * 1000, daily)

    menu.add_command(label=status, state="disabled")
    menu.add_command(label="Check for updates now", command=lambda: start(True))
    menu.add_checkbutton(
        label="Automatically download and install", variable=enabled, command=toggle
    )
    menu.add_separator()
    menu.add_command(
        label="How updates work",
        command=lambda: messagebox.showinfo(
            "Windows application updates",
            "This app checks GitHub at startup and daily. A verified build replaces this executable without closing your session. Reopen to use it. Your profiles, certificates and saved logins stay in place. The previous build is kept beside the app.",
            parent=root,
        ),
    )
    if target.name.lower().endswith(".previous.exe"):
        menu.entryconfigure(0, label="Backup build • updates paused")
        menu.entryconfigure(1, state="disabled")
        menu.entryconfigure(2, state="disabled")
    else:
        root.after(1800, daily)
