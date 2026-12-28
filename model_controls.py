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
    kind = details["wanType"]
    s.require(kind in advanced.MODES.values(), "Unknown WAN type")
    auto = str(details.get("peerdns", "0"))
    s.require(auto in ("0", "1") and (kind == "static" or "peerdns" in details),
              "Unknown DNS mode")
    dns = [] if auto == "1" else details["dns"]
    s.require(isinstance(dns, list) and len(dns) <= 2 and (auto == "1" or bool(dns)),
              "Unsupported DNS")
    fields = dict(zip(("dns1", "dns2"), dns + ["", ""]))
    advanced.wan_payload("DHCP", fields, None)
    fields["kind"] = kind
    if kind == "static":
        fields.update(ip=details["ipaddr"], mask=details["netmask"], gateway=details["gateway"])
    if kind == "pppoe":
        username = details.get("username")
        s.require(isinstance(username, str) and username.strip() and "*" not in username,
                  "Missing ISP account")
        fields.update(username=username, service=details.get("service", ""),
                      mtu=str(s.number(info["mtu"], 1280, 1492)),
                      special="Yes" if s.number(info.get("special", 0), 0, 1) else "No")
    return fields


def modes(page, current, lan):
    result = []
    if current == "dhcp" or "autoset" in page and "dhcp" in page.lower():
        result.append("DHCP")
    if lan and all(k in page for k in ("staticIp", "staticMask", "staticGateway")):
        result.append("Static IPv4")
    if all(k in page for k in ("pppoeName", "pppoePwd", "mtu", "special", "service")):
        result.append("PPPoE")
    return result


def local_network(reply):
    lan = reply["info"]["lanIp"][0]
    from ipaddress import IPv4Network
    IPv4Network((lan["ip"], lan["mask"]), False)
    return dict(ip=lan["ip"], mask=lan["mask"])


def policy(r, page):
    m = management
    s.require(advertised(page, m.SET_PS) and "multiwan" in page, "Dual WAN unavailable.")
    state = r.api(m.MULTI)["multiwan"]
    if str(state["enable"]) == "0":
        return {"enabled": False}
    s.require(str(state["enable"]) == "1", "Unknown dual WAN state.")
    _, mode, ports, speeds = m.dual_configuration(state)
    s.require(mode in (0, 1, 2) and [k for k, v in ports] == ["WAN1", "WAN2"]
              and ports[0][1] != ports[1][1] and all(v.isdigit() for k,v in ports),
              "Unknown WAN port map.")
    links = [configuration(s.WAN, r.api(k)) for k in (s.WAN, m.WAN2)]
    return dict(enabled=True, mode=mode, ports=ports,
                speeds=[s.number(n, 0, 10000) for n in speeds], links=links)


def change_policy(r, data, mode, first, second):
    old = data["dual"]
    s.require(old["enabled"] and s.identity({s.STATUS: r.api(s.STATUS)}) == s.identity(data),
              "Refresh the router first.")
    page = r.request(r.prefix + "/web/setting/wan", html=True)
    s.require(policy(r, page) == old, "Uplinks changed. Refresh before saving.")
    speeds = old["speeds"]
    if mode == 0:
        speeds = [s.number(v, 1, 10000) for v in (first, second)]
        s.require(max(speeds) <= min(speeds)*100, "Maximum ratio is 100:1.")
    s.require(mode in (0, 1, 2), "Unknown policy.")
    if (mode, speeds) == (old["mode"], old["speeds"]):
        return False
    ready = {x["name"] for x in r.api(management.DIAG)["info"]
             if str(x.get("disabled")) == "0" and str(x.get("error")) == "0"}
    s.require((mode == 2 or "wan" in ready) and (mode == 1 or "wan_2" in ready),
              "Requested uplink did not pass router diagnostics.")
    r.api(management.SET_PS, {"service":"multiwan", "enable":1, "policy[mode]":mode,
          "policy[bandwidth_wan1]":speeds[0], "policy[bandwidth_wan2]":speeds[1]})
    stable = 0
    for _ in range(8):
        time.sleep(2)
        try:
            ok = policy(r, page) == dict(old, mode=mode, speeds=speeds)
        except (RuntimeError, KeyError, ValueError, TypeError, IndexError):
            ok = False
        stable = stable + 1 if ok else 0
        if stable == 2:
            return True
    raise RuntimeError("Policy or WAN settings unconfirmed. Refresh both uplinks before retrying.")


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
            if advertised(upgrade, "xqsystem/flash_permission"):
                data["approval_detected"] = True
                target = staged(data, state)
                if target:
                    data["staged_version"] = target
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
                if read == s.WAN:
                    try:
                        lan = local_network(candidates[s.DHCP])
                    except (TypeError, KeyError, ValueError, IndexError):
                        lan = None
                    options = modes(pages[page], config["kind"], lan)
                    import advanced
                    if config["kind"] not in [advanced.MODES[k] for k in options]:
                        continue
                    if config["kind"] == "static":
                        advanced.wan_payload("Static IPv4", config, lan)
                    data["wan_choices"], data["wan_lan"] = options, lan
                data.setdefault("forms", {})[name] = config
                if read != s.WAN:
                    data[read] = config
        except (RuntimeError, KeyError, ValueError, IndexError, AttributeError, TypeError):
            continue


    try:
        if "Internet" in data.get("forms", {}):
            data["dual"] = policy(r, pages["setting/wan"])
    except (RuntimeError, KeyError, ValueError, TypeError, IndexError, AttributeError):
        pass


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
        mode = next((k for k in data["wan_choices"] if advanced.MODES[k] == payload["wanType"]), None)
        page = r.request(r.prefix + "/web/setting/wan", html=True)
        lan = data["wan_lan"]
        if mode == "Static IPv4":
            s.require(lan == local_network(r.api(s.DHCP)), "LAN changed. Refresh first.")
        s.require(mode in modes(page, previous["kind"], lan), "WAN option unavailable.")
        values = dict(payload, ip=payload.get("staticIp"), mask=payload.get("staticMask"),
                      gateway=payload.get("staticGateway"), username=payload.get("pppoeName"),
                      password=payload.get("pppoePwd"), special="Yes" if payload.get("special") else "No")
        s.require(payload == advanced.wan_payload(mode, values, lan), "Invalid WAN settings.")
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


def wan(app, mode=None):
    import advanced
    current = app.data["forms"]["Internet"]
    selected = next(k for k in app.data["wan_choices"] if advanced.MODES[k] == current["kind"])
    mode = mode or selected
    card = app.card("Primary WAN · Current mode " + selected)
    def choose(label):
        app.ui.clear(app.body)
        wan(app, label)
    for label in app.data["wan_choices"]:
        if label != mode:
            app.ui.button(card, "Configure " + label, lambda k=label: choose(k), False)
    specs = {"Static IPv4": [("ip","IPv4 address"),("mask","Subnet mask"),("gateway","Gateway")],
             "PPPoE": [("username","ISP account"),("password","ISP password"),("service","Service"),
                       ("mtu","MTU"),("special","Special dialing")]}
    fields = {}
    app.ui.label(card, mode + (" · Primary DNS required" if mode=="Static IPv4" else " · Leave DNS blank for ISP DNS"))
    for k,label in specs.get(mode, []) + [("dns1","Primary DNS"),("dns2","Secondary DNS")]:
        default = {"mtu":"1480","special":"No"}.get(k,"")
        fields[k] = app.ui.field(card, label, current.get(k,default),
                                 ["No","Yes"] if k=="special" else None, secret=k=="password")
    def review():
        values = {k: v.get() if k=="password" else v.get().strip() for k,v in fields.items()}
        payload = advanced.wan_payload(mode, values, app.data["wan_lan"])
        warning = " HTTP sends ISP credentials in clear text." if mode=="PPPoE" and not app.r.https else ""
        app.apply("Replace primary WAN settings with " + mode + "." + warning, s.WAN, FORMS[s.WAN][2],
                  payload, lambda reply: advanced.wan_matches(reply, payload))
    app.submit(card, "Save WAN DNS" if selected==mode=="DHCP" else "Save " + mode, review)
    dual = app.data.get("dual")
    if not dual:
        return
    box = app.card("Dual WAN · " + ("Enabled" if dual["enabled"] else "Disabled"))
    if not dual["enabled"]:
        app.ui.label(box, "Assign WAN ports in the Xiaomi interface first.")
        return
    names = list(management.MODES)
    policy_field = app.ui.field(box, "Routing policy", names[dual["mode"]], names)
    speeds = [app.ui.field(box, "WAN%d capacity (Mbps)" % i, str(n))
              for i,n in enumerate(dual["speeds"],1)]
    def submit():
        label = policy_field.get()
        args = (app.r, app.data, management.MODES[label], *(v.get() for v in speeds))
        if app.ui.messagebox.askokcancel("Review policy", label + " may interrupt all devices. Keep existing WAN ports?"):
            app.run(lambda: change_policy(*args), lambda _: app.refresh(), "Verifying both WANs…")
    app.submit(box, "Save dual WAN policy", submit)


def staged(data, state):
    import compatibility
    model, current = s.identity(data)
    version = str(state.get("version", ""))
    if (str(state.get("status")) in {"5", "11", "12"} and state.get("hardware") == model
            and compatibility.VERSION.fullmatch(current) and compatibility.VERSION.fullmatch(version)
            and tuple(map(int,version.split("."))) > tuple(map(int,current.split(".")))):
        return version


def approve(r, data, expected):
    s.require(expected and data.get("staged_version") == expected
              and s.identity({s.STATUS: r.api(s.STATUS)}) == s.identity(data)
              and advertised(r.request(r.prefix + "/web/setting/upgrade", html=True),
                             "xqsystem/flash_permission")
              and staged(data, r.api(management.PROGRESS)) == expected,
              "Cannot verify this staged update. Refresh the router.")
    r.api("xqsystem/flash_permission")
