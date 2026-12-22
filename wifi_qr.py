"""Generate WIFI network QR codes locally on explicit request."""

import html
import re

import segno

import settings as s

SECURITY = {"WPA2 / WPA3 mixed or WPA2": "WPA", "WPA3 only": "SAE", "Open": "nopass"}
MODES = {
    "psk2": "WPA",
    "psk2+ccmp": "WPA",
    "ccmp": "SAE",
    "none": "nopass",
    "open": "nopass",
}


def payload(ssid, password, mode, hidden=False):
    if not ssid or not ssid.isprintable() or len(ssid.encode()) > 32:
        raise ValueError("Enter an existing network name of up to 32 bytes.")
    if mode not in SECURITY.values():
        raise ValueError("Unsupported Wi-Fi security.")

    def escape(value):
        return re.sub(r'([\\;,:"])', r"\\\1", value)

    result = f"WIFI:T:{mode};S:{escape(ssid)};"
    if mode != "nopass":
        if (
            not isinstance(password, str)
            or not password.isprintable()
            or not 8 <= len(password.encode()) <= 63
        ):
            raise ValueError("Enter an 8–63 byte Wi-Fi password.")
        result += f"P:{escape(password)};"
    return result + ("H:true;" if hidden else "") + ";"


def code(*args):
    return segno.make_qr(payload(*args), encoding="utf-8", error="m")


def network(x):
    if not isinstance(x, dict) or str(x.get("status")) != "1":
        return None
    name = html.unescape(str(x.get("ssid") or ""))
    mode = MODES.get(x.get("encryption"))
    if name and mode:
        return name, mode, str(x.get("hidden")) == "1"


def fetch(router, index, expected):
    rows = router.api(s.WIFI)["info"]
    if index >= len(rows) or network(rows[index]) != expected:
        raise ValueError("Network changed. Refresh before sharing.")
    name, mode, hidden = expected
    password = rows[index].get("password")
    if mode != "nopass" and (
        not isinstance(password, str) or not password or set(password) <= set("*•●")
    ):
        raise ValueError("Password unavailable. Use Enter Wi-Fi details.")
    return code(name, password, mode, hidden)


def display(ui, parent, qr):
    if hasattr(ui, "wifi_code"):
        ui.wifi_code(parent, qr)
    else:
        image = ui.tk.PhotoImage(
            data=qr.png_data_uri(scale=5, border=4).split(",", 1)[1], format="png"
        )
        widget = ui.tk.Label(parent, image=image, bg="white")
        widget.image = image
        widget.pack()


def render(app):
    ui = app.ui
    panel = app.card("Share Wi-Fi")
    ui.label(
        panel,
        "Scan with a phone camera to join. Anyone who sees a code can read its password.",
        10,
        wraplength=540,
        justify="left",
    )
    area = ui.panel(panel)

    def reveal(name, qr):
        ui.clear(area)
        ui.label(area, name, 12, bold=True, wraplength=540)
        display(ui, area, qr)
        ui.button(ui.panel(area), "Hide QR code", menu, False)

    def manual(guest):
        ui.clear(area)
        if guest:
            ui.label(
                area,
                "Enter an existing guest network. This does not enable guest access or isolate devices.",
                10,
                wraplength=540,
                justify="left",
            )
        name = ui.field(area, "Guest network name" if guest else "Network name")
        security = ui.field(area, "Security", next(iter(SECURITY)), SECURITY)
        hidden = ui.field(area, "Hidden network", "No", ["No", "Yes"])

        def generate():
            ssid = name.get()
            if guest and ssid in names:
                raise ValueError("Use a separate guest network name.")
            mode = SECURITY[security.get()]
            password = None
            if mode != "nopass":
                password = ui.simpledialog.askstring(
                    "Wi-Fi password",
                    "Enter the existing guest Wi-Fi password."
                    if guest
                    else "Enter the existing Wi-Fi password.",
                    show="*",
                )
                if password is None:
                    return
            reveal(ssid, code(ssid, password, mode, hidden.get() == "Yes"))

        app.submit(area, "Show QR code", generate)
        ui.button(ui.panel(area), "Back to sharing", menu, False)

    def share(index, item):
        if ui.messagebox.askokcancel(
            "Share network",
            "Display the saved Wi-Fi credentials for "
            + item[0]
            + " as a scannable QR code?",
            default="cancel",
        ):
            app.run(
                lambda: fetch(app.r, index, item),
                lambda qr: reveal(item[0], qr),
                "Preparing Wi-Fi code…",
            )

    wifi = app.data.get(s.WIFI, {})
    radios = wifi.get("info") or []
    names = {
        html.unescape(str(x.get("ssid") or ""))
        for x in radios[:2]
        if isinstance(x, dict)
    }

    def menu():
        ui.clear(area)
        seen = set()
        if s.validated(app.data):
            for index, x in enumerate(radios):
                item = network(x)
                if not item or item in seen:
                    continue
                seen.add(item)
                row = ui.panel(area)
                ui.label(row, item[0], 11, bold=True, side="left", wraplength=300)
                ui.button(row, "Show Wi-Fi QR", lambda i=index, v=item: share(i, v))
        row = ui.panel(area)
        ui.button(row, "Guest Wi-Fi QR", lambda: manual(True), False, "left")
        ui.button(row, "Enter Wi-Fi details", lambda: manual(False), False, "left")

    menu()
