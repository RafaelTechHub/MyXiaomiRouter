"""Windows LAN launcher profile editor. Uses the desktop address book."""

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import profiles
import router


def save(host, name):
    ip = router.address(host)
    old = profiles.read().get(ip, {})
    secure = router.pin_path(ip).exists() or old.get("https", False)
    return profiles.update(ip, profiles.profile(name, secure))


def review(host, pem, confirm):
    ip = router.address(host)
    digest = router.fingerprint(pem).upper()
    path = router.pin_path(ip)
    previous = path.read_text(encoding="ascii").strip().upper() if path.exists() else ""
    warning = (
        "The saved certificate has changed. " if previous and previous != digest else ""
    )
    text = "\n".join(
        " ".join(digest[j : j + 4] for j in range(i, i + 32, 4)) for i in (0, 32)
    )
    if not confirm(
        f"{warning}Verify the SHA-256 fingerprint for {ip} against a trusted copy.\n\n{text}\n\nSave this fingerprint and use HTTPS for this address?"
    ):
        return False
    router.trust(ip, pem)
    return True


def open_dialog(root):
    try:
        book = profiles.read()
    except ValueError as exc:
        messagebox.showerror("Router profiles", str(exc), parent=root)
        return
    win = tk.Toplevel(root)
    win.title("Router profiles")
    win.transient(root)
    win.grab_set()
    frame = ttk.Frame(win, padding=20)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    selector = ttk.Combobox(frame, state="readonly", width=44)
    address = ttk.Entry(frame)
    name = ttk.Entry(frame)
    for i, (caption, widget) in enumerate(
        (("Profile", selector), ("Router IPv4", address), ("Name", name))
    ):
        ttk.Label(frame, text=caption).grid(row=i, column=0, padx=(0, 12), sticky="w")
        widget.grid(row=i, column=1, sticky="ew", pady=5)
    note = ttk.Label(frame, wraplength=415)
    note.grid(row=3, columnspan=2, sticky="w", pady=10)
    buttons = ttk.Frame(frame)
    buttons.grid(row=4, columnspan=2, sticky="ew")

    def select(event=None):
        idx = selector.current()
        ip = list(book)[idx - 1] if idx > 0 else ""
        address.configure(state="normal")
        address.delete(0, "end")
        address.insert(0, ip)
        if ip:
            address.configure(state="readonly")
        name.delete(0, "end")
        name.insert(0, book.get(ip, {}).get("name", ""))
        remove.configure(state="normal" if ip else "disabled")
        secure = ip and (router.pin_path(ip).exists() or book[ip]["https"])
        note.configure(
            text="HTTPS enabled."
            if secure
            else "HTTP sends settings in clear text. Review a certificate to enable HTTPS."
        )

    def reload(ip=""):
        selector.configure(
            values=["New router"] + [f"{v['name']} · {k}" for k, v in book.items()]
        )
        selector.current(list(book).index(ip) + 1 if ip in book else 0)
        select()

    def edit(delete=False):
        nonlocal book
        try:
            ip = router.address(address.get())
            if profiles.read().get(ip) != book.get(ip):
                raise ValueError("Profiles changed. Reopen this window to refresh.")
            if delete:
                if ip not in book or not messagebox.askyesno(
                    "Remove profile?",
                    f"Remove {ip}? Saved logins and certificate pins are kept. The default Xiaomi address remains available.",
                    parent=win,
                    default="no",
                ):
                    return
                book = profiles.update(ip, None)
            else:
                if selector.current() == 0 and ip in book:
                    raise ValueError("Select the existing profile to edit it.")
                book = save(ip, name.get())
            reload(ip)
            note.configure(
                text="Profile removed."
                if delete
                else "Profile saved. Reopen the browser sign-in page to refresh."
            )
        except (ValueError, OSError) as exc:
            note.configure(text=str(exc))

    def check():
        try:
            ip = router.address(address.get())
        except ValueError as exc:
            note.configure(text=str(exc))
            return
        results = queue.Queue()

        def fetch():
            try:
                results.put(router.certificate(ip))
            except (ValueError, OSError, RuntimeError):
                results.put(None)

        def poll():
            if results.empty():
                win.after(80, poll)
                return
            pem = results.get()
            cert.configure(state="normal")
            if address.get().strip() != ip:
                return
            if not pem:
                note.configure(
                    text="Cannot read the router certificate. Check HTTPS and the address."
                )
                return

            def confirm(prompt):
                return messagebox.askyesno(
                    "Trust router certificate?", prompt, parent=win, default="no"
                )

            try:
                accepted = review(ip, pem, confirm)
                note.configure(
                    text="HTTPS fingerprint saved. Save the profile to keep its name."
                    if accepted
                    else "Certificate unchanged."
                )
            except (ValueError, OSError):
                note.configure(text="Could not save the certificate fingerprint.")

        note.configure(text="Reading router certificate…")
        cert.configure(state="disabled")
        threading.Thread(target=fetch, daemon=True).start()
        poll()

    cert = ttk.Button(buttons, text="Review certificate", command=check)
    cert.pack(side="left")
    remove = ttk.Button(buttons, text="Remove", command=lambda: edit(True))
    remove.pack(side="left", padx=6)
    ttk.Button(buttons, text="Save profile", command=edit).pack(side="left")
    ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
    selector.bind("<<ComboboxSelected>>", select)
    reload()
    address.focus_set()
    return win
