"""Windows navigation and status panels, using the same page callbacks as the LAN client."""
import tkinter as tk
from tkinter import ttk

OCEAN = "#167cda"
DEEP = "#1065bf"
SKY = "#e5f2ff"
ACCENT = "#116ec7"


# Windows' built-in fluent glyph font. Text fallback on other desktop systems.
GLYPHS = {
    "Overview": "\ue80f", "Devices": "\ue772", "Internet": "\ue774",
    "WAN settings": "\ue839", "WAN2 settings": "\ue968", "Multi-WAN": "\ue8ab",
    "Adaptive balancing": "\ue9d9", "Failover test": "\ue8fb", "DNS benchmark": "\ue916",
    "Dynamic DNS": "\ue753", "Wireless": "\ue701", "Wi-Fi features": "\ue713",
    "Wi-Fi radios": "\uec37", "Ethernet ports": "\ue839", "DHCP": "\ue8fd",
    "Reservations": "\ue718", "Services": "\ue74c", "Access control": "\ue72e",
    "VPN": "\ue705", "QoS": "\ue9d2", "Port forwarding": "\ue72a", "DMZ": "\ue7ba",
    "Management": "\ue713", "System": "\ue770", "Maintenance": "\ue90f",
    "Firmware": "\ue896", "Cloud updates": "\ue753",
    "Refresh": "\ue72c", "Theme": "\ue708", "Light / dark": "\ue708",
    "Switch router": "\ue8ab", "Show": "\ue7b3", "Hide": "\ued1a",
    "Save profile": "\ue74e", "Remove": "\ue74d", "Review certificate": "\ueb95",
}


def icon_action(button, name, hint=None):
    if name not in GLYPHS or button.tk.call("tk", "windowingsystem") != "win32":
        return button
    button.configure(text=GLYPHS[name], font=("Segoe MDL2 Assets", 14),
                     padx=12, pady=9, takefocus=True)
    button.description = hint or name
    pending = popup = None

    def hide(event=None):
        nonlocal pending, popup
        if pending:
            button.after_cancel(pending)
            pending = None
        if popup:
            popup.destroy()
            popup = None

    def show():
        nonlocal popup, pending
        pending = None
        popup = tk.Toplevel(button)
        popup.overrideredirect(True)
        tk.Label(popup, text=button.description, bg="#102d51", fg="white",
                 padx=10, pady=5, font=("Segoe UI", 10)).pack()
        popup.update_idletasks()
        x = min(button.winfo_rootx(), button.winfo_screenwidth()-popup.winfo_reqwidth()-6)
        popup.geometry(f"+{max(0,x)}+{button.winfo_rooty()+button.winfo_height()+3}")

    def enter(event):
        nonlocal pending
        hide()
        pending = button.after(280, show)

    for event in ("<Enter>", "<FocusIn>"):
        button.bind(event, enter, add="+")
    for event in ("<Leave>", "<ButtonPress>", "<FocusOut>", "<Destroy>", "<Unmap>"):
        button.bind(event, hide, add="+")
    return button


COFFEE_URL = "https://buymeacoffee.com/rafaeltechhub"


def open_coffee():
    import webbrowser
    from tkinter import messagebox

    try:
        if webbrowser.open_new_tab(COFFEE_URL):
            return
    except (OSError, webbrowser.Error):
        pass
    messagebox.showinfo("Buy Me a Coffee", "Open this page in your browser:\n" + COFFEE_URL)


def coffee(parent):
    return tk.Button(parent, text="☕  Buy me a coffee", command=open_coffee,
                     font=("Segoe UI", 10, "bold"), fg="#172032", bg="#ffdd00",
                     activebackground="#ffe85a", activeforeground="#172032",
                     cursor="hand2", relief="flat", bd=0, padx=10, pady=7)


def emblem(parent, background):
    c = tk.Canvas(parent, width=40, height=36, bg=background, highlightthickness=0)
    for r in (6, 11, 16):
        c.create_arc(20-r, 20-r, 20+r, 20+r, start=44, extent=92,
                     style="arc", outline="white", width=2)
    c.create_oval(18, 18, 22, 22, fill="white", outline="")
    c.create_rectangle(4, 25, 36, 32, outline="white", width=2)
    c.create_line(9, 28, 13, 28, fill="white", width=2)
    return c


def login_panel(root):
    # Keep login reachable on short screens and at high Windows scaling.
    view = tk.Canvas(root, bg=OCEAN, highlightthickness=0)
    bar = ttk.Scrollbar(root, command=view.yview)
    view.configure(yscrollcommand=bar.set)
    view.pack(fill="both", expand=True)
    box = tk.Frame(view, bg="white", padx=32, pady=18)
    item = view.create_window(0, 0, window=box, anchor="n")

    def position(event):
        width, height = view.winfo_width(), view.winfo_height()
        content = box.winfo_reqheight()+20
        view.itemconfigure(item, width=min(width-24, max(580, int(root.winfo_fpixels("1i")*6))))
        view.coords(item, width//2, max(10, (height-content)//2+10))
        view.configure(scrollregion=(0, 0, width, max(height, content)))
        if content > height and not bar.winfo_manager():
            bar.pack(before=view, side="right", fill="y")
        elif content <= height and bar.winfo_manager():
            bar.pack_forget()

    view.bind("<Configure>", position)
    box.bind("<Configure>", position)
    root.bind("<MouseWheel>", lambda e: view.yview_scroll(-int(e.delta/120), "units")
              if box.winfo_reqheight()+20 > view.winfo_height() else None)
    return box


def login_header(parent):
    strip = tk.Frame(parent, bg=OCEAN, padx=16, pady=9)
    strip.pack(fill="x", pady=(0, 8))
    emblem(strip, OCEAN).pack(side="left", padx=(0, 12))
    tk.Label(strip, text="MyXiaomiRouter", font=("Segoe UI", 19, "bold"),
             fg="white", bg=OCEAN).pack(side="left")


class Navigation:
    # Same six sections as the desktop capability table, with compact tab labels.
    names = ("Status", "Internet", "Wi-Fi", "Local network", "Security & QoS", "System")

    def __init__(self, root, model, version, writable):
        self.root = root
        self.groups = {}
        self.tabs = {}
        self.selected = None
        self.last = {}
        self.header = tk.Frame(root, bg=OCEAN)
        self.header.pack(fill="x")
        line = tk.Frame(self.header, bg=OCEAN, padx=22, pady=5)
        line.pack(fill="x")
        emblem(line, OCEAN).pack(side="left")
        tk.Label(line, text="MyXiaomiRouter", font=("Segoe UI", 15, "bold"),
                 fg="white", bg=OCEAN).pack(side="left", padx=(8, 18))
        profile = root.book.get(root.last, {}).get("name", "")
        switch = "Switch router"
        if profile:
            switch = (profile[:15]+"…" if len(profile)>16 else profile)+"  ·  Switch"
        for title, command in ((switch, root.login), ("Theme", self.toggle)):
            key = "Theme" if title == "Theme" else "Switch router"
            icon_action(self.control(line, title, command, OCEAN), key, title).pack(side="right", padx=3)
        info = f"{model}   ·   {version}    /    {root.last}"
        if not writable:
            info += "    /    Compatibility"
        tk.Label(line, text=info, bg=OCEAN, fg="#e4f3ff",
                 font=("Segoe UI", 10)).pack(side="left")
        self.nav = tk.Frame(self.header, bg=DEEP)
        self.nav.pack(fill="x")
        self.sub = tk.Frame(root, bg="white", padx=14, pady=5)
        self.sub.pack(fill="x")
        root.links = {}
        for index, (_, pages) in enumerate(root.sections):
            titles = [t for t in pages if t in root.available or
                      (root.balance and t == "Adaptive balancing")]
            if not titles:
                continue
            group = self.names[index]
            self.groups[group] = titles
            self.last[group] = titles[0]
            tab = self.control(self.nav, group, lambda g=group: root.show(self.last[g]), DEEP)
            tab.grid(row=0, column=len(self.tabs), sticky="nsew")
            self.nav.columnconfigure(len(self.tabs), weight=1, uniform="sections")
            self.tabs[group] = tab
            for title in titles:
                b = tk.Button(self.sub, text=title, command=lambda t=title: root.show(t),
                              relief="flat", bd=0, cursor="hand2", padx=9, pady=5,
                              font=("Segoe UI", 10), activebackground=SKY, activeforeground=ACCENT)
                root.links[title] = icon_action(b, title)
        self.sub.bind("<Configure>", self.layout)
        self.layout_width = None

    def toggle(self):
        self.root.toggle_theme()
        self.select(self.root.current)

    @staticmethod
    def control(parent, title, command, bg):
        return tk.Button(parent, text=title, command=command, bg=bg, fg="white",
                         activebackground="#09529f", activeforeground="white",
                         relief="flat", bd=0, cursor="hand2", padx=6, pady=8,
                         font=("Segoe UI", 10, "bold"))

    def select(self, title):
        group = next((g for g, pages in self.groups.items() if title in pages), None)
        if group is None:
            return
        if self.selected != group:
            for b in self.root.links.values():
                b.grid_forget()
            self.selected = group
            self.layout_width = None
        self.last[group] = title
        for key, tab in self.tabs.items():
            tab.configure(bg="#084e9c" if key == group else DEEP)
        for name in self.groups[group]:
            b = self.root.links[name]
            active = name == title
            if hasattr(b, "description"):
                b.configure(text=name if active else GLYPHS[name],
                            font=("Segoe UI", 10, "bold") if active else ("Segoe MDL2 Assets", 14))
            b.configure(bg=ACCENT if active else ("#16263e" if self.root.dark else "white"),
                        fg="white" if active else ("#e5efff" if self.root.dark else "#12396d"))
        self.layout_width = None
        self.layout()

    def layout(self, event=None):
        if not self.selected:
            return
        width = max(1, self.sub.winfo_width()-32)
        if width == self.layout_width:
            return
        self.layout_width = width
        buttons = [self.root.links[t] for t in self.groups[self.selected]]
        # Reflow at the actual font size, including Windows display scaling.
        count = len(buttons)
        for rows in range(1, count+1):
            cols = (count+rows-1)//rows
            needed = sum(max(b.winfo_reqwidth()+6 for b in buttons[i::cols])
                         for i in range(cols))
            if needed <= width:
                break
        for i, b in enumerate(buttons):
            b.grid(row=i//cols, column=i%cols, padx=3, pady=2, sticky="ew")


def wan_info(app, name, summary, info, current):
    card = app.card(name+" • Current connection")
    data = info.get("ipv6_info") if isinstance(info, dict) else None
    data = data if isinstance(data, dict) else {}

    def display(value):
        if isinstance(value, dict):
            return display(value.get("ip") or value.get("address"))
        if isinstance(value, list):
            return "\n".join(display(item) for item in value) or "—"
        return str(value or "—")

    def column(index, title, rows):
        block = tk.Frame(panel, bg="white")
        block.grid(row=0, column=index, sticky="nsew", padx=12)
        app.ui.label(block, title, 11, app.ui.INK, True)
        for label, value in rows:
            row = tk.Frame(block, bg="white")
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, width=14, anchor="w", bg="white",
                     font=("Segoe UI", 10), fg=app.ui.GRAY).pack(side="left", anchor="n")
            body = tk.Label(row, text=value, anchor="w", justify="left", wraplength=210,
                            bg="white", fg=app.ui.INK, font=("Segoe UI", 10))
            body.pack(fill="x", expand=True)
            body.bind("<Configure>", lambda e, w=body: w.configure(wraplength=max(80, e.width-4))
                      if abs(int(w.cget("wraplength"))-e.width+4)>2 else None)

    panel = tk.Frame(card, bg="white")
    panel.pack(fill="x", pady=6)
    panel.columnconfigure((0, 2), weight=1, uniform="protocol")
    ttk.Separator(panel, orient="vertical").grid(row=0, column=1, sticky="ns", padx=8)
    column(0, "IPv4", [("Type", current or "Not reported"), ("IPv4 address", summary["IPv4 address"]),
                        ("Subnet mask", summary["Subnet mask"]), ("Gateway", summary["Gateway"]),
                        ("DNS", summary["DNS"].replace(", ", "\n"))])
    column(2, "IPv6", [("Mode", summary["IPv6 mode"]), ("Status", summary["IPv6"]),
                        ("IPv6 address", display(data.get("ipv6") or data.get("ip6addr") or data.get("ip"))),
                        ("Gateway", display(data.get("gateway") or data.get("ip6gw") or data.get("gw"))),
                        ("DNS", display(data.get("dns")))])
