import sys
import tkinter as tk
from tkinter import ttk, messagebox
import queue, threading, ctypes
from router import Router, vault
import router as transport
import profiles
import compatibility
import connections
import wifi_qr
import wifi_wps
import monitoring
from settings import *
import printer_mdns
import printers
import advanced as adv
import management as mg
import network_setup as setup
import dns_benchmark as bench
import charts, failover, adaptive
from time import monotonic
from tkinter import filedialog, simpledialog

INK = "#10274d"
BLUE = "#185bc4"
BG = "#f1f6fe"
GRAY = "#476183"


def network_snapshot(r):
    data = snapshot(r)
    if getattr(r, "_health_monitoring", False) is True:
        import health_monitor
        health_monitor.save(r.host, data)
    data["_printers"] = printers.monitor(printer_mdns.discover(r.host), getattr(r, "_known_printers", {}), r.host)
    r._known_printers = data["_printers"]
    return data


def panel(parent, bg="white", **kw):
    f = tk.Frame(parent, bg=bg, **kw)
    f.pack(fill="x", pady=5)
    return f


def display_wan(widget, value, limit=None):
    fmt = getattr(widget.winfo_toplevel(), "_wan_text", None)
    return fmt(value, limit) if fmt else value


class _WanText:
    def configure(self, cnf=None, **kw):
        if "text" in kw:
            kw["text"] = display_wan(self, kw["text"])
        return super().configure(cnf, **kw)
    config = configure


class _Label(_WanText, tk.Label):
    pass


class _Button(_WanText, tk.Button):
    pass


def label(parent, text, size=11, color=INK, bold=False, side="top", **kw):
    if kw.get("wraplength") or kw.get("width"):
        kw.setdefault("justify", "left")
    rendered = display_wan(parent, text)
    if rendered != text and not kw.get("width"):
        kw.setdefault("wraplength", 610)
        kw.setdefault("justify", "left")
    w = _Label(
        parent,
        text=rendered,
        bg=parent["bg"],
        fg=color,
        font=("Segoe UI Semibold" if bold else "Segoe UI", size),
        anchor="w",
        **kw,
    )
    w.pack(side=side, fill="x", pady=3)
    return w


def button(parent, text, action, primary=True, side="right"):
    rendered = display_wan(parent, text)
    b = _Button(
        parent,
        text=rendered,
        wraplength=240 if rendered != text else 0,
        command=action,
        relief="flat",
        cursor="hand2",
        bd=0,
        padx=16,
        pady=8,
        bg=BLUE if primary else "#e0ecff",
        fg="white" if primary else INK,
        activebackground="#10499f" if primary else "#cddfff",
        activeforeground="white" if primary else INK,
        font=("Segoe UI Semibold", 10),
    )
    if text in ("Refresh", "Light / dark", "Remove", "Review certificate"):
        from desktop_navigation import icon_action
        icon_action(b, text, "Remove profile" if text == "Remove" else text)
    b.pack(side=side, padx=4, pady=4)
    return b


def field(parent, title, value="", choices=None, secret=False):
    row = panel(parent)
    # Keep a consistent label column, including at larger Windows font sizes.
    caption = label(row, title, 10, INK, side="left", width=24)
    caption.configure(wraplength=round(row.winfo_fpixels("1i") * 1.68))
    var = tk.StringVar(value=value)
    if choices:
        keys = list(choices)
        labels = [display_wan(parent, key) for key in keys]
        if labels == keys:
            w = ttk.Combobox(row, textvariable=var, values=keys, state="readonly")
        else:
            # Bind selections by index so names never reach a saved setting.
            w = ttk.Combobox(row, values=labels, state="readonly")
            def sync(*_):
                if w.winfo_exists():
                    w.set(display_wan(parent, var.get()))
            def select(event):
                index = w.current()
                if index >= 0:
                    var.set(keys[index])
            sync()
            token = var.trace_add("write", sync)
            w.bind("<<ComboboxSelected>>", select)
            w.bind("<Destroy>", lambda e: var.trace_remove("write", token))
    else:
        w = ttk.Entry(row, textvariable=var, show="*" if secret else "")
    if secret and title in ("Wi-Fi password", "Administrator password", "ISP password"):
        from desktop_navigation import GLYPHS, icon_action
        def toggle():
            visible = bool(w.cget("show"))
            w.configure(show="" if visible else "*")
            key = "Hide" if visible else "Show"
            reveal.description = key + " password"
            reveal.configure(text=GLYPHS[key] if reveal.tk.call("tk","windowingsystem")=="win32" else key)
        reveal = tk.Button(row, text="Show", relief="flat", bg="#e0ecff", fg=INK, command=toggle)
        icon_action(reveal, "Show", "Show password")
        reveal.configure(bd=0)
        reveal.pack(side="right", fill="y", padx=(8, 0))
        w.pack(side="left", fill="both", expand=True, ipady=3)
    else:
        w.pack(fill="x", expand=True, ipady=3)
    return var


def clear(frame):
    for w in frame.winfo_children():
        if not isinstance(w, tk.Menu):
            w.destroy()


def inverse(mapping, value):
    return next((k for k, v in mapping.items() if v == value), "")


def rate(v):
    return f"{float(v) * 8 / 1e6:.2f} Mbps"


def failover_status(policy):
    preferred = "WAN" + str(policy["mode"])
    active = bench.active_wan(policy)
    if active == preferred:
        return preferred + " is preferred and active. Load balancing is off."
    if not active:
        return (
            preferred
            + " is preferred. Active uplink unconfirmed. Check uplinks and DNS."
        )
    return f"{preferred} is preferred. Backup {active} is active. Check {preferred} connectivity before switching back."


class App(tk.Tk):
    ui = sys.modules[__name__]
    sections = (
        ("Dashboard", ("Overview", "Network health", "Devices")),
        (
            "Internet",
            (
                "Internet",
                "WAN settings",
                "WAN2 settings",
                "Multi-WAN",
                "Adaptive balancing",
                "Failover test",
                "DNS benchmark",
                "Dynamic DNS",
            ),
        ),
        ("Wireless", ("Wireless", "Wi-Fi features", "Wi-Fi radios")),
        ("Local network", ("Ethernet ports", "DHCP", "Reservations", "Services")),
        (
            "Traffic and security",
            ("Access control", "VPN", "QoS", "Port forwarding", "DMZ"),
        ),
        (
            "Administration",
            ("Management", "System", "Maintenance", "Firmware", "Cloud updates"),
        ),
    )
    pages = [
        "Overview",
        "Devices",
        "Wireless",
        "Wi-Fi features",
        "Internet",
        "DHCP",
        "Reservations",
        "Services",
        "WAN settings",
        "VPN",
        "QoS",
        "Port forwarding",
        "Firmware",
        "Dynamic DNS",
        "Multi-WAN",
        "WAN2 settings",
        "Ethernet ports",
        "DMZ",
        "Access control",
        "Management",
        "System",
        "Cloud updates",
        "Maintenance",
        "Wi-Fi radios",
        "DNS benchmark",
        "Failover test",
        "Adaptive balancing",
        "Network health",
    ]

    def __init__(self):
        super().__init__()
        self.title("MyXiaomiRouter")
        self.geometry(
            f"{min(self.winfo_screenwidth() - 50, 1250)}x{min(self.winfo_screenheight() - 100, 850)}"
        )
        self.minsize(870, 600)
        self.configure(bg=BG)
        self.option_add("*Font", "{Segoe UI} 10")
        self.option_add("*TCombobox*Listbox.font", "{Segoe UI} 10")
        style = ttk.Style()
        style.theme_use("clam")
        style.map(
            "Treeview",
            background=[("selected", BLUE)],
            foreground=[("selected", "white")],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", "#edf4ff")],
            foreground=[("readonly", INK)],
            selectbackground=[("readonly", "#d7e7ff")],
            selectforeground=[("readonly", INK)],
        )
        style.configure(
            "Treeview",
            rowheight=34,
            background="white",
            fieldbackground="white",
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading", background="#e5efff", foreground=INK, padding=7
        )
        style.configure("Treeview", font=("Segoe UI", 10),
                        rowheight=round(self.winfo_fpixels("1i") * 0.37))
        style.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))
        for kind in ("TEntry", "TCombobox"):
            style.configure(kind, padding=(9, 6))
        import appearance
        appearance.install(self)
        self.busy = False
        self.links = {}
        self.balance = None
        self.balance_log = []
        self.balance_status = "Automatic balancing is off"
        self.protocol(
            "WM_DELETE_WINDOW",
            lambda: self.bell() if self.busy else self.stop_balance(self.destroy),
        )
        self.r = None
        self.login()

    def login(self):
        if self.busy:
            return
        if self.balance:
            self.stop_balance(self.login)
            return
        self.balance_log = []
        self.balance_status = "Automatic balancing is off"
        watch = self.__dict__.pop("printer_watch", None)
        if watch:
            watch.stop.set()
        monitor = self.__dict__.pop("health_monitor", None)
        if monitor:
            monitor.stop.set()
        if self.r:
            self.r.session.close()
        self.r = None
        self.__dict__.pop("navigation", None)
        self.links = {}
        self.data = {}
        clear(self)
        import desktop_navigation
        box = desktop_navigation.login_panel(self)
        header = desktop_navigation.login_header(box)
        button(header, "Light / dark", self.toggle_theme, False).pack_configure(padx=0)

        def divider():
            tk.Frame(box, height=1, bg="#e5efff").pack(fill="x", pady=6)

        divider()
        tools = panel(box)
        find = button(tools, "Find routers", self.find_routers, False)
        find.configure(bg="white", fg=BLUE, padx=2, pady=2)
        find.pack_configure(padx=0, pady=0)
        label(tools, "Router sign-in", 13, INK, True, "left")
        row = panel(box)
        self.selector = ttk.Combobox(row, state="readonly", width=24)
        self.selector.pack(side="left", expand=True, fill="both", ipady=3)
        self.selector.bind("<<ComboboxSelected>>", self.select_profile)
        remove = button(row, "Remove", lambda: self.edit_profile(True), False)
        save = button(row, "Save profile", self.edit_profile, False)
        desktop_navigation.icon_action(save, "Save profile")
        for action in (remove, save):
            action.pack_configure(fill="y", padx=(8, 0), pady=0)
        self.host = field(
            box, "Router IP address", getattr(self, "last", "192.168.31.1")
        )
        self.username = field(box, "Router username", "admin")
        self.pw = field(box, "Administrator password", secret=True)
        divider()
        self.secure = tk.BooleanVar(value=transport.pin_path(self.host.get()).exists())
        security = panel(box)
        ttk.Checkbutton(security, text="Use HTTPS", variable=self.secure).pack(
            side="left"
        )
        button(security, "Review certificate", self.review_cert, False).pack_configure(padx=0)
        self.remember = tk.BooleanVar()
        ttk.Checkbutton(
            box, text="Save in Windows Credential Manager", variable=self.remember
        ).pack(anchor="w", pady=8)
        label(
            box,
            "For a saved login, leave the password blank. HTTPS encrypts your settings.",
            10,
            GRAY,
            justify="left", wraplength=round(self.winfo_fpixels("1i") * 5.25),
        )
        row = panel(box)
        connect = button(row, "Connect", self.connect)
        connect.configure(padx=32)
        connect.pack_configure(padx=0)
        forget = button(row, "Forget saved login", self.forget, False, "left")
        forget.configure(bg="white", fg=BLUE, padx=2)
        forget.pack_configure(padx=0)
        self.note = label(box, "Ready to connect", 10, GRAY)
        self.bind("<Return>", lambda e: self.connect())

        self.host.trace_add("write", self.host_changed)
        try:
            self.list_profiles(profiles.read())
        except ValueError as e:
            self.list_profiles({})
            self.note.config(text=str(e))

    def list_profiles(self, book):
        self.book = book
        self.selector.config(
            values=["New router"] + [f"{x['name']}  ·  {ip}" for ip, x in book.items()]
        )
        self.host_changed()

    def find_routers(self):
        from discovery import find_routers

        def show(found):
            if not found:
                self.note.config(text="No gateways advertised. Enter the router IP manually.")
                return
            popup = tk.Toplevel(self)
            popup.title("Find routers")
            popup.transient(self)
            label(popup, "Check the address before signing in. Discovery is unverified.", 10, GRAY)
            def pick(ip):
                self.host.set(ip)
                popup.destroy()
            for ip, hint in found:
                button(panel(popup), f"{hint}   ·   {ip}", lambda v=ip: pick(v), False)

        self.run(find_routers, show, "Looking for advertised LAN gateways…")

    def host_changed(self, *args):
        ip = self.host.get().strip()
        self.pw.set("")
        self.username.set("admin")
        self.remember.set(False)
        self.selector.current(list(self.book).index(ip) + 1 if ip in self.book else 0)
        try:
            self.secure.set(
                self.book.get(ip, {}).get("https", False)
                or transport.pin_path(ip).exists()
            )
        except ValueError:
            self.secure.set(False)

    def select_profile(self, event=None):
        idx = self.selector.current()
        self.host.set(list(self.book)[idx - 1] if idx > 0 else "")
        self.note.config(text="Ready to connect")

    def edit_profile(self, remove=False):
        if self.busy:
            return
        try:
            ip = transport.address(self.host.get())
            item = None
            if remove:
                if ip not in self.book:
                    raise ValueError("Select a saved router first.")
                if not messagebox.askyesno(
                    "Remove profile?",
                    f"Remove {ip} from the list? Saved credentials and certificate pins are kept.",
                    default="no",
                ):
                    return
            else:
                name = simpledialog.askstring(
                    "Save router",
                    f"Name for {ip}",
                    initialvalue=self.book.get(ip, {}).get("name", ""),
                    parent=self,
                )
                if name is None:
                    return
                item = profiles.profile(name, self.secure.get())
            password, remember = self.pw.get(), self.remember.get()
            username = self.username.get()
            self.list_profiles(profiles.update(ip, item))
            if not remove:
                self.username.set(username)
                self.pw.set(password)
                self.remember.set(remember)
            self.note.config(text="Profile removed" if remove else "Profile saved")
        except (ValueError, OSError) as e:
            messagebox.showerror("Router profiles", str(e))

    def review_cert(self):
        host = self.host.get()

        def review(pem):
            digest = transport.fingerprint(pem).upper()
            formatted = "\n".join(
                " ".join(digest[j : j + 4] for j in range(i, i + 32, 4))
                for i in (0, 32)
            )
            if messagebox.askyesno(
                "Trust router certificate?",
                f"Verify the SHA-256 fingerprint for {host} against a trusted copy before accepting.\n\n{formatted}\n\nSave this fingerprint and use HTTPS for this address?",
                default="no",
            ):
                try:
                    transport.trust(host, pem)
                except OSError:
                    messagebox.showerror(
                        "HTTPS", "Could not save the certificate fingerprint."
                    )
                    return
                self.secure.set(True)
                self.note.config(text="Certificate fingerprint saved.")

        self.run(
            lambda: transport.certificate(host), review, "Reading HTTPS certificate…"
        )

    def forget(self):
        if self.busy:
            return
        try:
            vault(self.host.get(), "", self.username.get())
            self.note.config(text="Saved login removed.")
        except Exception as e:
            messagebox.showerror("Credentials", str(e))

    def run(self, job, done, msg="Reading router settings…"):
        if self.busy:
            return
        self.busy = True
        self.note.config(text=msg)
        q = queue.Queue()

        def worker():
            try:
                q.put((True, job()))
            except (RuntimeError, ValueError) as e:
                q.put((False, str(e)))
            except Exception:
                q.put((False, "Unexpected router data. Refresh or reconnect."))

        def poll():
            if q.empty():
                self.after(80, poll)
                return
            ok, result = q.get()
            self.busy = False
            self.note.config(text="Ready" if ok else "Request failed")
            if ok:
                done(result)
            else:
                messagebox.showerror("MyXiaomiRouter", display_wan(self, result))

        threading.Thread(target=worker, daemon=True).start()
        poll()

    def connect(self):
        if self.busy:
            return
        host, pw, remember = self.host.get(), self.pw.get(), self.remember.get()
        username = self.username.get()
        secure = self.secure.get()
        self.pw.set("")

        def job():
            r = Router(host, secure)
            try:
                password = pw or vault(host, username=username)
                require(password, "Enter your router administrator password.")
                r.login(password, username)
                result = network_snapshot(r)
            except Exception:
                r.session.close()
                raise
            warning = None
            if remember and pw:
                try:
                    vault(host, password, username)
                except RuntimeError as e:
                    warning = str(e)
            return r, result, warning

        def ready(result):
            import health_monitor
            self.dashboard(result[:2])
            client = result[0]
            client._health_monitoring = True
            self.health_monitor = health_monitor.Monitor(
                client, lambda: self.r is client and not self.busy
            ).start(result[1])
            if result[2]:
                messagebox.showwarning(
                    "Connected • Check saved login",
                    result[2] + " You are signed in for this session.",
                )

        self.run(job, ready, "Signing in and detecting features…")

    def dashboard(self, result):
        self.r, self.data = result
        self._wan_text = profiles.wan_formatter(self.r.host)
        if self.ui is sys.modules[__name__] and not self.__dict__.get("printer_watch"):
            import printer_watch
            self.printer_watch = printer_watch.Watch(self.r.host)
            self.printer_watch.start()
            printer_watch.desktop(self, self.printer_watch)
        self.last = self.r.host
        if (
            getattr(self, "pending_region", None)
            and self.pending_region[0] == self.last
        ):
            reported = self.data.get(mg.COUNTRIES, {}).get("current")
            messagebox.showinfo(
                "Wireless region",
                "New region verified."
                if reported == self.pending_region[1]
                else "Region change not confirmed.",
            )
            self.pending_region = None
        if getattr(self, "pending", None) and self.pending[0] == self.last:
            actual = identity(self.data)[1]
            expected = self.pending[1]
            messagebox.showinfo(
                "Firmware check",
                f"Installed version {actual}. Expected {expected}. "
                + ("Version matches." if actual == expected else "Update unconfirmed."),
            )
            self.pending = None
        self.unbind("<Return>")
        clear(self)
        import desktop_navigation
        model, version = identity(self.data)
        self.available = profiles.menu(self.data)
        self.navigation = desktop_navigation.Navigation(self, model, version, validated(self.data))
        main = tk.Frame(self, bg=BG, padx=20, pady=6)
        main.pack(fill="both", expand=True)
        top = panel(main, BG)
        self.toolbar = top
        button(top, "Refresh", self.refresh, False)
        button(top, "Name sync", self.sync_names, False)
        import name_sync
        name_sync.start(self.r.host)
        self._known_labels = name_sync.names(self.r.host)
        top.label_timer = self.after(5000, self.check_labels, top)
        top.bind("<Destroy>", lambda _: self.after_cancel(top.label_timer), add="+")
        self.titlebar = label(top, "", 17, INK, True, "left")
        self.note = label(top, "●  Connected  •  " + ("HTTPS" if self.r.https else "HTTP"),
                          10, BLUE, side="left", wraplength=440)
        self.note.pack_configure(padx=16)
        def fit_status(event):
            space = event.width - self.titlebar.winfo_reqwidth() - 220
            self.note.configure(wraplength=max(140, space))
        top.bind("<Configure>", fit_status, add="+")
        self.canvas = tk.Canvas(main, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(main, command=self.canvas.yview)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=BG)
        win = self.canvas.create_window(0, 0, anchor="nw", window=self.body)
        self.canvas.config(yscrollcommand=scroll.set)
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(win, width=e.width)
        )
        self.body.bind(
            "<Configure>",
            lambda e: self.canvas.config(scrollregion=self.canvas.bbox("all")),
        )
        self.bind(
            "<MouseWheel>",
            lambda e: (
                self.canvas.yview_scroll(-int(e.delta / 120), "units")
                if self.r
                and self.body.winfo_height() > self.canvas.winfo_height()
                and not isinstance(e.widget, ttk.Treeview)
                else None
            ),
        )
        # Tab can move into a setting below the visible portion of a tall form.
        if not getattr(self, "_focus_scroll_bound", False):
            self.bind("<FocusIn>", self.reveal_control, add="+")
            self._focus_scroll_bound = True
        self.show("Overview")

    def refresh(self):
        self.run(lambda: network_snapshot(self.r), self.loaded)

    def loaded(self, d):
        if self.balance and not validated(d):
            self.balance = None
            messagebox.showwarning(
                "Adaptive balancing paused",
                "Router identity changed. Automatic changes stopped. Review weights on the original router.",
            )
        if (
            identity(d) != identity(self.data)
            or validated(d) != validated(self.data)
            or profiles.menu(d) != self.available
        ):
            page = self.current
            self.dashboard((self.r, d))
            if page in self.links:
                self.show(page)
            return
        self.data = d
        self.show(self.current)

    def reveal_control(self, event):
        widget = event.widget
        if not self.canvas.winfo_exists() or not str(widget).startswith(str(self.body) + "."):
            return
        height = self.canvas.winfo_height()
        content = self.body.winfo_height()
        if content <= height:
            return
        top = widget.winfo_rooty() - self.canvas.winfo_rooty()
        bottom = top + widget.winfo_height()
        if top < 0 or bottom > height:
            delta = top - 12 if top < 0 else bottom - height + 12
            self.canvas.yview_moveto((self.canvas.canvasy(0) + delta) / content)

    def card(self, title):
        f = self.ui.panel(self.body, padx=20, pady=16)
        if self.ui is sys.modules[__name__]:
            heading = label(f, title, 14, INK, True, justify="left")
            heading.bind("<Configure>", lambda e: heading.configure(wraplength=max(1, e.width-6)))
            tk.Frame(f, height=1, bg="#e5efff").pack(fill="x", pady=(6, 10))
        else:
            self.ui.label(f, title, 13, INK, True)
        return f

    def facts(self, title, pairs):
        f = self.card(title)
        for k, v in pairs:
            row = self.ui.panel(f)
            self.ui.label(row, k, 10, GRAY, side="left", width=24)
            value = self.ui.label(row, str(v), 11, INK, True, justify="left")
            if isinstance(value, tk.Label):
                value.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(1, e.width-6)))
        return f

    def readonly(self, t):
        def display(v):
            if isinstance(v, list):
                return ", ".join(display(i) for i in v) or "—"
            if isinstance(v, dict):
                return display(v.get("ip"))
            return str(v) if isinstance(v, (str, int, float)) else "—"

        def rows(path, key, fields):
            return [
                tuple(display(x.get(k)) for k in fields.split())
                for x in self.data[path][key]
                if isinstance(x, dict)
            ]

        if t == "Overview":
            model, version = identity(self.data)
            compatibility.render(self)
            monitoring.live(self)
            resources = monitoring.resource_rows()
            if resources:
                self.facts("Dashboard host resources", resources)
            self.facts(
                "Detected router",
                [
                    ("Name", self.data.get(NAME, {}).get("name", "—")),
                    ("Address", self.last),
                    ("Hardware", model),
                    ("Firmware", version),
                    (
                        "Online devices",
                        display((self.data[STATUS].get("count") or {}).get("online"))
                        if isinstance(self.data[STATUS].get("count"), dict)
                        else "—",
                    ),
                    ("Connection", "HTTPS" if self.r.https else "HTTP"),
                ],
            )
            if self.data.get("detected"):
                import model_controls
                model_controls.render(self)
                return
            if self.data.get("forms"):
                return
            self.ui.label(
                self.card("Read-only compatibility mode"),
                "This model or firmware has not been validated for changes. The tabs show the information available from this router. Refresh to check again.",
                11,
                GRAY,
                wraplength=510,
                justify="left",
            )
        elif t == "Devices":
            connections.diagram(self)
            labels = profiles.device_names(self.r.host)
            self.table(
                ("Device", "IP", "MAC", "Status"),
                [
                    (
                        labels.get(profiles.device_key(mac)) or (n if n != "—" else o),
                        ip,
                        mac,
                        {"1": "Online", "0": "Offline"}.get(on, "—"),
                    )
                    for n, o, ip, mac, on in rows(
                        DEV, "list", "name oname ip mac online"
                    )
                ],
            )
        elif t in self.data.get("forms", {}):
            import model_controls
            {"Wireless": self.wifi, "DHCP": self.dhcp, "Internet": lambda: model_controls.wan(self)}[t]()
        elif t == "Wireless":
            self.pair_button()
            self.table(
                ("Network", "Channel", "Security"),
                rows(WIFI, "info", "ssid channel encryption"),
            )
        elif t == "Reservations":
            self.table(("Device", "IP", "MAC"), rows(BIND, "list", "name ip mac"))
        elif t in ("DHCP", "Internet"):
            info = self.data[DHCP if t == "DHCP" else WAN]["info"]
            labels = {
                "lanIp": "LAN address",
                "router": "Router",
                "start": "Pool start",
                "limit": "Pool size",
                "dns1": "Primary DNS",
                "dns2": "Secondary DNS",
                "proto": "Protocol",
                "ipv4": "IPv4",
                "ip": "Address",
                "mask": "Subnet mask",
                "gateway": "Gateway",
                "dns": "DNS",
                "status": "Status",
            }
            self.facts(
                t,
                [
                    (name, display(info[key]))
                    for key, name in labels.items()
                    if key in info
                ],
            )

    def show(self, t):
        if self.busy:
            return
        self.current = t
        self.ui.clear(self.body)
        self.canvas.yview_moveto(0)
        self.titlebar.config(text=t)
        if t == "WAN settings" and getattr(self, "_wan_text", None) and self._wan_text("WAN1") != "WAN1":
            self.titlebar.config(text="WAN1 settings")
        if "navigation" in vars(self):
            self.navigation.select(t)
        if t == "Network health":
            import health_view
            health_view.render(self)
            return
        if not validated(self.data):
            self.readonly(t if t in self.available else "Overview")
            return
        if t in ("VPN", "QoS") and int(
            self.data.get(mg.MULTI, {}).get("multiwan", {}).get("enable", 0)
        ):
            f = self.card(t + " is unavailable while dual WAN is enabled")
            self.ui.button(f, "Review Multi-WAN", lambda: self.show("Multi-WAN"))
            return
        try:
            [
                self.overview,
                self.devices,
                self.wifi,
                self.features,
                self.internet,
                self.dhcp,
                self.bindings,
                self.features,
                self.wan_settings,
                self.vpn,
                self.qos,
                self.forwarding,
                self.firmware,
                self.ddns,
                self.multiwan,
                self.wan2,
                self.ethernet,
                self.dmz,
                self.access,
                self.management_options,
                self.system,
                self.cloud,
                self.maintenance,
                self.radios,
                self.dns_benchmark,
                self.failover_view,
                self.adaptive_view,
            ][self.pages.index(t)]()
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            self.ui.label(
                self.body,
                "Some settings are unavailable on this firmware. Try Refresh.",
                11,
                GRAY,
            )

    def wan_message(self, message):
        # Browser dialogs are formatted when rendered, after dispatch.
        return display_wan(self, message) if self.ui is sys.modules[__name__] else message

    def review_wan(self, title, message, **kwargs):
        message = self.wan_message(message)
        return self.ui.messagebox.askokcancel(title, message, **kwargs)

    def apply(self, title, read, write, data, check, get=False, *, both=False):
        if self.busy:
            return
        if both:
            title += "\nVerify DHCP and manual DNS (8.8.8.8, 8.8.4.4) on both WANs. Restore missing settings after the switch."
        if not self.review_wan(
            "Review changes",
            title
            + "\n\nThis may interrupt network access. Apply to "
            + self.last
            + "?",
            default="cancel",
        ):
            return

        def job():
            if not validated(self.data):
                import model_controls
                return model_controls.apply_form(self.r, self.data, read, write, data, check, get)
            if read == mg.MULTI and write == mg.SET_PS:
                changed = mg.save_dual(self.r, data, self.data[read], both=both)
                verified = "DHCP and Google DNS verified on both WANs. " if both else ""
                if data["enable"] and data["policy[mode]"] in (1, 2):
                    try:
                        live = self.r.api(mg.MULTI)
                        if not mg.dual_matches(live, data):
                            raise ValueError("Policy changed")
                        return verified + failover_status(live["multiwan"]["policy"])
                    except (RuntimeError, ValueError, KeyError, TypeError):
                        return verified + "Preference saved. Active uplink unconfirmed. Check Multi-WAN."
                return verified.strip() or changed
            try:
                mg.preflight(self.r, read, write, data, self.data.get(read))
            except (RuntimeError, ValueError) as e:
                raise RuntimeError("No changes sent. " + str(e)) from None
            except (KeyError, TypeError, AttributeError):
                raise RuntimeError(
                    "No changes sent. Incomplete router status. Refresh first."
                ) from None
            try:
                save(self.r, read, write, data, check, get)
            except RuntimeError as e:
                raise RuntimeError(
                    str(e) + "\nRefresh to check the current state before retrying."
                ) from None
            return True

        def done(changed):
            if isinstance(changed, str):
                self.ui.messagebox.showinfo("Multi-WAN", self.wan_message(changed))
                self.refresh()
                return
            self.ui.messagebox.showinfo(
                "Saved" if changed else "Already configured",
                "Verified the new settings on the router."
                if changed
                else "The router already has these settings. No changes were sent.",
            )
            self.refresh()

        self.run(job, done, "Applying and verifying…")

    def network_map(self, parent):
        state = self.data.get(mg.MULTI, {})
        multi = state.get("multiwan") or {}
        dual = str(multi.get("enable")) == "1"
        policy = multi.get("policy") or {}
        mode = str(policy.get("mode"))
        links = []
        for index, path in enumerate((WAN, mg.WAN2), 1):
            if index == 2 and not dual:
                continue
            role = (
                "Primary"
                if not dual
                else "Sharing"
                if mode == "0"
                else "Preferred"
                if mode == str(index)
                else "Backup"
                if mode in ("1", "2")
                else "Unknown"
            )
            links.append((profiles.wan_label(self.r.host, f"WAN{index}"), role, wan_summary(self.data.get(path))))
        count = (self.data.get(STATUS, {}).get("count") or {}).get("online")
        def toggle_devices(opened):
            self.ui.clear(branch)
            lower = getattr(self, "_overview_tree", None) if self.current == "Overview" else None
            if lower is not None:
                self.ui.clear(lower)
            target = branch if opened else lower
            if target is not None:
                connections.diagram(self, target)

        charts.network_flow(parent, links, count, toggle_devices)
        branch = self.ui.panel(parent)
        actions = self.ui.panel(parent)

        def rename(port):
            name = self.ui.simpledialog.askstring(
                "Name " + port, "Display name (up to 24 characters). Leave blank to reset."
            )
            if name is None:
                return
            try:
                profiles.name_wan(self.r.host, port, name)
                self._wan_text = profiles.wan_formatter(self.r.host)
            except ValueError as error:
                self.ui.messagebox.showwarning("WAN name", str(error))
                return
            self.show(self.current)

        for i in range(len(links)):
            port = f"WAN{i+1}"
            self.ui.button(actions, "Name " + port, lambda key=port: rename(key), False, "left")
        if dual and mode == "0":
            speeds = [str(policy.get(f"bandwidth_wan{i}", "")) for i in (1, 2)]
            if all(v.isdecimal() and len(v) <= 5 and int(v) > 0 for v in speeds):
                charts.weights(parent, speeds)
        elif dual and mode in ("1", "2"):
            self.ui.label(
                parent,
                failover_status(policy),
                10,
                GRAY,
            )

    def uplink_summary(self):
        state = self.data.get(mg.MULTI, {})
        if "multiwan" not in state:
            return
        d = state["multiwan"]
        f = self.card("Internet connections")
        self.ui.label(f, bench.router_policy(state), 10, GRAY)
        dual = int(d["enable"])
        self.network_map(f)
        row = self.ui.panel(f)
        if "DNS benchmark" in self.links:
            self.ui.button(row, "Check DNS", lambda: self.show("DNS benchmark"), False)
        if dual and "Failover test" in self.links:
            self.ui.button(row, "Failover test", lambda: self.show("Failover test"))
            if "Adaptive balancing" in self.links:
                self.ui.button(
                    row, "Link quality", lambda: self.show("Adaptive balancing"), False
                )

    def adaptive_view(self):
        f = self.card("Adaptive load balancing")
        state = self.data.get(mg.MULTI, {}).get("multiwan", {})
        if self.balance is None and (
            not state or mg.dual_configuration(state)[:2] != (1, 0)
        ):
            self.ui.label(
                f, "Requires two online uplinks in load-balancing mode.", 10, GRAY
            )
            self.ui.button(
                self.ui.panel(f), "Review Multi-WAN", lambda: self.show("Multi-WAN")
            )
            return
        cfg = self.balance.expected() if self.balance else mg.dual_configuration(state)
        control = self.balance
        self.ui.label(
            f, self.balance_status, 11, BLUE, True, wraplength=580, justify="left"
        )
        base = control.baseline if control else cfg
        self.ui.label(
            f, f"Baseline    WAN1 {base[3][0]}  /  WAN2 {base[3][1]} Mbps", 10, GRAY
        )
        charts.weights(f, cfg[3])
        if control:
            self.ui.label(
                f,
                f"Every {self.balance_interval} min   •   Loss threshold {control.threshold}%   •   Session only",
                10,
                GRAY,
            )
            self.ui.button(
                self.ui.panel(f), "Stop and restore baseline", self.stop_balance, False
            )
        else:
            threshold = self.ui.field(
                f, "Loss threshold", "3%", ["2%", "3%", "5%", "10%"]
            )
            interval = self.ui.field(
                f, "Check interval", "15 min", ["10 min", "15 min", "30 min", "60 min"]
            )

            def begin(auto):
                if self.busy:
                    return
                message = "Each check temporarily routes the computer running MyXiaomiRouter through each WAN, checks public IPv4 via ipify and pings three providers and your router. The host may lose connectivity. Its temporary rule will be removed after testing."
                if auto:
                    message += f"\n\nWhile signed in, repeat every {interval.get()}. After two poor rounds, halve the affected WAN’s configured capacity to reduce its weight for all devices. Restore after three healthy rounds. Changes may interrupt service. If interrupted, review Multi-WAN."
                if not self.review_wan(
                    "Enable automatic balancing?" if auto else "Test both connections?",
                    message,
                    default="cancel",
                ):
                    return
                manager = adaptive.Controller(cfg, int(threshold.get()[:-1]))
                if auto:
                    self.balance = manager
                    self.balance_interval = int(interval.get().split()[0])
                self.balance_cycle(manager, auto)

            actions = self.ui.panel(f)
            self.ui.button(actions, "Enable automatic…", lambda: begin(True))
            self.ui.button(actions, "Test once…", lambda: begin(False), False)
        self.ui.label(
            f,
            "Each round sends 50 pings per target on each WAN. Decisions require agreement across at least two public targets. A missed LAN reply, unreachable target or ambiguous route prevents an adjustment.",
            10,
            GRAY,
            wraplength=570,
            justify="left",
        )
        if self.balance_log:
            latest = self.balance_log[-1][1]
            rows = []
            for name, items in latest.items():
                for dest, x in zip((*adaptive.TARGETS, "Local router"), items):
                    rows.append(
                        (
                            name,
                            dest,
                            f"{x.received}/{x.sent}",
                            f"{x.loss:.1f}%",
                            f"{x.latency:.1f}" if x.received else "—",
                            f"{x.jitter:.1f}" if x.received > 1 else "—",
                        )
                    )
            self.table(
                ("Link", "Target", "Replies", "Loss", "Median ms", "Jitter ms"), rows
            )
            history = self.card("Recent loss   /   Internet targets")
            charts.loss_history(history, self.balance_log)
            self.table(
                ("Checked", "WAN1 loss", "WAN2 loss", "Decision"),
                [
                    (
                        t,
                        f"{adaptive.combined(a['WAN1']):.2f}%",
                        f"{adaptive.combined(a['WAN2']):.2f}%",
                        decision,
                    )
                    for t, a, decision in reversed(self.balance_log)
                ],
            )
        details = self.card("When weights change")
        self.ui.label(
            details,
            "The healthier path must have at most 1% loss, median latency below 100 ms and jitter below 15 ms. The other path must reach the loss threshold, or show at least twice the latency or jitter with a minimum of 100 ms latency or 30 ms jitter. Two consecutive poor rounds reduce its weight. Three healthy rounds restore the baseline.",
            10,
            GRAY,
            wraplength=570,
            justify="left",
        )

    def balance_cycle(self, manager, auto=True):
        from datetime import datetime

        if auto and manager is not self.balance:
            return
        if self.busy:
            if auto:
                self.after(5000, lambda: self.balance_cycle(manager))
            return
        messages = queue.Queue()
        finished = False
        cancel = threading.Event()

        def cancel_job():
            cancel.set()
            stop_button.config(state="disabled", text="Stopping…")

        stop_button = self.ui.button(self.toolbar, "Stop test", cancel_job, False)

        def progress():
            if finished:
                return
            while not messages.empty():
                self.note.config(text=messages.get_nowait())
            self.after(250, progress)

        def job():
            try:
                result = adaptive.compare(
                    self.r, manager.expected(), 50, messages.put, cancel
                )
                signal = adaptive.assessment(result, manager.threshold)
                description = {
                    "hold": "Mixed evidence",
                    "healthy": "Healthy",
                    "WAN1": "WAN1 weaker",
                    "WAN2": "WAN2 weaker",
                }[signal]
                if auto and not cancel.is_set():
                    target = manager.decide(result, monotonic())
                    if target is not None:
                        messages.put("Verifying updated WAN weights…")
                        manager.apply(self.r, target, monotonic())
                        description = (
                            "Reduced " + target if target else "Baseline restored"
                        )
                return result, description, self.r.api(mg.MULTI)
            except InterruptedError:
                return None, "Cancelled", None
            except Exception as exc:
                return (
                    None,
                    str(exc)
                    if isinstance(exc, (ValueError, RuntimeError))
                    else "Unexpected router data. Check routing policies.",
                    None,
                )

        def done(value):
            nonlocal finished
            finished = True
            stop_button.destroy()
            result, description, live = value
            if description == "Cancelled" or (cancel.is_set() and result):
                self.stop_balance()
                if not self.busy:
                    self.note.config(text="Stopped • Temporary preference removed")
                return
            if not result:
                self.balance_status = "Checks paused • " + description
                if not manager.adjusted:
                    self.balance = None
                self.ui.messagebox.showwarning(
                    "Measurement stopped",
                    self.wan_message(description) + "\nCheck Multi-WAN before retrying.",
                )
            else:
                self.data[mg.MULTI] = live
                stamp = datetime.now().strftime("%H:%M:%S")
                self.balance_log.append((stamp, result, description))
                self.balance_log = self.balance_log[-24:]
                self.balance_status = (
                    ("Automatic • " if auto else "Manual • ")
                    + stamp
                    + "    "
                    + description
                )
                if auto:
                    self.after(
                        self.balance_interval * 60000,
                        lambda: self.balance_cycle(manager),
                    )
            if self.current == "Adaptive balancing":
                self.show(self.current)
            self.note.config(text=self.balance_status)

        self.run(job, done, "Testing WAN quality • Keep MyXiaomiRouter open")
        progress()

    def stop_balance(self, after=None):
        if self.busy:
            return
        control = self.balance
        self.balance = None

        def finish(live):
            if live:
                self.data[mg.MULTI] = live
            self.balance_status = "Automatic balancing is off"
            self.note.config(text=self.balance_status)
            if after:
                after()
            elif self.current == "Adaptive balancing":
                self.show(self.current)

        if not control or not control.adjusted:
            finish(None)
            return

        def restore():
            try:
                control.apply(self.r, "", monotonic())
                return self.r.api(mg.MULTI)
            except Exception:
                raise RuntimeError(
                    "Automatic checks stopped. Baseline restoration unconfirmed. Review Multi-WAN. Original capacities: "
                    + " / ".join(control.baseline[3])
                    + " Mbps."
                ) from None

        self.balance_status = "Stopped • Review the original weights in Multi-WAN"
        self.run(restore, finish, "Restoring original WAN weights…")

    def failover_view(self):
        if self.balance:
            self.ui.label(
                self.body, "Stop adaptive balancing before a failover test.", 11, GRAY
            )
            self.ui.button(
                self.ui.panel(self.body),
                "Adaptive balancing",
                lambda: self.show("Adaptive balancing"),
            )
            return
        f = self.card("WAN1 internet outage   /   Guided test")
        if not int(self.data.get(mg.MULTI, {}).get("multiwan", {}).get("enable", 0)):
            self.ui.label(f, "This test needs two working WAN connections.", 10, GRAY)
            self.ui.button(
                self.ui.panel(f), "Review Multi-WAN", lambda: self.show("Multi-WAN")
            )
            return
        expected = mg.dual_configuration(self.data[mg.MULTI]["multiwan"])
        self.ui.label(f, bench.router_policy(self.data[mg.MULTI]), 10, GRAY)
        self.ui.label(
            f,
            "Keep the modem powered and both Ethernet cables connected. You’ll pause internet service at the upstream modem only when prompted, then resume it yourself.",
            10,
            GRAY,
            wraplength=590,
        )
        step = self.ui.label(
            f,
            "Ready   •   No changes until you confirm",
            12,
            BLUE,
            True,
            wraplength=580,
            justify="left",
        )
        actions = self.ui.panel(f)
        history = []
        redraw = charts.timeline(f, history)
        readings = self.ui.label(
            f,
            "Each column is one check. Red marks a failed check.",
            10,
            GRAY,
            wraplength=570,
        )
        timer = self.ui.label(f, "", 10, BLUE, True)
        health = self.ui.label(f, "", 10, INK, True, wraplength=570)
        outcome = self.ui.label(f, "", 11, INK, True, wraplength=580, justify="left")
        self.ui.label(
            f,
            "Web checks open new IPv4 connections to Microsoft. DNS uses Google Public DNS. This measures new connections, not uninterrupted calls or existing sessions.",
            10,
            GRAY,
            wraplength=570,
        )

        def begin():
            if self.busy:
                return
            change = (
                "Temporarily switch all devices to load balancing using the saved line speeds, then restore the original preference."
                if expected[1]
                else "Keep the current load-balancing policy."
            )
            if not self.review_wan(
                "Run the outage test?",
                change
                + "\n\nThis may interrupt all devices. Keep this window open. The app cannot restore upstream service for you. Do not pause it until prompted.",
                default="cancel",
            ):
                return
            control = failover.Controls()
            events = queue.Queue()
            history.clear()
            timer.config(text="")
            deadline = None
            finished = False
            redraw()
            health.config(text="")
            outcome.config(text="")
            self.ui.clear(actions)
            step.config(text="Preparing • Keep both connections online")

            def stop():
                control.stop.set()
                step.config(text="Stopping • Restore upstream service now if paused")
                stop_button.config(state="disabled")
                advance.config(state="disabled")

            stop_button = self.ui.button(actions, "Stop and restore", stop, False)
            advance = self.ui.button(actions, "Waiting…", lambda: None)
            advance.config(state="disabled")

            def mark(event):
                nonlocal deadline
                deadline = monotonic() + 45 if event is control.paused else None
                timer.config(text="")
                event.set()
                advance.config(state="disabled")
                if event is control.resumed:
                    step.config(text="Checking recovery…")

            def emit(kind, data):
                events.put((kind, data))

            def pump():
                if finished or not actions.winfo_exists():
                    return
                if deadline is not None:
                    left = int(deadline - monotonic())
                    timer.config(
                        text=f"Resume WAN1 in {left}s or sooner"
                        if left > 0
                        else "Resume WAN1 upstream service now",
                        fg=BLUE if left > 10 else "#a03b18",
                    )
                while not events.empty():
                    kind, value = events.get_nowait()
                    if kind == "point":
                        history.append(value)
                        redraw()
                        samples = [p for p in history if p.phase == "Outage"]
                        readings.config(
                            text=f"During outage    •    {len(samples)} checks    •    {sum(x.web for x in samples)} HTTPS successes    •    {sum(x.dns for x in samples)} DNS successes"
                        )
                    elif kind == "health":
                        health.config(
                            text="    ·    ".join(
                                f"{k}   {value.get(k, 'Unknown')}" for k in bench.PATHS
                            )
                        )
                    else:
                        step.config(text=value)
                        if control.stop.is_set() and kind in (
                            "pause",
                            "measure",
                            "resume",
                        ):
                            step.config(
                                text="Stopping • Restore upstream service now if paused"
                            )
                            continue
                        if kind == "pause":
                            advance.config(
                                text="WAN1 paused",
                                command=lambda: mark(control.paused),
                                state="normal",
                            )
                        if kind in ("measure", "resume"):
                            advance.config(
                                text="WAN1 resumed",
                                command=lambda: mark(control.resumed),
                                state="normal",
                            )
                        if kind == "finish":
                            advance.config(state="disabled")
                if self.busy and actions.winfo_exists():
                    self.after(120, pump)

            def job():
                try:
                    return True, failover.run(self.r, expected, control, emit)
                except Exception as e:
                    return False, str(e) if isinstance(
                        e, (RuntimeError, ValueError)
                    ) else "Unexpected response. Check the WAN policy and connectivity."

            def done(result):
                nonlocal finished
                pump()
                finished = True
                timer.config(text="")
                self.ui.clear(actions)
                ok, msg = result
                step.config(
                    text="Stopped • Restore upstream service if still paused"
                    if control.stop.is_set() and ok
                    else "Finished • Original routing policy verified"
                    if ok
                    else "Check upstream service and router settings"
                )
                outcome.config(text=msg, fg=INK if ok else "#a03b18")
                self.note.config(text="Test finished" if ok else "Test interrupted")
                self.ui.button(actions, "Run again", begin)
                self.ui.button(
                    actions, "Multi-WAN", lambda: self.show("Multi-WAN"), False
                )
                if not ok:
                    self.ui.messagebox.showwarning(
                        "Failover test",
                        self.wan_message(msg + "\nEnsure WAN1 upstream service is restored."),
                    )

            self.run(job, done, "Testing • Keep the app open")
            pump()

        self.ui.button(actions, "Start guided test", begin)

    def check_labels(self, toolbar):
        import name_sync
        if self.r is None or not toolbar.winfo_exists():
            return
        self.after_cancel(toolbar.label_timer)
        toolbar.label_timer = self.after(5000, self.check_labels, toolbar)
        if self.busy or self.balance:
            return
        latest = name_sync.names(self.r.host)
        if self._known_labels != latest:
            self._known_labels = latest
            self._wan_text = profiles.wan_formatter(self.r.host)
            if self.current == "Overview":
                self.show(self.current)
            else:
                self.note.configure(text="Names updated. Reopen this page to see changes.")

    def sync_names(self):
        import name_sync
        if self.busy or not self.r:
            return
        host = self.r.host
        state = name_sync.snapshot(host)
        if state.get("keys"):
            messagebox.showinfo("Name sync", "This computer hosts names. Open Name sync on the LAN dashboard to pair devices or revoke access.")
            return
        if state.get("client"):
            if messagebox.askyesno("Name sync", name_sync.status(host) + ". Disconnect and keep local names?", default="no"):
                name_sync.disconnect(host)
            return
        code = simpledialog.askstring("Name sync",
            "Paste the private sync code from your LAN or Pi dashboard.\n"
            "Shares WAN names, device nicknames and MAC addresses.\n"
            "Existing hub names win on first connection.", show="*", parent=self)
        if not code or not code.strip():
            return
        def join():
            try:
                name_sync.sync(host, code)
                name_sync.start(host)
            except Exception:
                raise ValueError("Could not connect. Check your sync code, host and router address.") from None
        self.run(join, lambda _: self.note.configure(text="Name sync enabled"), "Connecting to name hub…")

    def overview(self):
        self._overview_tree = None
        desktop = self.ui is sys.modules[__name__]
        if desktop:
            self.uplink_summary()
        else:
            compatibility.render(self)
        d = self.data[STATUS]
        h = d["hardware"]
        row = self.ui.panel(self.body, BG)
        for k, v in [
            ("Online devices", d["count"]["online"]),
            ("CPU cores", h["cores"] if "cores" in h else d["cpu"]["core"]),
            ("Uptime", f"{int(float(d['upTime'])) // 3600} hours"),
        ]:
            box = self.ui.tk.Frame(row, bg="white", padx=15, pady=15)
            box.pack(side="left", fill="both", expand=True, padx=3)
            self.ui.label(box, k, 10, GRAY)
            self.ui.label(box, str(v), 17, BLUE, True)
        monitoring.live(self)
        if desktop:
            compatibility.render(self)
        else:
            self.uplink_summary()
        monitoring.report(self)
        resources = monitoring.resource_rows()
        if resources:
            self.facts("Dashboard host resources", resources)
        self._overview_tree = self.ui.panel(self.body, padx=22, pady=14)
        connections.diagram(self, self._overview_tree)
        import printers
        printers.panel(self, self.card("Printers · IPP"), None)
        self.topology()
        hours = int(float(d["upTime"])) // 3600
        self.facts(
            "Router details",
            [
                ("Hardware", h["platform"]),
                ("Firmware", h["version"]),
                ("Uptime", f"{hours // 24} days  {hours % 24} hours"),
                ("CPU cores", d["cpu"]["core"]),
                ("Available data sources", len(self.data)),
            ],
        )
        if NAME not in self.data:
            return
        x = self.data[NAME]
        f = self.card("Router identity")
        name = self.ui.field(f, "Router name", x["name"])

        def rename():
            n = name.get().strip()
            require(
                n
                and len(n.encode()) <= 31
                and n.isprintable()
                and not set("<>&").intersection(n),
                "Use 1–31 bytes without angle brackets or ampersands.",
            )
            self.apply(
                "Rename router to " + n,
                NAME,
                "misystem/set_router_name",
                dict(name=n, locale=x["locale"]),
                lambda v: v["name"] == n,
                True,
            )

        self.submit(f, "Save name", rename)

    def submit(self, f, title, fn):
        def action():
            try:
                fn()
            except (ValueError, KeyError, IndexError, TypeError) as e:
                self.ui.messagebox.showwarning(
                    "Check settings",
                    str(e)
                    if isinstance(e, ValueError)
                    else "Unsupported configuration. Refresh first.",
                )

        self.ui.button(self.ui.panel(f), title, action)

    def table(self, titles, rows, parent=None):
        f = self.ui.panel(parent if parent is not None else self.body, padx=8, pady=8)
        tree = self.ui.ttk.Treeview(
            f, columns=titles, show="headings", height=min(13, max(3, len(rows)))
        )
        bar = self.ui.ttk.Scrollbar(f, command=tree.yview)
        bar.pack(side="right", fill="y")
        tree.configure(yscrollcommand=bar.set)
        for t in titles:
            tree.heading(t, text=display_wan(tree, t) if isinstance(tree, ttk.Treeview) else t)
            tree.column(t, width=165 if t == "MAC" else 125, minwidth=65)
        for row in rows:
            shown = [display_wan(tree, v) for v in row] if isinstance(tree, ttk.Treeview) else row
            tree.insert("", "end", values=shown)
        tree.pack(fill="x", expand=True)
        return tree

    def edit_device_name(self, device):
        mac = device["mac"]
        self.ui.clear(self.body)
        self.canvas.yview_moveto(0)
        f = self.card("Name this device")
        self.ui.label(f, f"{mac}   /   {device.get('name') or device.get('oname') or 'Unknown'}", 11)
        name = self.ui.field(f, "Nickname", device.get("_alias", ""))
        self.ui.label(f, "Shared with paired apps. Clear the field to restore the reported name.", 10, GRAY)

        def save():
            profiles.name_device(self.r.host, mac, name.get())
            self.show(self.current)

        self.submit(f, "Save nickname", save)
        self.ui.button(f, "Cancel", lambda: self.show(self.current))

    def devices(self):
        devices = self.data[DEV]["list"]
        names = profiles.device_names(self.r.host)
        for device in devices:
            device["_alias"] = names.get(profiles.device_key(device.get("mac")), "")
        if WIFI in self.data:
            self.ui.button(self.ui.panel(self.body), "Join a Wi-Fi band · QR and WPS", self.pair_devices)
        monitoring.top_clients(self, devices)
        connections.diagram(self)
        query = self.ui.field(
            self.ui.panel(self.body, padx=12), "Find by name, IP or MAC"
        )
        tree = self.table(
            ("Device", "Address", "MAC", "Status", "Internet", "Down B/s"), []
        )
        tree.config(height=13)

        def search(*_):
            tree.delete(*tree.get_children())
            for x in sorted(devices, key=lambda x: -int(x["online"])):
                row = (
                    x.get("_alias") or html.unescape(x.get("name") or x.get("oname") or "Unknown"),
                    ", ".join(i.get("ip", "") for i in x["ip"]),
                    x["mac"],
                    "Online" if int(x["online"]) else "Offline",
                    {"1": "Allowed", "0": "Blocked"}.get(
                        str((x.get("authority") or {}).get("wan")), "—"
                    ),
                    str((x.get("statistics") or {}).get("downspeed", "—")),
                )
                if query.get().lower() in (" ".join(row) + " " + str(x.get("name"))).lower():
                    tree.insert("", "end", values=row)

        def toggle():
            require(len(tree.selection()) == 1, "Select one device.")
            address = tree.item(tree.selection()[0], "values")[2]
            target = 1 - mg.device_permission(
                self.data[DEV], address, self.r.client_mac
            )
            self.apply(
                ("Allow" if target else "Block") + " internet access for " + address,
                DEV,
                adv.SYS + "set_mac_filter",
                dict(mac=address, wan=target),
                lambda x: mg.device_permission(x, address, self.r.client_mac) == target,
                True,
            )

        def rename():
            require(len(tree.selection()) == 1, "Select one device.")
            mac = tree.item(tree.selection()[0], "values")[2]
            self.edit_device_name(next(d for d in devices if d["mac"] == mac))

        self.submit(self.body, "Name selected device", rename)
        self.submit(self.body, "Toggle selected device’s internet access", toggle)
        query.trace_add("write", search)
        search()

    def check_links(self):
        def display(report):
            self.ui.messagebox.showinfo(
                "Internet diagnostics",
                self.wan_message("\n".join(f"{name}: {status}" for name, status in report.items()))
                or "No diagnostic results returned.",
            )

        self.run(lambda: mg.diagnose(self.r), display, "Checking uplinks and DNS…")

    def dns_benchmark(self):
        def display(state):
            self.data[mg.MULTI] = state
            self.dns_form()

        self.run(lambda: self.r.api(mg.MULTI), display, "Reading router policy…")

    def dns_form(self):
        f = self.card("Compare IPv4 DNS resolvers")
        self.ui.label(
            f,
            "Using the host’s network route and the router’s reported active WAN. Each server receives the same five public hostname queries per round. No DNS settings change during testing.",
            10,
            GRAY,
            wraplength=580,
        )
        self.ui.label(
            f,
            bench.router_policy(self.data[mg.MULTI]),
            10,
            BLUE,
            wraplength=570,
        )
        current_labels = {}
        for name, path in bench.PATHS.items():
            info = self.data.get(path, {}).get("info", {})
            if info:
                dns = wan_summary(self.data.get(path))["DNS"]
                current_labels[name] = self.ui.label(
                    f,
                    name
                    + "    "
                    + (
                        (", ".join(map(str, dns)) or "Automatic")
                        if isinstance(dns, list)
                        else str(dns) or "Automatic"
                    ),
                    10,
                    INK,
                )
        servers = self.ui.field(f, "DNS servers", ", ".join(bench.SERVERS))
        self.ui.label(
            f,
            "Google, Cloudflare and Quad9 are included. Edit the list to test other IPv4 resolvers. Private addresses are for diagnostics only.",
            10,
            GRAY,
            wraplength=570,
        )
        samples = self.ui.field(f, "Queries per server", "10", ["5", "10", "20"])
        actions = self.ui.panel(f)
        results = self.ui.panel(self.body, BG)

        def start(both):
            if self.busy:
                return
            ips = bench.candidates(servers.get())
            rounds = int(samples.get()) // 5
            if both and not self.review_wan(
                "Temporary WAN preference change",
                "This switches the entire network to the backup uplink for testing. Calls, VPNs and downloads may disconnect. The app will attempt to restore and verify the current preference. If interrupted, check Multi-WAN manually. Continue?",
                default="cancel",
            ):
                return
            self.ui.clear(results)
            updates = queue.Queue()

            def progress():
                if not self.busy or not results.winfo_exists():
                    return
                while not updates.empty():
                    self.note.config(text=updates.get_nowait())
                self.after(150, progress)

            def done(reports):
                for name, report in reports.items():
                    self.dns_results(results, name, report, current_labels.get(name))

            self.run(
                lambda: bench.benchmark(self.r, ips, rounds, both, updates.put),
                done,
                "Checking the host gateway and WAN…",
            )
            progress()

        def begin(both):
            try:
                start(both)
            except ValueError as e:
                self.ui.messagebox.showwarning("DNS servers", str(e))

        self.ui.button(actions, "Test active WAN", lambda: begin(False))
        if int(self.data.get(mg.MULTI, {}).get("multiwan", {}).get("enable", 0)):
            self.ui.button(actions, "Test both WANs…", lambda: begin(True), False)
            self.ui.label(
                f,
                "Testing both temporarily switches the preferred WAN for all devices. Requires healthy failover links. Load balancing cannot isolate a single WAN.",
                10,
                GRAY,
                wraplength=570,
            )

    def dns_results(self, parent, wan, report, current_label=None):
        scores, previous, _ = report
        f = self.ui.panel(parent, padx=18, pady=14)
        self.ui.label(f, wan + "   /   DNS results", 13, INK, True)
        self.ui.label(
            f,
            "Ranked by successful answers, then median time. P95 shows the slow end of response times. Times exclude failures.",
            10,
            GRAY,
            wraplength=570,
        )
        tree = self.ui.ttk.Treeview(
            f,
            columns=("Provider", "IPv4", "Success", "Median ms", "P95 ms"),
            show="headings",
            height=len(scores),
            selectmode="none",
        )
        for title, size in zip(tree["columns"], (110, 135, 90, 100, 85)):
            tree.heading(title, text=title)
            tree.column(title, width=size, minwidth=60)
        for i, x in enumerate(scores):
            tree.insert(
                "",
                "end",
                values=(
                    bench.SERVERS.get(x.ip, "Custom"),
                    x.ip,
                    f"{x.passed}/{x.total}",
                    f"{x.typical:.1f}" if x.passed else "—",
                    f"{x.tail:.1f}" if x.passed else "—",
                ),
                tags=("pass" if x.passed == x.total else "fail",),
            )
        tree.tag_configure("pass", foreground=BLUE)
        tree.tag_configure("fail", foreground="#a03b18")
        tree.pack(fill="x", pady=8)
        self.ui.label(f, "Median response time    •    Shorter is faster", 10, GRAY)
        charts.latency(f, scores)
        options = bench.usable(scores)
        if len(options) < 2:
            self.ui.label(
                f,
                "Fewer than two public servers passed every query. DNS changes disabled.",
                10,
                GRAY,
                wraplength=540,
            )
            return
        first = self.ui.field(f, "Primary DNS", options[0], options)
        second = self.ui.field(f, "Secondary DNS", options[1], options)
        self.ui.label(
            f,
            "Only public servers with a perfect sample are selectable. Results expire after five minutes. The active WAN gets an additional check before saving.",
            10,
            GRAY,
            wraplength=570,
        )

        def apply():
            if self.busy:
                return
            pair = (first.get(), second.get())
            require(pair[0] != pair[1], "Choose two different servers.")
            before = ", ".join(previous[2]) or "Automatic"
            if not self.review_wan(
                "Review " + wan + " DNS",
                f"{wan} only\nCurrent: {before}\nPrimary: {pair[0]}\nSecondary: {pair[1]}\n\nXiaomi re-applies the IPv4 connection and may interrupt service. Save and verify?",
                default="cancel",
            ):
                return
            password = ""
            if previous[1].lower() == "pppoe":
                password = self.ui.simpledialog.askstring(
                    "PPPoE",
                    "Enter the ISP password to preserve the PPPoE connection.",
                    show="*",
                )
                if not password:
                    return

            def saved(changed):
                self.ui.messagebox.showinfo(
                    self.wan_message(wan + " DNS"),
                    "Saved and verified both DNS addresses."
                    if changed
                    else "Already configured. Nothing was sent.",
                )
                if current_label is not None:
                    current_label.config(text=wan + "    " + ", ".join(pair))
                if changed:
                    details = (
                        self.data.get(bench.PATHS[wan], {})
                        .get("info", {})
                        .get("details", {})
                    )
                    details.update(dns=list(pair), peerdns="0")
                self.ui.clear(f)
                self.ui.label(
                    f, wan + "    Verified    " + ", ".join(pair), 11, BLUE, True
                )

            self.run(
                lambda: bench.apply_pair(self.r, wan, report, pair, password),
                saved,
                "Checking and verifying " + wan + " DNS…",
            )

        self.submit(f, "Review " + wan + " DNS…", apply)

    def internet(self):
        flow = self.card("Network path")
        self.ui.label(
            flow, bench.router_policy(self.data.get(mg.MULTI, {})), 10, BLUE, True
        )
        self.network_map(flow)
        if "Multi-WAN" in self.links:
            self.ui.button(
                self.ui.panel(flow),
                "Routing settings",
                lambda: self.show("Multi-WAN"),
                False,
            )
        f = self.card("Connectivity")
        self.ui.button(
            self.ui.panel(f), "DNS benchmark", lambda: self.show("DNS benchmark"), False
        )
        row = self.ui.panel(f)
        self.ui.button(row, "Check uplinks and DNS", self.check_links)

        def detect():
            self.run(
                lambda: int(self.r.api(adv.N + "check_wan_type")["wanType"]),
                lambda n: self.ui.messagebox.showinfo(
                    "Suggested WAN type • No changes made",
                    {
                        1: "PPPoE",
                        2: "DHCP",
                        3: "Static IP",
                        99: "Check Ethernet cable",
                    }.get(n, "Manual selection required."),
                ),
            )

        self.ui.button(row, "Suggest WAN type", detect, False)

        import speed_test
        speed_test.render(self, f)
        import performance
        performance.render(self, f)
        box = self.ui.panel(f)
        if int(self.data.get(mg.MULTI, {}).get("multiwan", {}).get("enable", 0)):
            self.ui.label(
                box, "Operating mode cannot change while dual WAN is enabled.", 10, GRAY
            )
        else:
            self.ui.button(
                box,
                "Operating mode",
                lambda: self.run(
                    lambda: mg.work_mode(self.r), lambda old: self.mode_form(box, old)
                ),
                False,
            )
        dual = str(self.data.get(mg.MULTI, {}).get("multiwan", {}).get("enable")) == "1"
        for path, name in ((WAN, "WAN1"), (mg.WAN2, "WAN2")):
            if name == "WAN2" and not dual:
                continue
            facts = wan_summary(self.data.get(path))
            card = self.card(name + " connection")
            charts.link_path(card, facts)
            if facts["IPv4 address"] in ("—", "0.0.0.0"):
                msg = "No IPv4 address reported. "
                if facts["IPv6"] == "Online":
                    msg += "IPv6 is online. "
                msg += "Check the upstream modem and use Check uplinks and DNS before changing settings."
                self.ui.label(
                    card, msg, 11, "#925000", True, wraplength=520, justify="left"
                )
            for key, value in facts.items():
                row = self.ui.panel(card)
                self.ui.label(row, key, 10, GRAY, side="left", width=23)
                self.ui.label(
                    row, "Not reported" if value == "—" else value, 11, INK, True
                )
            target = "WAN settings" if name == "WAN1" else "WAN2 settings"
            if target in self.links:
                self.ui.button(
                    self.ui.panel(card),
                    name + " settings",
                    lambda t=target: self.show(t),
                    False,
                )

    def topology(self):
        f = self.card("Network topology")
        body = self.ui.panel(f)

        def load():
            self.run(
                lambda: setup.topology(self.r.api(adv.MI + "topo_graph"), self.r.host),
                lambda nodes: self.draw_topology(body, nodes),
                "Reading mesh topology…",
            )

        self.ui.button(self.ui.panel(f), "Load or refresh map", load, False)

    def draw_topology(self, body, nodes):
        self.ui.clear(body)
        if not nodes:
            self.ui.label(
                body, "No mesh branches reported. Local router summary", 10, GRAY
            )
            data = self.data.get(STATUS, {})
            self.ui.label(
                body,
                f"{self.r.host}    ·    {data.get('hardware', {}).get('platform', 'Router')}    ·    {data.get('count', {}).get('online', '—')} online at last refresh",
                11,
                BLUE,
                True,
            )
            self.ui.button(
                self.ui.panel(body),
                "View connected devices",
                lambda: self.show("Devices"),
            )
            return
        self.ui.label(
            body,
            "Select a router for details. Double-click to fold or expand its branch.",
            10,
            GRAY,
        )
        area = self.ui.panel(body)
        canvas = self.ui.tk.Canvas(
            area, bg=BG, height=300, width=300, highlightthickness=0
        )
        for direction, side, fill in (("x", "bottom", "x"), ("y", "right", "y")):
            bar = self.ui.ttk.Scrollbar(
                area,
                orient="horizontal" if direction == "x" else "vertical",
                command=getattr(canvas, direction + "view"),
            )
            bar.pack(side=side, fill=fill)
            canvas.configure(**{direction + "scrollcommand": bar.set})
        canvas.pack(fill="both", expand=True)
        details = self.ui.panel(body)
        folded = set()
        children = {x["parent"] for x in nodes}
        scale = max(1, self.winfo_fpixels("1i") / 96)

        def draw(selected=0):
            canvas.delete("all")
            positions = {}
            for i, n in enumerate(nodes):
                parent = n["parent"]
                if parent is not None and (parent not in positions or parent in folded):
                    continue
                x, y = (
                    (16 + 54 * n["depth"]) * scale,
                    (12 + 79 * len(positions)) * scale,
                )
                positions[i] = (x, y)
                if parent is not None:
                    px, py = positions[parent]
                    canvas.create_line(
                        px + 26 * scale,
                        py + 66 * scale,
                        px + 26 * scale,
                        y + 33 * scale,
                        x,
                        y + 33 * scale,
                        fill="#7f9fd0",
                        width=2,
                    )
                tag = f"router{i}"
                canvas.create_rectangle(
                    x,
                    y,
                    x + 380 * scale,
                    y + 66 * scale,
                    fill=BLUE if selected == i else "white",
                    outline="#bfd5f7",
                    tags=tag,
                )
                prefix = ("+  " if i in folded else "−  ") if i in children else ""
                count = (
                    "" if n["clients"] is None else f"    ·    {n['clients']} online"
                )
                for offset, text, size in [
                    (19, prefix + n["name"][:36], 11),
                    (45, n["link"] + count, 10),
                ]:
                    canvas.create_text(
                        x + 14 * scale,
                        y + offset * scale,
                        text=text,
                        anchor="w",
                        fill="white" if i == selected else INK,
                        font=("Segoe UI", size, "bold" if offset == 19 else "normal"),
                        tags=tag,
                    )
                canvas.tag_bind(tag, "<Button-1>", lambda e, j=i: draw(j))
                canvas.tag_bind(tag, "<Double-Button-1>", lambda e, j=i: toggle(j))
            canvas.configure(
                scrollregion=canvas.bbox("all"),
                height=min(330 * scale, (79 * len(positions) + 30) * scale),
            )
            self.ui.clear(details)
            n = nodes[selected]
            self.ui.label(
                details,
                n["name"]
                + "    ·    "
                + n["hardware"]
                + "    ·    "
                + (n["ip"] or "Address unavailable"),
                11,
                INK,
                True,
                wraplength=510,
            )
            actions = self.ui.panel(details)
            if selected in children:
                self.ui.button(
                    actions,
                    "Expand" if selected in folded else "Collapse",
                    lambda: toggle(selected),
                    False,
                )
            if not selected:
                self.ui.button(actions, "Devices", lambda: self.show("Devices"))
            elif n["ip"]:

                def connect_node():
                    host = transport.address(n["ip"])
                    if self.ui.messagebox.askokcancel(
                        "Manage mesh node",
                        f"Disconnect and open a new sign-in for {host}?",
                        default="cancel",
                    ):
                        self.last = host
                        self.login()

                self.submit(details, "Sign in to node", connect_node)

        def toggle(i):
            if i in children:
                folded.symmetric_difference_update({i})
            draw(i)

        draw()

    def mode_form(self, box, old):
        self.ui.clear(box)
        modes = ["Router", "Wireless repeater", "Wired access point"]
        self.ui.label(box, "Current mode    " + modes[old])
        target = self.ui.field(
            box, "New mode", modes[0 if old else 1], modes[:1] if old else modes[1:]
        )
        form = self.ui.panel(box)

        def render(*_):
            self.ui.clear(form)
            new = modes.index(target.get())
            rows = []
            if new == 1:
                source = self.ui.field(
                    form,
                    "Upstream Wi-Fi",
                    "Choose network",
                    ["Choose network", "Enter manually"],
                )
                picker = self.ui.panel(form)
                manual = self.ui.panel(form)
                ssid = self.ui.field(manual, "Upstream name")
                security = self.ui.field(
                    manual, "Security", "Password", ["Password", "Open"]
                )

                def show_source(*_):
                    update_key()
                    picker.pack_forget()
                    manual.pack_forget()
                    (picker if source.get() == "Choose network" else manual).pack(
                        before=credentials, fill="x"
                    )

                tools = self.ui.panel(picker)
                status = self.ui.label(
                    tools,
                    "Ask the router for nearby Wi-Fi networks.",
                    10,
                    GRAY,
                    side="left",
                )
                table = self.ui.ttk.Treeview(
                    picker,
                    columns=("Name", "Band", "Channel", "Security", "Signal"),
                    show="headings",
                    height=5,
                    selectmode="browse",
                )
                for col, w in zip(table["columns"], (190, 65, 70, 100, 60)):
                    table.heading(col, text=col)
                    table.column(col, width=w, minwidth=40)
                bar = self.ui.ttk.Scrollbar(picker, command=table.yview)
                bar.pack(side="right", fill="y")
                table.configure(yscrollcommand=bar.set)
                table.pack(fill="x", expand=True)

                def display(found):
                    if not picker.winfo_exists():
                        return
                    table.delete(*table.get_children())
                    rows[:] = found
                    password.set("")
                    for i, item in enumerate(rows):
                        signal = item["signal"]
                        table.insert(
                            "",
                            "end",
                            iid=str(i),
                            values=(
                                item["ssid"],
                                item.get("band", "—"),
                                item.get("channel", "—"),
                                item["encryption"],
                                f"{signal}%" if signal >= 0 else "—",
                            ),
                        )
                    status.config(
                        text=f"{len(rows)} networks. Select one."
                        if rows
                        else "No networks. Try manual entry."
                    )

                def scan():
                    if self.busy:
                        return
                    display([])
                    status.config(
                        text="Retry or enter a network manually if unavailable."
                    )
                    self.run(
                        lambda: mg.nearby_networks(self.r),
                        display,
                        "Reading nearby networks…",
                    )

                self.ui.button(tools, "Find networks", scan, False)

                def update_key(*_):
                    password.set("")
                    selected = table.selection()
                    opened = (
                        security.get() == "Open"
                        if source.get() == "Enter manually"
                        else bool(
                            selected and rows[int(selected[0])]["encryption"] == "NONE"
                        )
                    )
                    if opened:
                        upstream_row.pack_forget()
                    else:
                        upstream_row.pack(fill="x")

                table.bind("<<TreeviewSelect>>", update_key)
                security.trace_add("write", update_key)
                credentials = self.ui.panel(form)
                password = self.ui.field(credentials, "Upstream password", secret=True)
                upstream_row = credentials.winfo_children()[-1]
                source.trace_add("write", show_source)
                show_source()
                custom = self.ui.field(
                    form,
                    "Repeater Wi-Fi",
                    "Use upstream settings",
                    ["Use upstream settings", "Customize"],
                )
                extra = self.ui.panel(form)
                local_name = self.ui.field(extra, "Repeater name")
                encryption = {
                    "WPA2 Personal": "psk2",
                    "WPA / WPA2 Personal": "mixed-psk",
                    "Open": "none",
                }
                local_security = self.ui.field(
                    extra, "Security", "WPA2 Personal", encryption
                )
                local_key = self.ui.field(extra, "Repeater password", secret=True)

                key_row = extra.winfo_children()[-1]

                def local_visibility(*_):
                    if local_security.get() == "Open":
                        local_key.set("")
                        key_row.pack_forget()
                    else:
                        key_row.pack(fill="x")

                local_security.trace_add("write", local_visibility)

                def customize(*_):
                    if custom.get() == "Customize":
                        extra.pack(before=footer, fill="x")
                    else:
                        extra.pack_forget()

                extra.pack_forget()
                custom.trace_add("write", customize)
            elif new == 2:
                ssid = self.ui.field(form, "Wi-Fi name")
                password = self.ui.field(form, "Wi-Fi password", secret=True)
            footer = self.ui.panel(form)

            def change():
                network = local = None
                is_open = False
                name = key = ""
                if new:
                    key = password.get()
                    name = ssid.get()
                    if new == 1:
                        if source.get() == "Choose network":
                            require(
                                table.selection(),
                                "Select an upstream network or enter it manually.",
                            )
                            network = rows[int(table.selection()[0])]
                            name = network["ssid"]
                            is_open = network["encryption"] == "NONE"
                        else:
                            is_open = security.get() == "Open"
                        if custom.get() == "Customize":
                            local = (
                                local_name.get(),
                                encryption[local_security.get()],
                                local_key.get(),
                            )
                    setup.wifi_payload(name, key, network, local, is_open)
                warning = "Switch to " + target.get() + "?"
                if new:
                    warning += "\nWi-Fi name: " + name
                if is_open or (local and local[1] == "none"):
                    warning += "\nThis setup includes an open wireless network."
                if self.ui.messagebox.askokcancel(
                    "Change operating mode",
                    warning
                    + "\nClients will disconnect and the management address may change.",
                    default="cancel",
                ):
                    self.run(
                        lambda: mg.change_mode(
                            self.r, old, new, name, key, network, local, is_open
                        ),
                        self.mode_result,
                        "Changing mode…",
                    )

            self.submit(footer, "Change operating mode", change)

        target.trace_add("write", render)
        render()

    def mode_result(self, reply):
        names = list(
            dict.fromkeys(
                str(reply[k]) for k in ("ssid", "ssid5G", "ssid5g2") if reply.get(k)
            )
        )
        msg = "Reconnect and verify operating mode."
        if reply.get("ip"):
            msg += "\nManagement address: " + str(reply["ip"])
        if names:
            msg += "\nWi-Fi: " + ", ".join(names)
        self.ui.messagebox.showinfo("Request accepted", msg)
        self.login()

    def pair_button(self):
        actions = self.ui.panel(self.body, padx=12, pady=8)
        self.ui.button(actions, "Pair devices · QR and WPS", self.pair_devices)
        return actions

    def pair_devices(self):
        if self.busy:
            return
        self.ui.clear(self.body)
        self.canvas.yview_moveto(0)
        self.ui.button(self.ui.panel(self.body), "Back to Wireless", lambda: self.show("Wireless"), False)
        wifi_qr.render(self)
        if sys.platform == "win32" and self.ui is sys.modules[__name__]:
            import windows_band
            windows_band.render(self, self.body)
        wifi_wps.render(self)

    def wifi(self, shared=None):
        d = self.data[WIFI]
        actions = self.pair_button()
        if shared is None:
            shared = int(d["bsd"])

        def switch():
            if self.busy:
                return
            self.ui.clear(self.body)
            self.wifi(1 - shared)

        if validated(self.data):
            self.ui.button(
                actions,
                "Use separate names" if shared else "Combine bands",
                switch,
                False,
            )
        self.ui.label(
            actions, "Unified bands" if shared else "Separate bands", 11, INK, True, side="left"
        )
        forms = []
        for i, x in enumerate(d["info"][:2]):
            f = self.card(
                ("2.4 GHz", "5 GHz")[i]
                + "    /    Channel "
                + ("Auto" if str(x["channel"]) in ("0", "auto") else str(x["channel"]))
            )
            if shared and i:
                fields = forms[0][:4]
            else:
                fields = [
                    self.ui.field(f, "Network name", html.unescape(x["ssid"])),
                    self.ui.field(f, "Wi-Fi password", secret=True),
                    self.ui.field(f, "Security", inverse(SEC, x["encryption"]), SEC),
                    self.ui.field(
                        f,
                        "Hidden network",
                        "Yes" if int(x["hidden"]) else "No",
                        ["Yes", "No"],
                    ),
                ]
            forms.append(
                fields
                + [
                    self.ui.field(
                        f, "Transmit power", inverse(POWER, x["txpwr"]), POWER
                    )
                ]
            )
        self.ui.label(
            f,
            "Passwords are hidden. If the router withholds a key, enter it before saving. Radio channels are preserved.",
            10,
            GRAY,
            wraplength=540,
        )

        def change():
            p = wifi_payload(
                dict(d, bsd=shared), [[v.get() for v in group] for group in forms]
            )
            self.apply(
                "Replace Wi-Fi settings on both bands. Clients may need to reconnect.",
                WIFI,
                NET + "set_all_wifi",
                p,
                lambda v: int(v["bsd"]) == shared and wifi_matches(v, p),
            )

        self.submit(f, "Save wireless settings", change)

        def fill(reply):
            for idx, radio in enumerate((reply.get("info") or [])[:len(forms)]):
                if idx and shared:
                    break
                current = forms[idx][1]
                password = radio.get("password")
                if (radio.get("ssid") == d["info"][idx].get("ssid")
                        and isinstance(password, str) and not current.get()
                        and password and not set(password) <= set("*•●")):
                    current.set(password)

        self.run(lambda: self.r.api(WIFI), fill, "Reading wireless credentials…")

    def features(self):
        f = self.card("Network options")
        for title, (read, key, write, param) in SWITCHES.items():
            if (self.current == "Services") != (title == "UPnP port mapping"):
                continue
            row = self.ui.panel(f)
            self.ui.label(row, title, 11, INK, True, "left")
            value = str(self.data.get(read, {}).get(key))
            if value not in ("0", "1"):
                self.ui.label(row, "Unavailable", 10, GRAY, side="right")
                continue
            new = 1 - int(value)
            desc = "Enable" if new else "Disable"

            def toggle(t=desc + " " + title, r=read, w=write, k=key, p=param, n=new):
                self.apply(
                    t
                    + (
                        ". Devices can automatically open incoming ports."
                        if p == "switch" and n
                        else ""
                    ),
                    r,
                    w,
                    {p: n},
                    lambda x: int(x[k]) == n,
                    p == "switch",
                )

            self.ui.button(row, desc, toggle, False)
            self.ui.label(row, "Off   " if new else "On   ", 11, BLUE, True, "right")
        if self.current == "Services":
            self.facts(
                "Active port mappings",
                [("UPnP rules", len(self.data["xqsystem/upnp"]["list"]))],
            )
            self.table(
                ("Protocol", "Name", "Host", "Internal", "External"),
                [
                    tuple(
                        x.get(k, "—")
                        for k in ("protocol", "name", "ip", "cport", "rport")
                    )
                    for x in self.data["xqsystem/upnp"]["list"]
                ],
            )
            return
        x = self.data[MESH]
        f = self.card("Mesh roaming")
        mode = self.ui.field(
            f,
            "Threshold mode",
            "Manual" if int(x["manual_roaming_setting"]) else "Automatic",
            ["Automatic", "Manual"],
        )
        levels = [
            self.ui.field(f, b + " threshold (dBm)", x["roaming_rssi_thr"][key])
            for b, key in [("2.4 GHz", "2g"), ("5 GHz", "5g")]
        ]

        def roam():
            a, b = [number(v.get(), -95, -50) for v in levels]
            m = int(mode.get() == "Manual")
            self.apply(
                "Update mesh roaming thresholds",
                MESH,
                NET + "set_aimesh_config",
                dict(manual_roaming_setting=m, roam_rssi_thr_2g=a, roam_rssi_thr_5g=b),
                lambda y: (
                    int(y["manual_roaming_setting"]) == m
                    and (
                        not m
                        or [int(y["roaming_rssi_thr"][k]) for k in ("2g", "5g")]
                        == [a, b]
                    )
                ),
            )

        self.submit(f, "Save roaming", roam)

    def dhcp(self):
        d = self.data[DHCP]
        lan = d["info"]["lanIp"][0]
        f = self.facts(
            "Local network",
            [
                ("Router", lan["ip"]),
                ("Mask", lan["mask"]),
                ("DHCP", "Disabled" if int(d["info"]["ignore"]) else "Enabled"),
            ],
        )
        disabled = int(d["info"]["ignore"])
        if not disabled and validated(self.data):
            self.ui.button(
                self.ui.panel(f),
                "Disable DHCP",
                lambda: self.apply(
                    "Stop DHCP leases. Clients may lose LAN access unless another DHCP server is configured.",
                    DHCP,
                    NET + "set_lan_dhcp",
                    dict(ignore=1),
                    lambda y: int(y["info"]["ignore"]) == 1,
                    True,
                ),
                False,
            )
        wide = lan["mask"] == "255.255.0.0"
        if not wide and lan["mask"] != "255.255.255.0":
            return
        fields = [
            self.ui.field(f, k, v)
            for k, v in zip(
                [
                    "First IPv4 address" if wide else "First host number",
                    "Last IPv4 address" if wide else "Last host number",
                    "Lease (minutes)",
                    "Primary DNS",
                    "Secondary DNS",
                    "Gateway override",
                ],
                dhcp_values(d),
            )
        ]

        def update():
            values = [v.get().strip() for v in fields]
            p = dhcp_payload(dict(info=dict(d["info"], ignore=0)), values)
            self.apply(
                "Update DHCP pool, lease and DNS. The router may restart.",
                DHCP,
                NET + "set_lan_dhcp",
                p,
                lambda y: not int(y["info"]["ignore"]) and dhcp_values(y) == values,
                True,
            )

        self.submit(f, "Enable DHCP" if disabled else "Save DHCP", update)

    def bindings(self):
        d = self.data[BIND]
        rows = [(x["name"], x["ip"], x["mac"]) for x in d["list"]]
        tree = self.table(("Device", "Address", "MAC"), rows)

        def remove():
            require(tree.selection(), "Select a reservation first.")
            selected = [tree.item(i, "values")[2] for i in tree.selection()]
            mac = ";".join(selected)
            self.apply(
                "Remove reservations for " + mac,
                BIND,
                NET + "mac_unbind",
                dict(mac=mac),
                lambda y: all(x["mac"] not in selected for x in y["list"]),
            )

        self.submit(self.body, "Remove selected", remove)
        f = self.card("Reserve a LAN address")
        options = {x["mac"] + "   " + x.get("name", ""): x for x in d["devicelist"]}
        client = self.ui.field(f, "Client", choices=options)
        ip = self.ui.field(f, "IPv4 address")

        def add():
            require(client.get() in options, "Select a client.")
            x = options[client.get()]
            mac = x["mac"]
            addr = ip.get().strip()
            payload = reservation(
                d, self.data[DHCP]["info"]["lanIp"][0], mac, addr, x["name"]
            )
            self.apply(
                "Reserve " + addr + " for " + mac,
                BIND,
                NET + "mac_bind",
                payload,
                lambda y: any(
                    i["ip"] == addr and i["mac"].upper() == mac.upper()
                    for i in y["list"]
                ),
            )

        self.submit(f, "Add reservation", add)
        available = [
            x
            for x in options.values()
            if x.get("ip") and not any(y["mac"] == x["mac"] for y in d["list"])
        ]
        if available:
            self.ui.label(
                self.body,
                "Select clients to reserve their current addresses (Ctrl or Shift).",
                10,
                GRAY,
            )
            clients = self.table(
                ("Device", "Address", "MAC"),
                [(x.get("name", ""), x["ip"], x["mac"]) for x in available],
            )

            def bulk():
                items = [available[clients.index(i)] for i in clients.selection()]
                payload = bulk_reservations(
                    d, self.data[DHCP]["info"]["lanIp"][0], items
                )
                expected = {(x["mac"], x["ip"]) for x in items}
                self.apply(
                    f"Reserve {len(items)} current addresses",
                    BIND,
                    NET + "mac_bind",
                    payload,
                    lambda y: expected <= {(x["mac"], x["ip"]) for x in y["list"]},
                )

            self.submit(self.body, "Reserve selected addresses", bulk)

    def wan2(self):
        if not self.data[mg.MULTI]["multiwan"]["enable"]:
            self.ui.label(self.body, "Enable dual WAN first.", 11, GRAY)
            return
        self.wan_settings(True)

    def wan_settings(self, secondary=False):
        path = mg.WAN2 if secondary else WAN
        reply = self.data.get(path)
        w = reply.get("info") if isinstance(reply, dict) else None
        summary = wan_summary(reply)
        d = w.get("details") if isinstance(w, dict) else None
        name = "WAN2" if secondary else "WAN1"
        current = inverse(adv.MODES, str(summary["Type"]).strip().lower())
        if self.ui is sys.modules[__name__]:
            import desktop_navigation
            desktop_navigation.wan_info(self, name, summary, w, current)
        else:
            self.facts(
                name + " • Current connection",
                [
                    ("IPv4 type", current or "Not reported"),
                    *[
                        (key, summary[key])
                        for key in (
                            "IPv4 address",
                            "Subnet mask",
                            "Gateway",
                            "DNS",
                            "IPv6 mode",
                        )
                    ],
                ],
            )
        if not isinstance(d, dict):
            self.ui.label(
                self.body, "WAN configuration unavailable. Refresh to retry.", 11, GRAY
            )
            return
        configured = inverse(adv.MODES, str(d.get("wanType", "")).strip().lower())
        selected = configured or current
        if not configured:
            self.ui.label(
                self.body,
                "The router omitted its saved IPv4 type. Confirm the connection type before saving. DHCP obtains the address from the upstream modem.",
                11,
                GRAY,
                wraplength=510,
            )
        elif current and current != configured:
            self.ui.label(
                self.body,
                "The active connection differs from the saved configuration. Refresh before making changes.",
                11,
                GRAY,
                wraplength=510,
            )
        f = self.card("IPv4 connection")
        if self.ui is sys.modules[__name__]:
            heading = f.winfo_children()[0]
            benchmark = button(f, "DNS benchmark", lambda: self.show("DNS benchmark"), False)
            benchmark.pack_forget()
            benchmark.place(relx=1, y=0, anchor="ne")
            benchmark.config(pady=3, font=("Segoe UI", 10))
            heading.pack_configure(pady=(4, 6))
            form = tk.Frame(f, bg="white")
            form.pack(anchor="w", fill="x", padx=12)
            f = form
        else:
            self.ui.button(
                self.ui.panel(f), "DNS benchmark", lambda: self.show("DNS benchmark"), False
            )
        mode = self.ui.field(f, "Connection type", selected, adv.MODES)
        box = self.ui.panel(f)
        values = {}

        def render(*_):
            self.ui.clear(box)
            values.clear()
            if mode.get() == "Static IPv4":
                for k, title, key in [
                    ("ip", "WAN address", "ipaddr"),
                    ("mask", "Subnet mask", "netmask"),
                    ("gateway", "Gateway", "gateway"),
                ]:
                    values[k] = self.ui.field(box, title, d.get(key, ""))
            if mode.get() == "PPPoE":
                values["username"] = self.ui.field(
                    box, "ISP username", d.get("username", "")
                )
                values["password"] = self.ui.field(box, "ISP password", secret=True)
                values["mtu"] = self.ui.field(
                    box,
                    "MTU (1280–1492)",
                    w.get("mtu", 1480) if configured == "PPPoE" else "1480",
                )
                values["service"] = self.ui.field(
                    box, "Service name", d.get("service", "")
                )
                values["special"] = self.ui.field(
                    box,
                    "Special dialing",
                    "Yes" if str(w.get("special")) == "1" else "No",
                    ["Yes", "No"],
                )
            addresses = d.get("dns")
            if not isinstance(addresses, list):
                addresses = []
            dns = addresses + ["", ""]
            if mode.get() == "DHCP":
                manual = str(d.get("peerdns")) == "0" or (
                    d.get("peerdns") is None and bool(addresses)
                )
                if self.ui is sys.modules[__name__]:
                    dns_mode = tk.StringVar(value="Manual" if manual else "Automatic")
                    row = panel(box)
                    label(row, "DNS configuration", 10, GRAY, side="left", width=24)
                    for choice in ("Automatic", "Manual"):
                        ttk.Radiobutton(row, text=choice, value=choice, variable=dns_mode).pack(
                            side="left", padx=(0, 18))
                else:
                    dns_mode = self.ui.field(
                        box,
                        "DNS configuration",
                        "Manual" if manual else "Automatic",
                        ["Automatic", "Manual"],
                    )
                values["dns_mode"] = dns_mode
                dns_box = self.ui.panel(box)

                def switch_dns(*_):
                    self.ui.clear(dns_box)
                    for key in ("dns1", "dns2"):
                        values.pop(key, None)
                    if dns_mode.get() == "Manual":
                        values["dns1"] = self.ui.field(dns_box, "Primary DNS", dns[0])
                        values["dns2"] = self.ui.field(dns_box, "Secondary DNS", dns[1])
                    else:
                        self.ui.label(
                            dns_box,
                            "Use the DNS servers supplied by the DHCP server.",
                            10,
                            GRAY,
                        )

                dns_mode.trace_add("write", switch_dns)
                switch_dns()
            elif mode.get() in ("PPPoE", "Static IPv4"):
                self.ui.label(
                    box,
                    "Static IPv4 requires primary DNS. Leave both blank for ISP DNS on PPPoE.",
                    10,
                    GRAY,
                    wraplength=520,
                )
                values["dns1"] = self.ui.field(box, "Primary DNS", dns[0])
                values["dns2"] = self.ui.field(box, "Secondary DNS", dns[1])

        mode.trace_add("write", render)
        render()

        def change():
            require(mode.get() in adv.MODES, "Choose a connection type first.")
            inputs = {"dns1": "", "dns2": "", **{k: v.get() for k, v in values.items()}}
            if inputs.get("dns_mode") == "Manual":
                require(inputs["dns1"], "Enter primary DNS or select Automatic.")
            p = adv.wan_payload(
                mode.get(),
                inputs,
                self.data[DHCP]["info"]["lanIp"][0],
            )
            if secondary:
                p.update(wan_name="WAN2", wanMode="2.5G")
            self.apply(
                (
                    "Replace WAN2 configuration with "
                    if secondary
                    else "Replace WAN1 configuration with "
                )
                + mode.get()
                + " and "
                + (", ".join(filter(None, (p["dns1"], p["dns2"]))) or "ISP DNS")
                + ".",
                path,
                NET + "set_wan",
                p,
                lambda x: adv.wan_matches(x, p),
            )

        self.submit(f, "Save IPv4", change)
        if not configured:
            return
        self.mac_options(secondary, w)
        speed_key = mg.SPEED2 if secondary else adv.SPEED
        if speed_key in self.data:
            f = self.card("Ethernet negotiation")
            speed = self.ui.field(
                f,
                "WAN link speed",
                inverse(adv.SPEEDS, self.data[speed_key]),
                adv.SPEEDS,
            )

            def link():
                target = adv.SPEEDS[speed.get()]
                self.apply(
                    "Set WAN link to " + speed.get(),
                    speed_key,
                    NET + "set_wan_speed",
                    dict(speed=target, wan_name="WAN2")
                    if secondary
                    else dict(speed=target),
                    lambda x: x == target,
                )

            self.submit(f, "Save link speed", link)
        if configured == "PPPoE":
            on = 1 - int(w["status"])
            self.ui.button(
                self.ui.panel(f),
                ("Start" if on else "Stop") + " PPPoE",
                lambda: self.apply(
                    "Change PPPoE connection",
                    path,
                    NET + ("pppoe_start" if on else "pppoe_stop"),
                    dict(wan_name="WAN2") if secondary else {},
                    lambda y: int(y["info"]["status"]) == on,
                    True,
                ),
                False,
            )
        if secondary:
            return
        if adv.FIREWALL in self.data:
            new = 1 - self.data[adv.FIREWALL]["code"]
            f = self.card("IPv6 firewall   /   " + ("Off" if new else "On"))
            self.ui.button(
                self.ui.panel(f),
                ("Enable" if new else "Disable") + " IPv6 firewall",
                lambda: self.apply(
                    "Enable IPv6 firewall"
                    if new
                    else "Disable IPv6 firewall. LAN clients may accept inbound internet traffic.",
                    adv.FIREWALL,
                    NET + "set_ipv6_firewall",
                    dict(mode=new),
                    lambda y: y["code"] == new,
                ),
                False,
            )
        if adv.V6 not in self.data:
            return
        x = self.data[adv.V6]["wan6_cfg"]
        f = self.card("IPv6 connection")
        self.ui.label(f, "Current mode    " + x["ipv6_mode"], 10, GRAY)
        ip6 = self.ui.field(
            f, "Connection type", inverse(adv.IP6, x["ipv6_mode"]), adv.IP6
        )
        group = self.ui.panel(f)
        v = {}

        def draw6(*_):
            self.ui.clear(group)
            v.clear()
            mode = adv.IP6.get(ip6.get())
            if mode not in ("dhcpv6", "pppoev6", "static"):
                return
            if mode == "static":
                v["ip6addr"] = self.ui.field(
                    group, "WAN IPv6 address", x.get("ip6addr", "")
                )
                v["ip6gw"] = self.ui.field(group, "IPv6 gateway", x.get("ip6gw", ""))
            else:
                if mode == "pppoev6":
                    v["reuse"] = self.ui.field(
                        group,
                        "Use IPv4 PPPoE login",
                        "Yes" if int(x.get("use_pppoev4", 0)) else "No",
                        ["Yes", "No"],
                    )
                    v["user"] = self.ui.field(
                        group, "Separate username", x.get("username", "")
                    )
                    v["password"] = self.ui.field(
                        group, "Separate password", secret=True
                    )
                v["nat"] = self.ui.field(
                    group,
                    "NAT6",
                    "Enabled" if int(x.get("nat6_enabled", 0)) else "Disabled",
                    ["Enabled", "Disabled"],
                )
                self.ui.label(
                    group,
                    "Prefix applies only with NAT6 enabled. Leave DNS blank for automatic DNS.",
                    10,
                    GRAY,
                    wraplength=520,
                )
            v["ip6prefix"] = self.ui.field(
                group, "IPv6 network prefix", x.get("ip6prefix", "")
            )
            v["ip6prefixlen"] = self.ui.field(
                group, "Prefix length", x.get("ip6prefixlen", 64)
            )
            dns = list(x.get("dns") or []) + ["", ""]
            v["dns1"] = self.ui.field(group, "Primary IPv6 DNS", dns[0])
            v["dns2"] = self.ui.field(group, "Secondary IPv6 DNS", dns[1])

        ip6.trace_add("write", draw6)
        draw6()

        def set6():
            p = adv.ipv6_payload(
                adv.IP6[ip6.get()],
                {k: t.get() for k, t in v.items()},
                d["wanType"].lower(),
            )
            self.apply(
                "Set WAN IPv6 to "
                + ip6.get()
                + ". LAN addressing is configured separately.",
                adv.V6,
                NET + "set_wan6_v2",
                p,
                lambda y: adv.match6(y, p),
            )

        self.submit(f, "Save IPv6", set6)
        if adv.LAN6 in self.data:
            lan = self.data[adv.LAN6]["lan6_cfg"]
            f = self.card("LAN IPv6 addressing")
            choice = self.ui.field(
                f,
                "Client addressing",
                inverse(adv.LAN_MODES, str(lan["mode"])),
                adv.LAN_MODES,
            )
            bits = self.ui.field(f, "Prefix length", lan["ip6assign"])

            def lan6():
                p = dict(
                    mode=adv.LAN_MODES[choice.get()],
                    ip6assign=number(bits.get(), 48, 64),
                )
                self.apply(
                    "Set LAN IPv6 addressing to " + choice.get(),
                    adv.LAN6,
                    NET + "set_lan6_v2",
                    p,
                    lambda y: all(
                        str(y["lan6_cfg"][k]) == str(val) for k, val in p.items()
                    ),
                )

            self.submit(f, "Save LAN IPv6", lan6)

    def smart_form(self, box, info):
        self.ui.clear(box)
        modes = ["Off", "Domain", "Device"]
        current = int(info["mode"]) if int(info["switch"]) else 0
        choice = self.ui.field(box, "Route VPN traffic by", modes[current], modes)

        def switch():
            mode = modes.index(choice.get())
            self.apply(
                "Smart VPN — " + choice.get(),
                mg.SMART,
                adv.MI + "smartvpn_switch",
                dict(enable=int(bool(mode)), mode=mode or current or 1),
                lambda x: (
                    int(x["info"]["switch"]) == bool(mode)
                    and (not mode or int(x["info"]["mode"]) == mode)
                ),
                True,
            )

        self.submit(box, "Save Smart VPN mode", switch)
        if not current:
            return
        device = current == 2
        key = "mlist" if device else "ulist"
        rules = info.get(key) or []
        selection = self.ui.tk.Listbox(box, height=5, exportselection=False)
        selection.pack(fill="x")
        for x in rules:
            selection.insert("end", x)
        entry = self.ui.field(box, "MAC address" if device else "Domain")

        def edit(remove):
            if remove:
                require(selection.curselection(), "Select a rule.")
            value = (
                selection.get(selection.curselection()[0])
                if remove
                else (mg.mac if device else mg.hostname)(entry.get())
            )
            data = {"macs" if device else "url": value, "opt": int(remove)}
            self.apply(
                ("Remove " if remove else "Add ") + value,
                mg.SMART,
                adv.MI + ("smartvpn_mac" if device else "smartvpn_url"),
                data,
                lambda x: (
                    (value.lower() in [v.lower() for v in x["info"].get(key) or []])
                    != remove
                ),
            )

        self.submit(box, "Add rule", lambda: edit(False))
        self.submit(box, "Remove selected rule", lambda: edit(True))

    def vpn(self):
        box = self.card("Smart VPN")
        self.ui.button(
            box,
            "Load routing rules",
            lambda: self.run(
                lambda: self.r.api(mg.SMART)["info"], lambda x: self.smart_form(box, x)
            ),
            False,
        )
        d = self.data[adv.VPN]
        current = d["current"]
        status = self.data[adv.STATE]
        profiles = d["list"]
        states = [
            "Connected",
            "Connecting",
            "Connection failed",
            "Disconnected",
            "Inactive",
        ]
        code = int(status["status"])
        f = self.card("Router VPN client")
        self.ui.label(
            f,
            (states[code] if 0 <= code < len(states) else "Unknown")
            + "    ·    "
            + str(status.get("uptime", 0))
            + " seconds",
            11,
            BLUE,
            True,
        )
        self.ui.label(
            f,
            "This firmware offers legacy PPTP and L2TP profiles. Use only with a compatible service on a trusted network.",
            10,
            GRAY,
            wraplength=540,
        )
        opts = {"Create profile": None}
        for v in profiles:
            opts[str(v["id"]) + "  /  " + v["oname"]] = v
        sel = self.ui.field(
            f,
            "Profile",
            next(
                (k for k, v in opts.items() if v and v["id"] == current.get("id")),
                "Create profile",
            ),
            opts,
        )
        box = self.ui.panel(f)

        def draw(*_):
            self.ui.clear(box)
            item = opts[sel.get()] or {}
            ident = item.get("id")
            active = ident is not None and ident == current.get("id")
            if ident is not None:
                row = self.ui.panel(box)

                def switch(on):
                    def matches(y):
                        if not on:
                            return int(y["status"]) in (3, 4)
                        return (
                            int(y["status"]) == 0
                            and self.r.api(adv.VPN)["current"]["id"] == ident
                        )

                    self.apply(
                        ("Connect " if on else "Disconnect ") + item["oname"],
                        adv.STATE,
                        adv.SYS + "vpn_switch",
                        dict(id=ident, conn=on),
                        matches,
                        True,
                    )

                if active and code in (0, 1):
                    self.ui.button(row, "Disconnect VPN", lambda: switch(0))
                else:
                    self.ui.button(row, "Connect VPN", lambda: switch(1))
                    self.ui.button(
                        row,
                        "Delete profile",
                        lambda: self.apply(
                            "Delete VPN profile " + item["oname"],
                            adv.VPN,
                            adv.SYS + "del_vpn",
                            dict(id=ident),
                            lambda y: all(i["id"] != ident for i in y["list"]),
                            True,
                        ),
                        False,
                        "left",
                    )
                if active:
                    auto = 1 - int(current["auto"])
                    self.ui.button(
                        self.ui.panel(box),
                        ("Enable" if auto else "Disable") + " automatic connection",
                        lambda: self.apply(
                            "Change VPN startup behavior",
                            adv.VPN,
                            adv.SYS + "set_vpnauto",
                            dict(auto=auto),
                            lambda y: int(y["current"]["auto"]) == auto,
                            True,
                        ),
                        False,
                    )
            name = self.ui.field(box, "Profile name", item.get("oname", ""))
            proto = self.ui.field(
                box, "Protocol", item.get("proto", "l2tp").upper(), ["L2TP", "PPTP"]
            )
            server = self.ui.field(box, "Server", item.get("server", ""))
            user = self.ui.field(box, "Username", item.get("username", ""))
            pw = self.ui.field(box, "Password", secret=True)

            def submit():
                p = adv.profile(
                    name.get(), proto.get(), server.get(), user.get(), pw.get(), ident
                )
                require(
                    not any(
                        x["oname"] == p["oname"] and x["id"] != ident for x in profiles
                    ),
                    "Choose a unique name.",
                )

                def check(y):
                    return any(
                        all(x.get(k) == v for k, v in p.items() if k != "password")
                        and (
                            x.get("password") == p["password"]
                            if "password" in x
                            else False
                        )
                        for x in y["list"]
                    )

                self.apply(
                    "Save " + p["oname"] + " for " + p["server"],
                    adv.VPN,
                    adv.SYS + "set_vpn",
                    p,
                    check,
                )
                pw.set("")

            self.submit(box, "Save profile", submit)

        sel.trace_add("write", draw)
        draw()

    def qos(self):
        d = self.data[adv.QOS]
        on = int(d["status"]["on"])
        band = d["band"]
        f = self.card("Quality of service   /   " + ("On" if on else "Off"))
        self.ui.label(
            f,
            "Enter the speeds provided by your ISP, in megabits per second.",
            10,
            GRAY,
        )
        up = self.ui.field(f, "Upload (Mbps)", band["upload"])
        down = self.ui.field(f, "Download (Mbps)", band["download"])

        def bandwidth():
            p = dict(
                manual=1,
                upload=adv.amount(up.get(), 0.01),
                download=adv.amount(down.get(), 8),
            )
            self.apply(
                "Set upload to "
                + up.get()
                + " and download to "
                + down.get()
                + " Mbps",
                adv.QOS,
                adv.MI + "set_band",
                p,
                lambda y: all(
                    float(y["band"][k]) == p[k] for k in ("upload", "download")
                ),
            )

        self.submit(f, "Save bandwidth", bandwidth)

        def toggle():
            require(
                on or min(float(band[k]) for k in ("upload", "download")) > 0,
                "Save bandwidth first.",
            )
            self.apply(
                "Turn QoS " + ("off" if on else "on"),
                adv.QOS,
                adv.MI + "qos_switch",
                dict(on=1 - on),
                lambda y: int(y["status"]["on"]) == 1 - on,
                True,
            )

        self.submit(f, "Disable QoS" if on else "Enable QoS", toggle)
        if not on:
            self.ui.label(f, "Enable QoS to load device and guest limits.", 10, GRAY)
            return
        if int(d["status"]["mode"]) != 3:
            self.ui.button(
                self.ui.panel(f),
                "Enable per-device limits",
                lambda: self.apply(
                    "Use per-device limits",
                    adv.QOS,
                    adv.MI + "qos_mode",
                    dict(mode=3),
                    lambda y: int(y["status"]["mode"]) == 3,
                    True,
                ),
            )
            return
        clients = {
            i["mac"] + "   " + i.get("name", ""): i
            for i in d["list"]
            if int(i.get("port", 0)) != 3
        }
        maxup, maxdown = [float(band[k]) * 128 for k in ("upload", "download")]
        if clients:
            f = self.card("Device limits   /   KB per second")
            who = self.ui.field(f, "Client", next(iter(clients)), clients)
            a = self.ui.field(f, "Maximum upload")
            b = self.ui.field(f, "Maximum download")

            def load(*_):
                q = clients[who.get()]["qos"]
                a.set(q["upmax"])
                b.set(q["downmax"])

            who.trace_add("write", load)
            load()

            def update():
                mac = clients[who.get()]["mac"]
                u, v = adv.amount(a.get(), 0, maxup), adv.amount(b.get(), 0, maxdown)
                p = adv.limits(d["list"], mac, u, v)
                self.apply(
                    "Update limits for " + mac,
                    adv.QOS,
                    adv.MI + "qos_limits",
                    p,
                    lambda y: any(
                        i["mac"] == mac
                        and float(i["qos"]["upmax"]) == u
                        and float(i["qos"]["downmax"]) == v
                        for i in y["list"]
                    ),
                )

            self.submit(f, "Save device limits", update)
        f = self.card("Guest network share")
        guest = d["guest"]
        gu = self.ui.field(f, "Upload (%)", round(float(guest["percent_up"]) * 100, 2))
        gd = self.ui.field(f, "Download (%)", round(float(guest["percent"]) * 100, 2))

        def share():
            p = dict(
                percent_up=adv.amount(gu.get(), 0, 100) / 100,
                percent=adv.amount(gd.get(), 0, 100) / 100,
            )
            self.apply(
                "Change guest bandwidth share",
                adv.QOS,
                adv.MI + "qos_guest",
                p,
                lambda y: all(
                    abs(float(y["guest"][k]) - v) < 0.0001 for k, v in p.items()
                ),
                True,
            )

        self.submit(f, "Save guest limits", share)

    def forwarding(self):
        rules = self.data[adv.PORT]["list"] + self.data[adv.RANGE]["list"]
        rows = []
        for x in rules:
            a, b = adv.span(x)
            rows.append(
                (
                    x["name"],
                    inverse(adv.PROTO, int(x["proto"])),
                    str(a) if a == b else f"{a}–{b}",
                    x["destip"],
                    x.get("destport", "Same"),
                )
            )
        tree = self.table(
            ("Name", "Protocol", "External", "LAN address", "Internal"), rows
        )

        def remove():
            require(tree.selection(), "Select a forwarding rule.")
            x = rules[tree.index(tree.selection()[0])]
            a, b = adv.span(x)
            self.apply(
                "Delete " + x["name"] + " on port " + str(a),
                adv.PORT if a == b else adv.RANGE,
                adv.SYS + "delete_redirect",
                dict(port=a, proto=x["proto"]),
                lambda y: (
                    not any(
                        adv.span(i) == (a, b) and int(i["proto"]) == int(x["proto"])
                        for i in y["list"]
                    )
                ),
            )

        self.submit(self.body, "Remove selected", remove)
        f = self.card("New forwarding rule")
        self.ui.label(
            f,
            "A range uses the same internal ports. For one port, leave the range end blank.",
            10,
            GRAY,
            wraplength=520,
        )
        name = self.ui.field(f, "Rule name")
        proto = self.ui.field(f, "Protocol", "TCP", adv.PROTO)
        ip = self.ui.field(f, "LAN address")
        start = self.ui.field(f, "External port")
        end = self.ui.field(f, "Range end (optional)")
        dest = self.ui.field(f, "Internal port (optional)")

        def add():
            p = adv.redirect(
                self.data[DHCP]["info"]["lanIp"][0],
                rules,
                name.get(),
                proto.get(),
                ip.get(),
                start.get(),
                end.get(),
                dest.get(),
            )
            single = "sport" in p
            self.apply(
                "Expose "
                + ip.get()
                + " to incoming "
                + proto.get()
                + " traffic on "
                + start.get()
                + (" → " + str(p["dport"]) if single else "–" + end.get()),
                adv.PORT if single else adv.RANGE,
                adv.SYS + ("add_redirect" if single else "add_range_redirect"),
                p,
                lambda y: any(adv.rule_matches(x, p) for x in y["list"]),
            )

        self.submit(f, "Add rule", add)

    def firmware(self):
        def package():
            path = self.ui.filedialog.askopenfilename(
                filetypes=[("Xiaomi plugin", "*.mpk")]
            )
            if not path:
                return

            def confirm(digest):
                if self.ui.messagebox.askokcancel(
                    "Install Xiaomi plugin",
                    f"Install only a trusted Xiaomi package. The digest does not verify its publisher.\n{path}\nSHA-256 {digest}",
                    default="cancel",
                ):
                    self.run(
                        lambda: adv.install_plugin(self.r, path, digest),
                        lambda _: self.ui.messagebox.showinfo(
                            "Plugin", "Router reported installation success."
                        ),
                        "Installing plugin…",
                    )

            self.run(lambda: adv.plugin_file(path)[1], confirm, "Inspecting package…")

        self.ui.button(
            self.card("Local Xiaomi plugin"), "Review MPK file", package, False
        )
        hw = self.data[STATUS]["hardware"]
        f = self.facts(
            "Installed software",
            [("Hardware", hw["platform"]), ("Release", hw["version"])],
        )
        self.ui.label(
            f,
            "Use an original Xiaomi RN02 release image. Inspection is offline. A matching header and digest alone do not establish authenticity.",
            10,
            GRAY,
            wraplength=520,
        )
        box = self.ui.panel(f)

        def inspect():
            if self.busy:
                return
            path = self.ui.filedialog.askopenfilename(
                title="Inspect local release", filetypes=[("Xiaomi firmware", "*.bin")]
            )
            if not path:
                return
            self.ui.clear(box)

            def show(result):
                version, digest = result
                self.ui.label(
                    box,
                    "RN02   /   "
                    + version
                    + ("   •   Already installed" if version == hw["version"] else ""),
                    12,
                    BLUE,
                    True,
                )
                self.ui.label(box, "SHA-256", 10, GRAY)
                hashbox = self.ui.ttk.Entry(box, font=("Consolas", 10))
                hashbox.insert(0, digest)
                hashbox.configure(state="readonly")
                hashbox.pack(fill="x")

                def flash():
                    if self.busy:
                        return
                    phrase = "INSTALL " + version
                    answer = self.ui.simpledialog.askstring(
                        "Confirm firmware installation",
                        f"Upload and install RN02 {version} on {self.last}?\nThis will interrupt service. Back up your configuration first.\nUse a wired connection and keep power connected.\n\nType {phrase} to proceed.",
                    )
                    if answer != phrase:
                        return

                    def installed(ver):
                        self.pending = (self.last, ver)
                        self.ui.messagebox.showinfo(
                            "Installation requested",
                            "The router accepted the flash request. Keep power connected. After reboot, sign in again to check the installed version.",
                        )
                        self.login()

                    def job():
                        try:
                            return adv.install(self.r, path, digest)
                        except Exception as e:
                            detail = (
                                str(e)
                                if isinstance(e, (ValueError, RuntimeError))
                                else "Transfer status unknown."
                            )
                            raise RuntimeError(
                                detail
                                + " Keep power connected and check the installed version before retrying."
                            ) from None

                    self.run(
                        job,
                        installed,
                        "Uploading and requesting installation. Keep power connected…",
                    )

                if tuple(map(int, version.split("."))) < tuple(
                    map(int, hw["version"].split("."))
                ):
                    self.ui.label(box, "Older release. Installation blocked.", 10, GRAY)
                else:
                    self.ui.button(self.ui.panel(box), "Install this release", flash)

            self.run(
                lambda: adv.inspect_image(adv.read_file(path, 128 * 1024**2)),
                show,
                "Inspecting image…",
            )

        self.ui.button(self.ui.panel(f), "Inspect firmware file", inspect, False)
        f = self.card("Configuration backup and restore")
        self.ui.label(
            f,
            "Archives include router, Wi-Fi and ISP credentials. Store privately. Restore only a trusted backup from this router.",
            10,
            GRAY,
            wraplength=540,
        )
        row = self.ui.panel(f)
        restorebox = self.ui.panel(f)

        def export():
            if self.busy:
                return
            path = self.ui.filedialog.asksaveasfilename(
                title="Save a new backup",
                defaultextension=".gz",
                initialfile="RN02-config.tar.gz",
                filetypes=[("Router archive", "*.gz")],
            )
            if not path:
                return
            if adv.Path(path).exists():
                self.ui.messagebox.showwarning("Backup", "Choose a new file name.")
                return
            self.run(
                lambda: adv.backup(self.r, path),
                lambda _: self.ui.messagebox.showinfo(
                    "Backup", "Saved configuration archive."
                ),
                "Creating backup…",
            )

        self.ui.button(row, "Create backup", export, True, "left")

        def choose():
            if self.busy:
                return
            path = self.ui.filedialog.askopenfilename(
                title="Upload configuration for review",
                filetypes=[("Router archive", "*.gz")],
            )
            if not path:
                return
            if not self.ui.messagebox.askokcancel(
                "Stage backup",
                "Upload this archive to the router for review? Settings will be applied only after confirmation.",
                default="cancel",
            ):
                return
            self.ui.clear(restorebox)

            def review(keys):
                checks = {}
                for k in keys:
                    checks[k] = self.ui.tk.BooleanVar()
                    self.ui.ttk.Checkbutton(
                        restorebox, text=adv.KEYS[k], variable=checks[k]
                    ).pack(anchor="w")

                def apply():
                    chosen = [k for k, v in checks.items() if v.get()]
                    require(chosen, "Select sections to restore.")
                    if not self.ui.messagebox.askokcancel(
                        "Restore configuration",
                        "Replace these settings on "
                        + self.last
                        + "?\n"
                        + "\n".join(adv.KEYS[k] for k in chosen)
                        + "\nThe router address or password may change. A restart may follow.",
                        default="cancel",
                    ):
                        return

                    def done(_):
                        self.ui.messagebox.showinfo(
                            "Restore requested",
                            "Restore accepted. Reconnect and check the restored settings.",
                        )
                        self.login()

                    self.run(
                        lambda: adv.restore(self.r, chosen),
                        done,
                        "Restoring configuration…",
                    )

                self.submit(restorebox, "Restore selected", apply)

            self.run(
                lambda: adv.stage_restore(self.r, path),
                review,
                "Checking backup with router…",
            )

        self.ui.button(row, "Review backup", choose, False)

    def ddns(self):
        entries = self.data[mg.DDNS]["list"]
        f = self.card("Dynamic DNS providers")
        self.ui.label(
            f,
            "Saving a new profile enables it. The router sends updates to the provider. Credentials travel over local HTTP.",
            10,
            GRAY,
            wraplength=540,
        )
        options = {"New provider": None}
        for x in entries:
            options[str(x["id"]) + "   " + x["domain"]] = x
        selected = self.ui.field(f, "Profile", next(iter(options)), options)
        box = self.ui.panel(f)

        def render(*_):
            self.ui.clear(box)
            x = options[selected.get()]
            settings = x or {}
            if x:
                ident = int(x["id"])
                on = 1 - int(x["enabled"])
                status = {1: "Connected", 2: "Connecting"}.get(
                    int(x["status"]), "Disconnected"
                )
                self.ui.label(
                    box,
                    ("Disabled" if on else status)
                    + "    •    "
                    + str(x.get("lastupdate") or "No update recorded"),
                    10,
                    BLUE,
                )
                row = self.ui.panel(box)
                self.ui.button(
                    row,
                    "Delete",
                    lambda: self.apply(
                        "Delete " + x["domain"],
                        mg.DDNS,
                        NET + "ddns_del",
                        dict(id=ident),
                        lambda y: all(int(i["id"]) != ident for i in y["list"]),
                        True,
                    ),
                    False,
                    "left",
                )
                self.ui.button(
                    row,
                    "Enable" if on else "Disable",
                    lambda: self.apply(
                        ("Enable " if on else "Disable ") + x["domain"],
                        mg.DDNS,
                        NET + "ddns_switch",
                        dict(id=ident, on=on),
                        lambda y: any(
                            int(i["id"]) == ident and int(i["enabled"]) == on
                            for i in y["list"]
                        ),
                        True,
                    ),
                    False,
                )
            provider = self.ui.field(
                box,
                "Provider",
                inverse(mg.PROVIDERS, int(x["id"])) if x else "No-IP",
                [inverse(mg.PROVIDERS, int(x["id"]))] if x else mg.PROVIDERS,
            )
            domain = self.ui.field(box, "DNS hostname", settings.get("domain", ""))
            credentials = self.ui.panel(box)

            def auth(*_):
                self.ui.clear(credentials)
                key = mg.PROVIDERS[provider.get()]
                access = key in (4, 5, 6, 7)
                user = (
                    self.ui.field(
                        credentials, "Access key ID" if access else "Username"
                    )
                    if key != 8
                    else self.ui.tk.StringVar()
                )
                password = self.ui.field(
                    credentials,
                    "API token"
                    if key == 8
                    else "Access key secret"
                    if access
                    else "Password",
                    secret=True,
                )
                credentials.fields = (user, password)

            provider.trace_add("write", auth)
            auth()
            dual = int(self.data.get(mg.MULTI, {}).get("multiwan", {}).get("enable", 0))
            wan = self.ui.field(
                box,
                "Uplink",
                settings.get("wanname") or "WAN1",
                ["WAN1", "WAN2"] if dual else ["WAN1"],
            )
            ipv6 = (
                self.data.get(adv.V6, {}).get("wan6_cfg", {}).get("ipv6_mode", "off")
                != "off"
            )
            family = self.ui.field(
                box,
                "Records",
                inverse(mg.FAMILIES, int(settings.get("iptype", 0))),
                mg.FAMILIES if ipv6 else ["IPv4"],
            )
            minutes = self.ui.field(
                box, "Check every (minutes)", settings.get("checkinterval", 5)
            )
            hours = self.ui.field(box, "Force update (hours)", "1" if not x else "")
            if x:

                def load():
                    def job():
                        info = self.r.api(
                            NET + "ddns_get_server", dict(id=int(x["id"]))
                        )
                        return {
                            k: info[k]
                            for k in (
                                "forceinterval",
                                "wanindex",
                                "checkinterval",
                                "iptype",
                                "domain",
                            )
                        }

                    def fill(info):
                        hours.set(info["forceinterval"])
                        wan.set(info["wanindex"])
                        minutes.set(info["checkinterval"])
                        family.set(inverse(mg.FAMILIES, int(info["iptype"])))
                        domain.set(info["domain"])

                    self.run(job, fill)

                self.ui.button(
                    self.ui.panel(box), "Load non-secret settings", load, False
                )

            def save_profile():
                user, pw = credentials.fields
                p = mg.ddns(
                    provider.get(),
                    domain.get(),
                    user.get(),
                    pw.get(),
                    wan.get(),
                    family.get(),
                    minutes.get(),
                    hours.get(),
                    bool(x),
                )
                require(
                    x or all(int(i["id"]) != p["id"] for i in entries),
                    "Edit the existing profile for this provider.",
                )
                self.apply(
                    "Register "
                    + p["domain"]
                    + " using "
                    + provider.get()
                    + " on "
                    + wan.get(),
                    mg.DDNS,
                    NET + ("ddns_edit" if x else "ddns_add"),
                    p,
                    lambda y: mg.ddns_matches(self.r, y, p),
                )
                pw.set("")
                user.set("")

            self.submit(box, "Save profile", save_profile)

        selected.trace_add("write", render)
        render()
        if entries:

            def reload_profiles():
                if self.busy or not self.ui.messagebox.askokcancel(
                    "Dynamic DNS",
                    "Ask the router to reload DDNS providers?",
                    default="cancel",
                ):
                    return
                self.run(
                    lambda: self.r.api(NET + "ddns_reload"), lambda _: self.refresh()
                )

            self.ui.button(self.ui.panel(f), "Reload providers", reload_profiles, False)

    def dmz(self):
        x = self.data[mg.DMZ]
        state = int(x["status"])
        f = self.card(
            "DMZ host   /   "
            + {0: "Off", 1: "Active", 2: "Blocked by port forwarding"}[state]
        )
        self.ui.label(
            f,
            "DMZ sends unsolicited incoming traffic to a single LAN device. Reserve its IP address first. Only enable this if you intend to expose that device.",
            11,
            GRAY,
            wraplength=530,
        )
        if state == 2:
            return
        if state == 1:
            self.ui.button(
                self.ui.panel(f),
                "Disable DMZ",
                lambda: self.apply(
                    "Remove the DMZ host",
                    mg.DMZ,
                    adv.SYS + "dmz_off",
                    {},
                    lambda y: int(y["status"]) == 0,
                    True,
                ),
                False,
            )
        options = {
            i["mac"] + "   " + str(i.get("name", "")): i.get("ip", "")
            for i in self.data.get(BIND, {}).get("devicelist", [])
            if i.get("ip")
        }
        ip = self.ui.field(f, "Host IPv4 address", x.get("ip", ""))
        if options:
            client = self.ui.field(f, "Fill from device", "", options)
            client.trace_add("write", lambda *_: ip.set(options.get(client.get(), "")))

        def update():
            p = mg.target(x, ip.get().strip())
            self.apply(
                "Expose "
                + p["ip"]
                + " as the DMZ host to unsolicited inbound internet traffic",
                mg.DMZ,
                adv.SYS + "set_dmz",
                p,
                lambda y: int(y["status"]) == 1 and y.get("ip") == p["ip"],
            )

        self.submit(f, "Set DMZ host", update)

    def multiwan(self):
        if self.balance:
            f = self.card("Adaptive balancing is managing the weights")
            self.ui.label(f, self.balance_status, 10, GRAY, wraplength=560)
            self.ui.button(
                self.ui.panel(f),
                "Adaptive balancing",
                lambda: self.show("Adaptive balancing"),
            )
            return
        d = self.data[mg.MULTI]["multiwan"]
        ports = self.data[mg.PORTS]
        config = d.get("policy", {})
        enabled = int(d["enable"])
        f = self.card("Dual WAN   /   " + ("Enabled" if enabled else "Disabled"))
        tools = self.ui.panel(f)
        self.ui.button(tools, "Check uplinks and DNS", self.check_links)
        if enabled:
            self.ui.button(
                tools, "Failover test", lambda: self.show("Failover test"), False
            )
        if enabled:
            self.ui.label(
                f,
                "Configured policy    " + inverse(mg.MODES, int(config["mode"])),
                10,
                GRAY,
            )
        if enabled and str(config.get("mode")) in ("1", "2"):
            self.ui.label(
                f,
                failover_status(config),
                11,
                BLUE,
                True,
                wraplength=480,
                justify="left",
            )
        elif config.get("currwan"):
            self.ui.label(
                f,
                "Current uplink    "
                + {"wan": "WAN1", "wan_2": "WAN2"}.get(
                    config["currwan"], str(config["currwan"])
                ),
                10,
                BLUE,
            )
        google_option = "DHCP + Google DNS on both"
        existing = "Preserve existing settings"
        protection = self.ui.field(
            f,
            "Next mode change",
            google_option,
            [google_option, existing],
        )
        self.ui.label(
            f,
            "Google DNS uses 8.8.8.8 and 8.8.4.4. The app checks both links after switching. It will not replace static IP or PPPoE settings.",
            10,
            GRAY,
            wraplength=490,
            justify="left",
        )
        available = mg.free_ports(ports, "wan2")
        current = next(
            (str(x["port"]) for x in d.get("port_map", []) if x["name"] == "WAN2"), ""
        )
        if enabled and str(config.get("mode")) == "0":
            quick = self.ui.panel(f)
            self.ui.label(quick, "Turn off load balancing", 12, INK, True)
            self.ui.label(
                quick,
                "Choose the preferred link. The other link stays available as backup. Current port assignments are kept.",
                10,
                GRAY,
                wraplength=470,
                justify="left",
            )

            def prefer(index):
                name = inverse(mg.MODES, index)
                plan = mg.dual(d, ports, True, name, current, "", "")
                self.apply(
                    "Turn off load balancing. " + name,
                    mg.MULTI,
                    mg.SET_PS,
                    plan,
                    lambda reply: mg.dual_matches(reply, plan),
                    both=protection.get() == google_option,
                )

            row = self.ui.panel(quick)
            self.ui.button(row, "Prefer WAN1", lambda: prefer(1))
            self.ui.button(row, "Prefer WAN2", lambda: prefer(2), False)
        secondary = self.ui.field(f, "WAN2 Ethernet port", current, available or [""])
        mode = self.ui.field(
            f,
            "Routing mode",
            inverse(mg.MODES, int(config.get("mode", 0)))
            if enabled
            else "Prefer WAN1, WAN2 backup",
            mg.MODES,
        )
        self.ui.label(
            f,
            "Traffic weights apply only in load balancing mode.",
            10,
            GRAY,
            wraplength=500,
        )
        capacity = self.ui.panel(f)
        speeds = []
        draft = [config.get("bandwidth_wan" + str(i), "") for i in (1, 2)]

        def update_capacity(*_):
            if speeds:
                draft[:] = [value.get() for value in speeds]
            speeds.clear()
            self.ui.clear(capacity)
            if mode.get() != "Load balancing":
                self.ui.label(
                    capacity,
                    "Weights disabled • The backup link takes over on failure.",
                    10,
                    BLUE,
                    True,
                    wraplength=480,
                )
                return
            for i, value in enumerate(draft, 1):
                speeds.append(self.ui.field(capacity, f"WAN{i} capacity (Mbps)", value))

        mode.trace_add("write", update_capacity)
        update_capacity()

        def change(on):
            p = mg.dual(
                d,
                ports,
                on,
                mode.get(),
                secondary.get(),
                *([v.get() for v in speeds] if speeds else ["", ""]),
            )
            self.apply(
                (
                    "Set "
                    + mode.get()
                    + " with WAN2 on port "
                    + secondary.get()
                    + ". Dual WAN conflicts with VPN, QoS and repeater modes."
                )
                if on
                else "Disable dual WAN and release the secondary port",
                mg.MULTI,
                mg.SET_PS,
                p,
                lambda y: mg.dual_matches(y, p),
                both=bool(on and protection.get() == google_option),
            )

        self.submit(
            f, "Save dual WAN" if enabled else "Enable dual WAN", lambda: change(True)
        )
        if not enabled:
            return
        self.submit(f, "Disable dual WAN", lambda: change(False))
        if mg.REMIND in self.data:
            flag = 1 - int(self.data[mg.REMIND]["noremind"])
            self.ui.button(
                self.ui.panel(f),
                ("Mute" if flag else "Show") + " WAN reminders",
                lambda: self.apply(
                    "Change WAN reminders",
                    mg.REMIND,
                    adv.MI + "set_wan_no_remind",
                    dict(noremind=flag),
                    lambda y: int(y["noremind"]) == flag,
                ),
                False,
            )
        if int(config.get("mode", -1)) != 0:
            return
        data = self.data[mg.RULES]
        rows = mg.policies(data)
        f = self.card("Device routing policies")
        self.ui.label(
            f,
            "Select a row to edit its preferred uplink or remove the policy.",
            10,
            GRAY,
        )
        tree = self.table(
            ("Device", "MAC", "Preferred WAN"),
            [(x.get("oname", ""), x["mac"], x["wan"]) for x in rows],
        )
        f = self.card("Add or edit a preference")
        clients = {
            i["mac"] + "   " + i.get("oname", ""): i
            for i in self.data.get(mg.CLIENTS, {}).get("info", [])
        }
        device = self.ui.field(f, "Known device", "", clients or [""])
        address = self.ui.field(f, "MAC address")
        name = self.ui.field(f, "Name for manual entry")
        wan = self.ui.field(f, "Preferred uplink", "WAN1", ["WAN1", "WAN2"])

        def select(x):
            address.set(x["mac"])
            name.set(x.get("oname", ""))
            wan.set(x.get("wan", "WAN1"))

        device.trace_add(
            "write",
            lambda *_: (
                select(clients[device.get()]) if device.get() in clients else None
            ),
        )
        tree.bind(
            "<<TreeviewSelect>>",
            lambda e: (
                select(rows[tree.index(tree.selection()[0])])
                if tree.selection()
                else None
            ),
        )

        def route(delete):
            addr = mg.mac(address.get())
            manual = not any(i["mac"].upper() == addr for i in clients.values())
            p = mg.policy(rows, addr, wan.get(), name.get(), manual, delete)
            expected = mg.policy_state(data)
            if delete:
                expected.pop(addr)
            else:
                expected[addr] = p["wan"]
            self.apply(
                ("Remove preference for " if delete else "Prefer " + p["wan"] + " for ")
                + addr,
                mg.RULES,
                NET + "set_multiwan_dev_policy",
                p,
                lambda y: mg.policy_state(y) == expected,
            )

        self.submit(f, "Save preference", lambda: route(False))
        self.submit(f, "Remove preference", lambda: route(True))

    def ethernet(self):
        d = self.data[mg.PORTS]
        self.table(
            ("Port", "Link speed", "Assignment"),
            [(x["port"], x.get("speed", "—"), mg.port_label(x["service"])) for x in d["ports"]],
        )
        f = self.card("Port assignments")
        services = [k for k, v in mg.SERVICES.items() if mg.PS + v in self.data]
        if not services:
            return
        choice = self.ui.field(f, "Service", services[0], services)
        box = self.ui.panel(f)

        def render(*_):
            self.ui.clear(box)
            key = mg.SERVICES[choice.get()]
            read = mg.PS + key
            x = self.data[read][key]
            used = str(x.get("ports", "")).split()
            options = sorted(set(mg.free_ports(d, key) + used))
            self.ui.label(box, "Enabled" if int(x["enable"]) else "Disabled", 11, BLUE)
            if key == "lag":
                self.ui.label(
                    box,
                    "Choose two ports and configure aggregation on the connected device.",
                    10,
                    GRAY,
                    wraplength=510,
                )
            ports = [
                self.ui.field(
                    box,
                    "Port " + str(i + 1),
                    used[i] if i < len(used) else "",
                    options or [""],
                )
                for i in range(2 if key == "lag" else 1)
            ]
            if key == "iptv":
                profile = self.ui.field(
                    box,
                    "Profile",
                    "Bridge" if int(x["profile"]) else "Custom",
                    ["Bridge", "Custom"],
                )
                vid = self.ui.field(
                    box, "VLAN ID", x["vid"] if int(x["vid"]) > 0 else ""
                )
                priority = self.ui.field(box, "Priority", max(0, int(x["priority"])))

            def update(on):
                args = (
                    (profile.get() == "Bridge", vid.get(), priority.get())
                    if key == "iptv"
                    else ()
                )
                p = mg.service_config(key, x, d, on, [v.get() for v in ports], *args)
                self.apply(
                    (
                        "Assign " + choice.get() + " to " + p["ports"]
                        if on
                        else "Disable " + choice.get()
                    )
                    + ". The port may lose LAN access.",
                    read,
                    mg.SET_PS,
                    p,
                    lambda y: mg.service_matches(y, p),
                )

            self.submit(box, "Apply assignment", lambda: update(True))
            if int(x["enable"]):
                self.submit(box, "Release ports", lambda: update(False))

        choice.trace_add("write", render)
        render()

    def cloud(self):
        f = self.card("Xiaomi firmware updates")
        self.ui.label(
            f, "Installed   " + self.data[STATUS]["hardware"]["version"], 11, BLUE, True
        )
        self.ui.label(
            f,
            "Checking asks the router to contact Xiaomi over the internet. No automatic check runs at sign-in. Back up settings and use a wired connection before installing.",
            10,
            GRAY,
            wraplength=520,
        )
        box = self.ui.panel(f)

        def show(offer):
            self.ui.clear(box)
            if not offer:
                self.ui.label(box, "Xiaomi reports no newer release.", 11, BLUE)
                return
            version, size = offer
            self.ui.label(
                box,
                "Available   "
                + version
                + (f"   •   {size / 1048576:.1f} MiB" if size else ""),
                12,
                BLUE,
                True,
            )
            progress = self.ui.label(box, "Ready to download", 10, GRAY)
            events = queue.Queue()
            cancel = threading.Event()

            def monitor():
                if not stop.winfo_exists():
                    return
                while not events.empty():
                    text, allowed = events.get()
                    progress.config(text=text)
                    stop.config(
                        state="normal"
                        if allowed and not cancel.is_set()
                        else "disabled"
                    )
                if self.busy:
                    self.after(150, monitor)
                elif stop.winfo_exists():
                    stop.config(state="disabled")

            def install():
                if self.busy:
                    return
                phrase = "INSTALL " + version
                if (
                    self.ui.simpledialog.askstring(
                        "Confirm online update",
                        f"Update {self.last} to {version}? The router will restart. New firmware may disable configuration writes in this app. Keep power connected.\n\nType {phrase} to proceed.",
                    )
                    != phrase
                ):
                    return
                cancel.clear()

                def job():
                    mg.start_update(self.r, offer)
                    try:
                        return mg.poll_update(
                            self.r,
                            cancel,
                            lambda text, allowed: events.put((text, allowed)),
                        )
                    except Exception as e:
                        events.put(
                            ("Update status unconfirmed. Keep power connected.", False)
                        )
                        raise RuntimeError(
                            (
                                str(e)
                                if isinstance(e, RuntimeError)
                                else "Status unavailable."
                            )
                            + " Check the router before retrying. Do not interrupt power."
                        ) from None

                def done(result):
                    if result == "cancelled":
                        progress.config(text="Download cancellation accepted.")
                        return
                    self.pending = (self.last, version)
                    self.ui.messagebox.showinfo(
                        "Update accepted",
                        "Keep power connected until the router restarts. Sign in again to compare versions.",
                    )
                    self.login()

                self.run(job, done, "Monitoring the router update…")
                monitor()

            def request_cancel():
                cancel.set()
                stop.config(state="disabled")
                progress.config(text="Cancellation requested…")

            self.ui.button(self.ui.panel(box), "Download and install", install)
            stop = self.ui.button(
                self.ui.panel(box), "Cancel download", request_cancel, False
            )
            stop.config(state="disabled")

        def check():
            if self.busy:
                return
            self.ui.clear(box)
            self.run(
                lambda: mg.offer(self.r),
                show,
                "Checking with Xiaomi through the router…",
            )

        self.ui.button(self.ui.panel(f), "Check for updates", check)

    def access(self):
        x = self.data[mg.FILTER]
        model = int(x["model"])
        enabled = int(x["enable"])
        items = x.get("macfilter") or []
        f = self.card("Wi-Fi device filter   /   " + ("On" if enabled else "Off"))
        mode = self.ui.field(
            f,
            "List type",
            ["Block listed", "Allow only listed"][model],
            ["Block listed", "Allow only listed"],
        )
        self.ui.label(
            f,
            "Allow-only mode can disconnect you. Include your own device first. Change the active list while filtering is off.",
            10,
            GRAY,
            wraplength=520,
        )

        def toggle():
            target = int(mode.get() == "Allow only listed") if not enabled else model
            if target and not enabled:
                require(
                    target == model and items,
                    "Select the allow list and add your device first.",
                )
            self.apply(
                ("Disable Wi-Fi filtering" if enabled else "Enable " + mode.get()),
                mg.FILTER,
                NET + "set_wifi_macfilter",
                dict(model=target, enable=1 - enabled),
                lambda y: int(y["enable"]) == 1 - enabled and int(y["model"]) == target,
                True,
            )

        self.submit(f, "Disable filter" if enabled else "Enable filter", toggle)
        if not enabled:

            def select_mode():
                m = int(mode.get() == "Allow only listed")
                self.apply(
                    "Select " + mode.get() + " with filtering off",
                    mg.FILTER,
                    NET + "set_wifi_macfilter",
                    dict(model=m, enable=0),
                    lambda y: int(y["model"]) == m and int(y["enable"]) == 0,
                    True,
                )

            self.submit(f, "Select list", select_mode)
        tree = self.table(
            ("Device", "MAC"), [(i.get("name", ""), i["mac"]) for i in items]
        )
        f = self.card("Edit " + ("allow list" if model else "block list"))
        addr = self.ui.field(f, "Device MAC")
        name = self.ui.field(f, "Device name")

        def edit(remove):
            if remove:
                require(tree.selection(), "Select a row.")
                a = mg.mac(tree.item(tree.selection()[0], "values")[1])
            else:
                a = mg.mac(addr.get())
                require(
                    name.get().strip()
                    and name.get().isprintable()
                    and len(name.get()) <= 100,
                    "Enter a short device name.",
                )
            require(
                not (
                    a == getattr(self.r, "client_mac", "")
                    and enabled
                    and bool(model) == remove
                ),
                "This change would exclude your own device.",
            )
            p = dict(model=model, mac=a, option=int(remove))
            if not remove:
                p["name"] = name.get()
            self.apply(
                ("Remove " if remove else "Add ") + a + " in the current filter",
                mg.FILTER,
                NET + ("edit_device" if remove else "manually_add"),
                p,
                lambda y: (
                    any(i["mac"].upper() == a for i in (y.get("macfilter") or []))
                    != remove
                ),
                True,
            )

        self.submit(f, "Add device", lambda: edit(False))
        self.submit(f, "Remove selected", lambda: edit(True))
        web = self.data[mg.WEB]
        active = int(web["open"])
        f = self.card("Router management access")
        self.ui.label(
            f,
            "Only listed devices" if active else "All local devices can reach sign-in",
            10,
            GRAY,
        )
        self.ui.button(
            self.ui.panel(f),
            "Allow LAN sign-in" if active else "Restrict to listed devices",
            lambda: self.apply(
                "Change management access. This may prevent sign-in from other devices.",
                mg.WEB,
                adv.MI + "web_access_opt",
                dict(open=1 - active),
                lambda y: int(y["open"]) == 1 - active,
            ),
            False,
        )
        if active:
            self.ui.label(
                f,
                "Allowed    " + ", ".join(web.get("list", [])),
                10,
                GRAY,
                wraplength=520,
            )
            client = self.ui.field(f, "Client MAC")

            def modify(remove):
                value = mg.mac(client.get())
                require(
                    not remove or value != getattr(self.r, "client_mac", ""),
                    "Keep the computer running MyXiaomiRouter authorized.",
                )
                self.apply(
                    ("Revoke " if remove else "Allow ") + value,
                    mg.WEB,
                    adv.MI + "web_access_opt",
                    dict(open=1, opt=int(remove), mac=value),
                    lambda y: (value in [i.upper() for i in y["list"]]) != remove,
                )

            self.submit(f, "Allow client", lambda: modify(False))
            self.submit(f, "Revoke client", lambda: modify(True))

    def system(self):
        connections.history(self)
        f = self.card("Router clock")
        d = self.data[mg.TIME]
        self.ui.label(
            f, str(mg.router_time(d)) + "    " + mg.current_zone(d["time"]), 11, BLUE
        )
        value = self.ui.field(f, "Local date and time", str(mg.router_time(d)))

        def clock():
            dt = mg.datetime.strptime(value.get(), "%Y-%m-%d %H:%M:%S")
            self.apply(
                "Set router clock to " + str(dt),
                mg.TIME,
                adv.MI + "set_sys_time",
                dict(time=str(dt)),
                lambda y: abs((mg.router_time(y) - dt).total_seconds()) < 60,
            )

        self.submit(f, "Set clock", clock)

        def getzones(f=f):
            def show(opts):
                if not opts:
                    self.ui.messagebox.showinfo("Time zones", "No time zones returned.")
                    return
                active = str(d["time"].get("index", ""))
                current = next((k for k, (i, _) in opts.items() if i == active), "")
                choice = self.ui.field(f, "Time zone", current, opts)
                self.ui.label(
                    f, "Offsets are from the router’s list. Seasonal rules may change the local time.",
                    10, GRAY, wraplength=520,
                )

                def tz():
                    require(choice.get() in opts, "Choose a time zone.")
                    idx, zone = opts[choice.get()]
                    if idx == active:
                        self.ui.messagebox.showinfo("Time zone", "This time zone is already selected.")
                        return
                    self.apply(
                        "Change time zone to " + choice.get(),
                        mg.TIME,
                        adv.MI + "set_sys_time",
                        dict(timezone=zone, index=idx),
                        lambda y: str(y["time"]["index"]) == idx,
                    )

                self.submit(f, "Save time zone", tz)
                trigger.config(state="disabled")

            self.run(
                lambda: mg.zones(
                    self.r.request(self.r.prefix + "/web/setting/upgrade", html=True)
                ),
                show,
            )

        trigger = self.ui.button(self.ui.panel(f), "Load time zones", getzones, False)
        f = self.card("Indicators and diagnostics")
        if mg.LED in self.data:
            new = 1 - self.data[mg.LED]
            self.ui.button(
                self.ui.panel(f),
                ("Enable" if new else "Disable") + " status LED",
                lambda: self.apply(
                    "Change status indicator",
                    mg.LED,
                    adv.MI + "led",
                    dict(on=new),
                    lambda y: y == new,
                ),
                False,
            )

        def logs():
            if self.busy:
                return
            path = self.ui.filedialog.asksaveasfilename(
                title="Save private router logs",
                initialfile="RN02-logs.tar.gz",
                defaultextension=".gz",
            )
            if path:
                self.run(
                    lambda: mg.system_log(self.r, path),
                    lambda _: self.ui.messagebox.showinfo(
                        "System log", "Saved locally. Keep this file private."
                    ),
                )

        self.ui.label(f, "Raw logs may contain passwords and private network data.", 10, GRAY)
        self.ui.button(self.ui.panel(f), "Save system log", logs, False)
        f = self.card("Administrator password")
        old = self.ui.field(f, "Current password", secret=True)
        newpw = self.ui.field(f, "New password", secret=True)
        again = self.ui.field(f, "Confirm password", secret=True)

        def update():
            a, b = old.get(), newpw.get()
            require(
                a
                and a != b
                and b == again.get()
                and 8 <= len(b.encode()) <= 63
                and b.isprintable(),
                "Enter the current password and match a different new password of 8–63 bytes.",
            )
            if self.busy or not self.ui.messagebox.askokcancel(
                "Change administrator password",
                "Replace the router administrator password and remove the saved login?",
                default="cancel",
            ):
                return
            for var in (old, newpw, again):
                var.set("")

            def complete(_):
                self.ui.messagebox.showinfo(
                    "Verified", "The new password worked. Sign in again."
                )
                self.login()

            self.run(
                lambda: mg.change_password(self.r, a, b),
                complete,
                "Updating administrator credentials…",
            )

        self.submit(f, "Change password", update)
        f = self.card("Power and recovery")

        def power(action):
            if self.busy:
                return
            warning = {
                "Restart": "Network access will stop temporarily.",
                "Shut down": "Physical access may be required to turn the router back on.",
                "Factory reset": "This erases your network configuration and administrator settings. Back up first.",
            }[action]
            if (
                self.ui.simpledialog.askstring(
                    action,
                    warning
                    + "\nType "
                    + action.upper()
                    + " to confirm on "
                    + self.last,
                )
                != action.upper()
            ):
                return

            def done(_):
                if action == "Factory reset" and sys.platform == "win32":
                    vault(self.last, "")
                self.login()

            self.run(lambda: mg.power(self.r, action), done, "Sending router request…")

        for action in ["Restart", "Shut down", "Factory reset"]:
            self.ui.button(
                self.ui.panel(f), action, lambda action=action: power(action), False
            )

    def maintenance(self):
        f = self.card("Scheduled restarts")
        self.ui.label(
            f,
            "Schedules use router local time. Restarting interrupts all connections.",
            10,
            GRAY,
            wraplength=530,
        )
        box = self.ui.panel(f)

        def show(result):
            self.ui.clear(box)
            entries = {int(v["id"]): v["launch"]["timer"] for v in result["scene_list"]}
            names = {"New schedule": None}
            names.update({f"{i}    {v['time']}": i for i, v in entries.items()})
            pick = self.ui.field(box, "Schedule", "New schedule", names)
            clock = self.ui.field(box, "Time (HH:MM)", "04:00")
            enabled = self.ui.field(box, "Status", "Enabled", ["Enabled", "Disabled"])
            frequency = self.ui.field(box, "Repeat", "Weekly", ["Weekly", "Once"])
            self.ui.label(
                box,
                "Once runs at the next occurrence of the selected router time.",
                10,
                GRAY,
                wraplength=500,
            )
            row = self.ui.panel(box)
            days = []
            for day in ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]:
                flag = self.ui.tk.BooleanVar(value=True)
                self.ui.ttk.Checkbutton(row, text=day, variable=flag).pack(side="left")
                days.append(flag)

            def frequency_changed(*_):
                for child in row.winfo_children():
                    child.configure(
                        state="disabled" if frequency.get() == "Once" else "normal"
                    )

            frequency.trace_add("write", frequency_changed)

            def fill(*_):
                x = entries.get(
                    names[pick.get()],
                    dict(time="04:00:00", enabled=True, repeat="0,1,2,3,4,5,6"),
                )
                frequency.set(
                    "Once"
                    if x.get("utc_time") or x.get("repeat") in ("", mg.ONCE)
                    else "Weekly"
                )
                clock.set(x["time"][:5])
                enabled.set("Enabled" if x["enabled"] else "Disabled")
                for i, var in enumerate(days):
                    var.set(str(i) in x["repeat"].split(","))

            pick.trace_add("write", fill)

            def update(remove):
                ident = names[pick.get()]
                require(not remove or ident, "Select a schedule.")
                command = (
                    "scene_delete"
                    if remove
                    else "scene_update"
                    if ident
                    else "scene_setting"
                )
                if not ident:
                    ident = next(
                        (i for i in range(30010, 30020) if i not in entries), None
                    )
                require(ident, "All ten restart slots are occupied.")
                selected = [i for i, d in enumerate(days) if d.get()]
                once = frequency.get() == "Once"
                p = mg.scene_payload(
                    ident,
                    command,
                    clock.get(),
                    selected,
                    enabled.get() == "Enabled",
                    1 if once else None,
                )
                if once:
                    import time

                    when = clock.get()
                    active = enabled.get() == "Enabled"

                    def job():
                        now = mg.router_time(self.r.api(mg.TIME))
                        ms = mg.next_restart(when, now, time.time())
                        payload = mg.scene_payload(ident, command, when, [], active, ms)

                        def verified(reply):
                            item = next(
                                (
                                    v["launch"]["timer"]
                                    for v in reply["scene_list"]
                                    if int(v["id"]) == ident
                                ),
                                None,
                            )
                            return (
                                item is None
                                if remove
                                else item
                                and int(item.get("utc_time", 0)) == ms
                                and bool(item["enabled"]) == active
                            )

                        save(self.r, mg.SCENES, mg.SMART, payload, verified)

                    if not self.busy and self.ui.messagebox.askokcancel(
                        "One-time restart",
                        (
                            "Remove this scheduled restart?"
                            if remove
                            else "Save a "
                            + ("one-time" if active else "disabled")
                            + " restart at "
                            + when
                            + " router time?"
                        ),
                        default="cancel",
                    ):
                        self.run(
                            job,
                            lambda _: self.run(lambda: mg.schedules(self.r), show),
                            "Saving one-time restart…",
                        )
                    return
                timer = json.loads(p["payload"])["launch"]["timer"]

                def check(reply):
                    x = next(
                        (
                            i["launch"]["timer"]
                            for i in reply["scene_list"]
                            if int(i["id"]) == ident
                        ),
                        None,
                    )
                    return (
                        x is None
                        if remove
                        else x
                        and all(x[k] == timer[k] for k in ("time", "repeat", "enabled"))
                    )

                self.apply(
                    ("Remove" if remove else "Save")
                    + " restart schedule "
                    + str(ident),
                    mg.SCENES,
                    mg.SMART,
                    p,
                    check,
                )

            self.submit(box, "Save schedule", lambda: update(False))
            self.submit(box, "Delete schedule", lambda: update(True))

        self.ui.button(
            self.ui.panel(f),
            "Load restart schedules",
            lambda: self.run(lambda: mg.schedules(self.r), show),
            False,
        )
        f = self.card("Mesh pairing")
        self.ui.label(
            f,
            "Place your compatible Xiaomi node near the router in pairing mode. Only pair devices you own.",
            10,
            GRAY,
            wraplength=510,
        )
        row = self.ui.panel(f)

        def found(reply):
            self.ui.clear(row)
            choices = {x["mac"] + "    " + x["ssid"]: x["mac"] for x in reply["list"]}
            if not choices:
                self.ui.label(row, "No available mesh nodes.", 10, GRAY)
                return
            chosen = self.ui.field(row, "Node", "", choices)

            def pair():
                addr = choices[chosen.get()]
                if self.busy or not self.ui.messagebox.askokcancel(
                    "Pair mesh node",
                    "Share the network configuration with " + addr + "?",
                    default="cancel",
                ):
                    return
                self.run(
                    lambda: mg.join_mesh(self.r, addr),
                    lambda _: self.ui.messagebox.showinfo(
                        "Mesh", "The router confirmed pairing."
                    ),
                    "Pairing the mesh node…",
                )

            self.submit(row, "Pair selected node", pair)

        self.ui.button(
            self.ui.panel(f),
            "Find pairable nodes",
            lambda: self.run(
                lambda: self.r.api(NET + "scan_mesh_node"),
                found,
                "Looking for mesh nodes…",
            ),
            False,
        )
        lan = self.data[DHCP]["info"]["lanIp"][0]
        f = self.card("LAN address")
        host = self.ui.field(f, "Router address", lan["ip"])
        mask = self.ui.field(
            f, "Subnet mask", lan["mask"], ["255.255.255.0", "255.255.0.0"]
        )

        def change():
            ip, m = host.get(), mask.get()
            if self.busy or not self.ui.messagebox.askokcancel(
                "Change LAN address",
                "Change the gateway to "
                + ip
                + "? The router may restart. DHCP, forwarding, DMZ and reservations may require reconfiguration.",
                default="cancel",
            ):
                return

            def done(addr):
                self.last = addr
                self.login()
                self.ui.messagebox.showinfo(
                    "LAN settings",
                    "Request accepted. Reconnect at "
                    + addr
                    + " after restart and check DHCP.",
                )

            self.run(lambda: mg.set_lan(self.r, ip, m), done)

        self.submit(f, "Change LAN address", change)

    def radios(self):
        d = self.data[WIFI]
        groups = []
        for i, x in enumerate(d["info"][:2]):
            f = self.card(["2.4 GHz", "5 GHz"][i])
            allowed = {"Automatic": "0"}
            for c in x.get("available_channels", []):
                n = str(c.get("c", c.get("channel", "")) if isinstance(c, dict) else c)
                if n.isdigit() and int(n) > 0:
                    allowed[n] = n
            current = str(x["channel"])
            if current not in ("auto", "0"):
                allowed[current] = current
            widths = {"Automatic": "0"}
            for n in [*x.get("channelInfo", {}).get("bandList", []), x["bandwidth"]]:
                if str(n).isdigit() and int(n) > 0:
                    widths[str(n) + " MHz"] = str(n)
            state = self.ui.field(
                f, "Radio", "On" if int(x["status"]) else "Off", ["On", "Off"]
            )
            channel = self.ui.field(
                f, "Channel", inverse(allowed, current) or "Automatic", allowed
            )
            width = self.ui.field(
                f,
                "Channel width",
                inverse(widths, str(x["bandwidth"])) or "Automatic",
                widths,
            )
            groups.append((state, channel, width, allowed, widths))
        self.ui.label(
            f,
            "Apply radio changes from a wired connection. Existing network names and Wi-Fi keys will be reused.",
            10,
            GRAY,
            wraplength=530,
        )

        def submit():
            values = [
                (int(state.get() == "On"), ch[c.get()], bw[w.get()])
                for state, c, w, ch, bw in groups
            ]
            require(any(v[0] for v in values), "Keep at least one radio enabled.")
            if self.busy or not self.ui.messagebox.askokcancel(
                "Apply radio settings",
                "Apply channel and radio settings? Wireless devices may disconnect.",
                default="cancel",
            ):
                return

            def job():
                fresh = self.r.api(WIFI)
                forms = []
                for x, (on, ch, bw) in zip(fresh["info"], values):
                    require(
                        x.get("password") and set(x["password"]) != {"*"},
                        "Wi-Fi credentials unavailable. Use Wireless first.",
                    )
                    mg.check_channel(x, ch, bw)
                    x.update(status=on, channel=ch, bandwidth=bw)
                    forms.append(
                        [
                            html.unescape(x["ssid"]),
                            x["password"],
                            inverse(SEC, x["encryption"]),
                            "Yes" if int(x["hidden"]) else "No",
                            inverse(POWER, x["txpwr"]),
                        ]
                    )
                p = wifi_payload(fresh, forms)

                def verify(reply):
                    return wifi_matches(reply, p) and all(
                        int(x["status"]) == on
                        and str(x["channel"]).replace("auto", "0") == ch
                        and str(x["bandwidth"]).lower().replace("auto", "0") == bw
                        for x, (on, ch, bw) in zip(reply["info"], values)
                    )

                save(self.r, WIFI, NET + "set_all_wifi", p, verify)

            self.run(job, lambda _: self.refresh(), "Applying radio settings…")

        self.submit(f, "Save radios", submit)
        f = self.card("Wireless compatibility")
        second = d["info"][1]
        radar = int(
            str(second["bandwidth"]) == "0"
            or 52 <= int(str(second["channel"]).replace("auto", "0")) <= 64
        )
        for key, name, maximum in [
            ("ax", "Wi-Fi 6 features", 1),
            ("txbf", "MU-MIMO", 3),
        ]:
            if key not in d["info"][0]:
                continue
            value = 0 if int(d["info"][0][key]) else maximum
            title = ("Enable " if value else "Disable ") + name
            self.ui.button(
                self.ui.panel(f),
                title,
                lambda k=key, v=value, t=title: self.apply(
                    t,
                    WIFI,
                    NET + "set_wifi_" + k,
                    {k: v, "isDFS": radar},
                    lambda y: int(y["info"][0][k]) == v,
                ),
                False,
            )

    def management_options(self):
        f = self.card("HTTPS management")
        if mg.FORCE in self.data:
            new = 1 - int(self.data[mg.FORCE]["on"])
            self.ui.label(
                f, "Require HTTPS   /   " + ("Off" if new else "On"), 11, BLUE, True
            )
            if not self.r.https:
                self.ui.label(
                    f,
                    "Disconnect, review the router certificate and sign in with HTTPS to change enforcement.",
                    10,
                    GRAY,
                    wraplength=500,
                )
            else:

                def update():
                    if self.busy or not self.ui.messagebox.askokcancel(
                        "Management protocol",
                        "Require HTTPS and redirect HTTP sign-ins?"
                        if new
                        else "Allow HTTP sign-in again? HTTP is unencrypted.",
                        default="cancel",
                    ):
                        return

                    def done(ok):
                        self.ui.messagebox.showinfo(
                            "HTTPS",
                            "Verified on the router."
                            if ok
                            else "Request accepted. Sign in again over HTTPS to verify the mode.",
                        )
                        self.login()

                    self.run(
                        lambda: mg.set_https(self.r, new),
                        done,
                        "Changing HTTPS enforcement…",
                    )

                self.ui.button(
                    self.ui.panel(f), "Require HTTPS" if new else "Allow HTTP", update
                )
        else:
            self.ui.label(f, "The router did not report an HTTPS setting.", 10, GRAY)
        f = self.card("NFC tap to join")
        current = self.data.get(mg.NFC)
        if current is None:
            self.ui.label(
                f,
                "NFC is unavailable on this device or firmware. The router did not expose a usable NFC switch.",
                10,
                GRAY,
                wraplength=500,
            )
        else:
            value = 1 - current
            self.ui.label(f, "Enabled" if current else "Disabled", 11, BLUE)
            self.ui.button(
                self.ui.panel(f),
                "Enable NFC" if value else "Disable NFC",
                lambda: self.apply(
                    "Enable tap-to-join for compatible devices"
                    if value
                    else "Disable NFC network sharing",
                    mg.NFC,
                    NET + "set_nfc_status",
                    dict(nfc_enable=value),
                    lambda y: y == value,
                ),
            )
        f = self.card("Wireless region")
        if mg.COUNTRIES in self.data:
            x = self.data[mg.COUNTRIES]
            choices = mg.region_options(x)
            if not x.get("editable") or not choices:
                active = x.get("current") or "Unknown"
                self.ui.label(
                    f,
                    "Current region    " + (inverse(choices, active) or active),
                    11,
                    INK,
                    True,
                )
                self.ui.label(
                    f,
                    "Read-only. The router’s Wi-Fi page does not expose an active region selector. A listed country may still be rejected (1606).",
                    10,
                    GRAY,
                    wraplength=520,
                )
            else:
                self.ui.label(
                    f,
                    "Choose the country where the router operates. A change may restart the router and change its available channels.",
                    10,
                    GRAY,
                    wraplength=520,
                )
                country = self.ui.field(
                    f, "Region", inverse(choices, x["current"]) or x["current"], choices
                )

                def change():
                    code = choices[country.get()]
                    require(code != x["current"], "This region is already active.")
                    if self.busy or not self.ui.messagebox.askokcancel(
                        "Change region",
                        "Set the wireless region to "
                        + country.get()
                        + "? Service may be interrupted.",
                        default="cancel",
                    ):
                        return

                    def done(_):
                        self.pending_region = (self.last, code)
                        self.ui.messagebox.showinfo(
                            "Region requested",
                            "Reconnect after restart to verify the selected region.",
                        )
                        self.login()

                    self.run(lambda: mg.set_region(self.r, code), done)

                self.submit(f, "Apply region", change)
        else:
            self.ui.label(f, "No region list returned.", 10, GRAY)
        f = self.card("Xiaomi diagnostics")
        self.ui.label(
            f,
            "Router logs can include network addresses, client identifiers and configuration details. Use System to save a local copy for inspection.",
            10,
            GRAY,
            wraplength=520,
        )

        def upload():
            if self.busy or not self.ui.messagebox.askokcancel(
                "Send diagnostics to Xiaomi?",
                f"Ask {self.last} to upload router logs to Xiaomi support? Logs may include device identifiers and private network information. This transfer cannot be undone.",
                default="cancel",
            ):
                return
            self.run(
                lambda: mg.upload_diagnostics(self.r),
                lambda _: self.ui.messagebox.showinfo(
                    "Diagnostics", "The router reported a successful upload to Xiaomi."
                ),
                "Uploading logs through the router…",
            )

        self.ui.button(self.ui.panel(f), "Send logs to Xiaomi", upload, False)

    def mac_options(self, secondary, w):
        wan = "WAN2" if secondary else "WAN1"
        path = mg.WAN2 if secondary else WAN
        f = self.card(wan + " MAC address")
        self.ui.label(f, "Current    " + w.get("mac", "Unknown"), 11, BLUE)
        self.ui.label(
            f,
            "Use the address registered with your ISP. Changing it renews the WAN connection.",
            10,
            GRAY,
            wraplength=490,
        )
        address = self.ui.field(f, "New MAC address")

        def change(value):
            p = mg.clone_payload(self.data, wan, value)
            self.apply(
                "Set " + wan + " MAC address to " + p["mac"],
                path,
                NET + "mac_clone",
                p,
                lambda y: y["info"]["mac"].upper() == p["mac"],
                True,
            )

        self.submit(f, "Apply address", lambda: change(address.get()))
        row = self.ui.panel(f)
        if getattr(self.r, "client_mac", None):
            self.ui.button(
                row,
                "Use app host MAC",
                lambda: address.set(self.r.client_mac),
                False,
                "left",
            )
        default = self.data.get(mg.DEFAULT_MACS, {}).get(wan)
        if default:
            self.ui.button(row, "Restore factory MAC", lambda: change(default), False)


if __name__ == "__main__":
    if sys.argv[1:] == ["--credential-self-test"]:
        try:
            transport.credential_self_test()
        except Exception:
            sys.exit(1)
        sys.exit(0)
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    import windows_updates

    window = App()
    windows_updates.attach(window, "MyXiaomiRouter.exe")
    window.mainloop()
