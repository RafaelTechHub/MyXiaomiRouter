"""Shared Windows appearance without recreating active forms or network jobs."""

import tkinter as tk
from tkinter import ttk
import profiles

BG = "#0b1628"
CARD = "#16263e"
INK = "#e5efff"
PALE = "#233f62"
MUTED = "#b3c9e7"
BACK = {
    "white": CARD,
    "#ffffff": CARD,
    "#f1f6fe": BG,
    "#eff5ff": BG,
    "#e0ecff": PALE,
    "#edf4ff": PALE,
    "#e5efff": PALE,
}
FORE = {
    "#10274d": INK,
    "#12396d": INK,
    "#103971": INK,
    "#185bc4": "#89beff",
    "#116ec7": "#89beff",
    "#476183": MUTED,
    "#107959": "#69e6b3",
    "#bb4628": "#ffa08a",
    "#a03616": "#ffa08a",
}


def install(root):
    path = profiles.location().with_name("appearance.txt")
    try:
        root.dark = path.read_text(encoding="ascii").strip() == "dark"
    except (OSError, UnicodeError):
        root.dark = False
    style = ttk.Style(root)
    style.theme_use("clam")

    def paint(widget):
        if not isinstance(
            widget,
            (tk.Frame, tk.Toplevel, tk.Tk, tk.Button, tk.Label, tk.Listbox, tk.Canvas),
        ):
            return
        if (
            isinstance(widget, tk.Canvas)
            and not getattr(widget, "traffic_plot", False)
            and widget.cget("background") not in ("#f1f6fe", BG)
        ):
            return
        original = getattr(widget, "_mxr_base", {})
        for key, palette in (("background", BACK), ("foreground", FORE)):
            if key not in widget.keys():
                continue
            value = str(widget.cget(key))
            if root.dark and value.lower() in palette:
                original[key] = value
                widget.configure(**{key: palette[value.lower()]})
            elif not root.dark and key in original:
                widget.configure(**{key: original.pop(key)})
        widget._mxr_base = original

    def refresh(widget):
        paint(widget)
        if getattr(widget, "traffic_plot", False):
            widget.event_generate(
                "<Configure>", width=widget.winfo_width(), height=widget.winfo_height()
            )
        for child in widget.winfo_children():
            refresh(child)

    def apply():
        bg, card, ink, head = (
            (BG, CARD, INK, PALE)
            if root.dark
            else ("#f1f6fe", "white", "#10274d", "#e5efff")
        )
        style.configure(".", background=card, foreground=ink, fieldbackground=card)
        style.configure(
            "Treeview", fieldbackground=card, background=card, foreground=ink
        )
        style.configure("Treeview.Heading", background=head, foreground=ink,
                        bordercolor=head, lightcolor=head, darkcolor=head)
        style.map(
            "Treeview",
            background=[("selected", "#185bc4")],
            foreground=[("selected", "white")],
        )
        edge = "#466080" if root.dark else "#b6c9e0"
        focus = "#86bcff" if root.dark else "#185bc4"
        for control in ("TEntry", "TCombobox"):
            style.configure(
                control,
                foreground=ink,
                fieldbackground=card,
                insertcolor=ink,
                arrowcolor=ink, bordercolor=edge, lightcolor=card, darkcolor=card,
            )
            style.map(
                control,
                bordercolor=[("focus", focus), ("active", focus)],
                fieldbackground=[("readonly", head)],
                foreground=[("readonly", ink)],
            )
        style.configure("TRadiobutton", background=card, foreground=ink, padding=(4, 6),
                        indicatorbackground=card, indicatorforeground=focus, bordercolor=edge)
        style.map("TRadiobutton", indicatorbackground=[("selected", head), ("active", head)])
        style.configure("TCheckbutton", background=card, foreground=ink,
                        indicatorbackground=card, indicatorforeground=ink,
                        bordercolor=edge, lightcolor=card, darkcolor=card)
        style.map("TCheckbutton", indicatorbackground=[("selected", head), ("active", head)])
        for control in ("TButton", "TCheckbutton", "TRadiobutton", "Treeview.Heading"):
            style.map(
                control, background=[("active", head)], foreground=[("active", ink)]
            )
        root.option_add("*TCombobox*Listbox.background", card)
        root.option_add("*TCombobox*Listbox.foreground", ink)
        refresh(root)
        root.configure(bg=bg)

    def toggle():
        root.dark = not root.dark
        apply()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("dark" if root.dark else "light", encoding="ascii")
        except OSError:
            pass

    root.toggle_theme = toggle
    root.bind_all("<Map>", lambda event: paint(event.widget), add="+")
    apply()
