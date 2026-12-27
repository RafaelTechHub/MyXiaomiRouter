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


def band(wifi, index):
    """The validated RN02 two-radio interface lists 2.4 GHz first."""
    rows = wifi.get("info") or []
    if len(rows) != 2 or index not in (0, 1) or not network(rows[index]):
        return "Wi-Fi"
    other = rows[1 - index]
    if not isinstance(other, dict) or str(other.get("status")) not in ("0", "1"):
        return "Wi-Fi"
    if str(other["status"]) == "1" and (
        str(wifi.get("bsd")) == "1"
        or html.unescape(str(other.get("ssid") or "")) == network(rows[index])[0]
    ):
        return "Shared 2.4 + 5 GHz"
    return ("2.4 GHz", "5 GHz")[index]


def fetch(router, index, expected, expected_band=None):
    wifi = router.api(s.WIFI)
    rows = wifi["info"]
    if (
        index >= len(rows)
        or network(rows[index]) != expected
        or (expected_band and band(wifi, index) != expected_band)
    ):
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
        ui.label(
            area,
            "After scanning, check the device’s connection under Devices.",
            10,
            wraplength=540,
            justify="left",
        )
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

    def share(index, item, label):
        if ui.messagebox.askokcancel(
            "Share network",
            "Display the saved Wi-Fi credentials for "
            + item[0]
            + " · "
            + label
            + " as a scannable QR code?",
            default="cancel",
        ):
            app.run(
                lambda: fetch(app.r, index, item, label),
                lambda qr: reveal(label + " · " + item[0], qr),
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
            if len(radios) == 2 and any(
                network(x) and band(wifi, i).startswith("Shared")
                for i, x in enumerate(radios)
            ):
                ui.label(
                    area,
                    "Both bands share a network. A QR code cannot select a band. For one device, use its own Wi-Fi band preference if available. "
                    "To choose one yourself, go back to Wireless, use separate names "
                    "and save a different name for each band. Renaming disconnects devices.",
                    10,
                    wraplength=540,
                    justify="left",
                )
            elif len(radios) == 2:
                ui.label(
                    area,
                    "Choose 2.4 GHz for longer range or smart devices, or 5 GHz for "
                    "higher speeds nearby. Scan the code on the device you want to add.",
                    10,
                    wraplength=540,
                    justify="left",
                )
            for index, x in enumerate(radios):
                item = network(x)
                if (
                    len(radios) == 2
                    and isinstance(x, dict)
                    and str(x.get("status")) == "0"
                ):
                    ui.label(area, ("2.4 GHz", "5 GHz")[index] + " is turned off.", 10)
                if not item or item in seen:
                    continue
                seen.add(item)
                label = band(wifi, index)
                row = ui.panel(area)
                ui.label(row, item[0], 11, bold=True, side="left", wraplength=300)
                ui.button(
                    row,
                    "Show Wi-Fi QR · " + label,
                    lambda i=index, v=item, b=label: share(i, v, b),
                )
        row = ui.panel(area)
        ui.button(row, "Guest Wi-Fi QR", lambda: manual(True), False, "left")
        ui.button(row, "Enter Wi-Fi details", lambda: manual(False), False, "left")

    menu()
