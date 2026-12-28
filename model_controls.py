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


def detect(r, data, only=None, pages=None):
    found = {}
    if pages is None:
        pages = {}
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


# Only these forms use the compatible-firmware path. Never retain raw credentials.
FORMS = {
    s.WIFI: ("Wireless", "setting/wifi", "xqnetwork/set_all_wifi"),
    s.DHCP: ("DHCP", "setting/lannetset", "xqnetwork/set_lan_dhcp"),
    s.WAN: ("Internet", "setting/wan", "xqnetwork/set_wan"),
}


def advertised(page, endpoint):
    return isinstance(page, str) and bool(re.search(
        r"/api/" + re.escape(endpoint) + r"""(?=['"?#\s])""", page))


def configuration(path, reply):
    import advanced
    info = reply["info"]
    if path == s.WIFI:
        s.require(str(reply["bsd"]) in ("0", "1") and len(info) == 2, "Unsupported radios")
        radios = []
        for x in info:
            keys = "ssid ssid_len_limit channel status bandwidth hidden encryption txpwr"
            radio = {k: x[k] for k in keys.split()}
            s.require(isinstance(x["ssid"], str) and x["ssid"].strip()
                      and str(x["hidden"]) in ("0", "1") and str(x["status"]) in ("0", "1")
                      and str(x["bandwidth"]).isdigit() and int(x["ssid_len_limit"]) > 0
                      and x["encryption"] in s.SEC.values() and x["txpwr"] in s.POWER.values(),
                      "Unsupported radio settings")
            if x["channel"] != "auto":
                s.number(x["channel"], 0, 196)
            radios.append(radio)
        return dict(info=radios, bsd=reply["bsd"])
    if path == s.DHCP:
        s.dhcp_payload(reply, s.dhcp_values(reply))
        keys = "ignore start limit startip endip leasetimeNum leasetimeUnit dns1 dns2 router"
        lan = info["lanIp"][0]
        clean = {k: info[k] for k in keys.split() if k in info}
        clean["lanIp"] = [dict(ip=lan["ip"], mask=lan["mask"])]
        return dict(info=clean)
    details = info["details"]
    s.require(details["wanType"] == "dhcp" and str(details["peerdns"]) in ("0", "1"),
              "Requires a DHCP uplink")
    dns = [] if str(details["peerdns"]) == "1" else details["dns"]
    s.require(isinstance(dns, list) and len(dns) <= 2 and
              (str(details["peerdns"]) == "1" or bool(dns)), "Unsupported DNS")
    fields = dict(zip(("dns1", "dns2"), dns + ["", ""]))
    advanced.wan_payload("DHCP", fields, None)
    return fields


def network(r, data, candidates, pages):
    if any(v.strip() in ("", "Unknown") for v in s.identity(data)):
        return
    upgrade = pages.get("setting/upgrade")
    if advertised(upgrade, "xqsystem/check_rom_update"):
        data["firmware_check"] = True
        try:
            state = r.api("xqsystem/upgrade_status")
            code = s.number(state["status"], 0, 12)
            text = {3: "Downloading", 5: "Awaiting installation", 6: "Download failed",
                    7: "Storage full", 8: "Download failed", 9: "Verification failed",
                    10: "Installation failed", 11: "Awaiting installation",
                    12: "Awaiting installation"}.get(code, f"Router status {code}")
            if code == 3:
                text += f" · {s.number(state['percent'], 0, 100)}%"
            data["update_status"] = text
        except (RuntimeError, KeyError, TypeError, ValueError):
            pass
    if advertised(upgrade, "xqsystem/upload_rom"):
        data["firmware_upload"] = True
    for read, (name, page, write) in FORMS.items():
        if read not in data:
            continue
        try:
            if page not in pages:
                pages[page] = r.request(r.prefix + "/web/" + page, html=True)
            if advertised(pages[page], write):
                config = configuration(read, candidates[read])
                data.setdefault("forms", {})[name] = config
                if read != s.WAN:
                    data[read] = config
        except (RuntimeError, KeyError, ValueError, IndexError, AttributeError, TypeError):
            continue


def apply_form(r, data, read, write, payload, check, get):
    name, page, endpoint = FORMS[read]
    previous = data.get("forms", {}).get(name)
    s.require(previous and write == endpoint and get == (read == s.DHCP),
              "Unsupported configuration.")
    s.require(s.identity({s.STATUS: r.api(s.STATUS)}) == s.identity(data)
              and advertised(r.request(r.prefix + "/web/" + page, html=True), endpoint)
              and configuration(read, r.api(read)) == previous,
              "Configuration changed. Refresh before saving.")
    if read == s.WAN:
        import advanced
        s.require(payload == advanced.wan_payload("DHCP", payload, None), "Invalid WAN mode.")
    elif read == s.DHCP:
        s.require(payload.get("ignore") == 0 and "leasetime" in payload, "Invalid pool.")
    else:
        s.require(payload["bsd"] == int(previous["bsd"]), "Keep current band steering.")
    if get:
        r.api(endpoint + "?" + urlencode(payload))
    else:
        r.api(endpoint, payload)
    for delay in (1, 2, 4, 6):
        time.sleep(delay)
        try:
            if check(r.api(read)):
                return True
        except (RuntimeError, KeyError, TypeError, ValueError, IndexError):
            continue
    raise RuntimeError("Change sent but unconfirmed. Reconnect and refresh before retrying.")


def wan(app):
    import advanced
    card = app.card("WAN · DHCP")
    app.ui.label(card, "Leave both fields empty for ISP DNS. The connection stays on DHCP.")
    fields = {k: app.ui.field(card, label, app.data["forms"]["Internet"][k])
              for k, label in (("dns1", "Primary DNS"), ("dns2", "Secondary DNS"))}

    def review():
        payload = advanced.wan_payload("DHCP", {k: v.get().strip() for k,v in fields.items()}, None)
        app.apply("Update DNS on the primary DHCP uplink.", s.WAN, FORMS[s.WAN][2],
                  payload, lambda reply: advanced.wan_matches(reply, payload))

    app.submit(card, "Save WAN DNS", review)
