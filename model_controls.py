"""Individually recognized MiWiFi controls for firmware without a full profile."""
import re
import time
from urllib.parse import urlencode

import management
import settings as s

NAME = "Router name"
LED = "Status LED"
CONTROLS = {
    NAME: ("home", s.NAME, "name", "misystem/set_router_name", "name"),
    LED: ("setting/upgrade", None, None, "misystem/led", "on"),
    **{title: ("prosetting/upnp" if param == "switch" else "setting/wifi",
               read, key, write, param)
       for title, (read, key, write, param) in s.SWITCHES.items()},
}


def detect(r, data, only=None):
    found, pages = {}, {}
    if any(v.strip() in ("", "Unknown") for v in s.identity(data)):
        return found
    for title, (page, read, key, write, _) in CONTROLS.items():
        if only and title != only:
            continue
        try:
            if page not in pages:
                pages[page] = ""
                pages[page] = r.request(r.prefix + "/web/" + page, html=True)
            html = pages[page]
            if not isinstance(html, str) or not re.search(
                r"/api/" + re.escape(write) + r"""(?=['"?#\s])""", html
            ):
                continue
            if title == LED:
                found[title] = (str(management.led(html)), "")
                continue
            response = r.api(read)
            value = response[key]
            if title == NAME:
                locale = response["locale"]
                if isinstance(value, str) and value.strip() and isinstance(locale, str) and locale:
                    found[title] = (value, locale)
            elif str(value) in ("0", "1"):
                found[title] = (str(value), "")
        except (RuntimeError, KeyError, TypeError, ValueError, AttributeError):
            continue
    return found


def save(r, data, title, new):
    _, _, _, write, param = CONTROLS[title]
    old, locale = data["detected"][title]
    if title == NAME:
        if not (new.strip() == new and new.isprintable() and 1 <= len(new.encode()) <= 31
                and not set(new).intersection("<>&")):
            raise RuntimeError("Use 1–31 bytes without surrounding spaces or < > &.")
    elif new not in ("0", "1"):
        raise ValueError("Invalid switch value.")
    live = {s.STATUS: r.api(s.STATUS)}
    if (s.identity(live) != s.identity(data)
            or detect(r, live, title).get(title) != (old, locale)):
        raise RuntimeError("Router or setting changed. Refresh before editing.")
    if new == old:
        return
    if title == NAME or param == "switch":
        fields = {param: new}
        if title == NAME:
            fields["locale"] = locale
        r.api(write + "?" + urlencode(fields))
    else:
        r.api(write, {param: int(new)})
    for delay in (0.3, 0.8, 1.5):
        time.sleep(delay)
        if detect(r, live, title).get(title) == (new, locale):
            return
    raise RuntimeError("Change sent but unconfirmed. Refresh before retrying.")


def render(app):
    ui, data, router = app.ui, app.data, app.r
    card = app.card("Detected settings")

    def review(title, new):
        action = ("Rename router to " + new if title == NAME else
                  ("Enable " if new == "1" else "Disable ") + title)
        warning = ("Devices may open incoming ports." if title.startswith("UPnP") and new == "1"
                   else "Wireless changes may disconnect clients.")
        if ui.messagebox.askokcancel(action, f"{action} on {router.host}?\n{warning}"):
            app.run(lambda: save(router, data, title, new), lambda _: app.refresh(),
                    "Saving and verifying…")

    for title, (value, _) in data["detected"].items():
        if title == NAME:
            name = ui.field(card, title, value)
            ui.button(card, "Review name", lambda: review(NAME, name.get()))
        else:
            row = ui.panel(card)
            ui.label(row, title + (" · On" if value == "1" else " · Off"), 11, side="left")
            ui.button(row, "Disable" if value == "1" else "Enable",
                      lambda t=title, v=value: review(t, str(1 - int(v))), False)
