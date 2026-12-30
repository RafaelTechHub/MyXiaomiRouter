"""Local menu diagnostics and a manual Xiaomi firmware offer check."""

import re

import management as mg
import profiles
import settings as s

BLUE = "#185bc4"
BASIC = {"Devices", "Internet", "Wireless", "DHCP", "Reservations"}


def rows(data, sections):
    """Explain the same page gates as profiles.menu, without probing endpoints."""
    pages = profiles.menu(data)
    validated = s.validated(data)
    multi = data.get(mg.MULTI, {}).get("multiwan", {})
    enabled = str(multi.get("enable")) == "1"
    mode = str((multi.get("policy") or {}).get("mode"))
    result = []
    for section, names in sections:
        for name in names:
            if name in ("Overview", "Network health"):
                continue
            if name in pages:
                state = "Available" if validated or name in data.get("forms", {}) else "Read only"
            elif not validated and name not in BASIC:
                state = "Model or version unverified"
            elif name in {"Failover test", "Adaptive balancing", "WAN2 settings"} and (
                "Multi-WAN" in pages and not enabled
            ):
                state = "Dual WAN is off"
            elif (
                name == "Adaptive balancing"
                and "Failover test" in pages
                and mode in {"1", "2"}
            ):
                state = "Needs load balancing"
            else:
                state = "Required data unavailable"
            result.append((section, name, state))
    return result


VERSION = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,6}){2}")


def can_check(data):
    hw = data.get(s.STATUS, {}).get("hardware")
    model, version = s.identity(data)
    return bool(
        isinstance(hw, dict)
        and (model == hw.get("platform") or data.get("firmware_check"))
        and model.casefold() != "unknown"
        and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}", model)
        and VERSION.fullmatch(version)
    )


def firmware_offer(router, data):
    """A read-only check. Keep installation checks separate and RN02-specific."""
    if not can_check(data):
        raise ValueError("Router platform and firmware version are required.")
    if s.validated(data):
        return mg.offer(router)
    info = router.api(mg.CHECK)
    if not isinstance(info, dict) or str(info.get("needUpdate")) not in {"0", "1"}:
        raise ValueError("This router returned an unrecognized firmware response.")
    if str(info["needUpdate"]) == "0":
        return None
    version = str(info.get("version"))
    installed = s.identity(data)[1]
    if not VERSION.fullmatch(version) or tuple(map(int, version.split("."))) <= tuple(
        map(int, installed.split("."))
    ):
        raise ValueError("Could not confirm a newer firmware version.")
    raw_size = str(info.get("fileSize"))
    size = int(raw_size) if re.fullmatch("[0-9]{1,12}", raw_size) else 0
    return version, size


def render(app):
    ui = app.ui
    model, version = s.identity(app.data)
    validated = s.validated(app.data)
    entries = rows(app.data, app.sections)
    count = sum(state in {"Available", "Read only"} for _, _, state in entries)
    card = app.card("Router compatibility")
    ui.label(card, f"{model}   ·   Firmware {version}", 12, BLUE, True)
    if data := app.data.get("forms"):
        ui.label(card, "Editable pages · " + ", ".join(data), 11, BLUE)
    if app.data.get("firmware_check"):
        ui.label(card, "Firmware checks detected · " + app.data.get("update_status", "Status unavailable"), 11, BLUE)
    if app.data.get("wan_choices"):
        ui.label(card, "Primary WAN · " + " / ".join(app.data["wan_choices"]), 11, BLUE)
    if app.data.get("dual"):
        ui.label(card, "Dual WAN · " + ("Policy editable" if app.data["dual"]["enabled"] else "Disabled"), 11, BLUE)
    if app.data.get("approval_detected"):
        target = app.data.get("staged_version")
        if target:
            def install():
                import model_controls
                phrase = "INSTALL " + target
                if ui.simpledialog.askstring("Install staged firmware",
                    f"{model} · {version} → {target}. Only approve an update you initiated. "
                    f"This restarts the router. Keep power connected. Type {phrase} to continue.") == phrase:
                    app.run(lambda: model_controls.approve(app.r, app.data, target),
                            lambda _: app.login(), "Sending installation approval…")
            ui.button(card, "Install staged firmware " + target, install, False)
        else:
            ui.label(card, "Installation detected · No matching staged release.", 11, BLUE)
    if app.data.get("firmware_upload"):
        ui.label(card, "Firmware upload detected · Local files require a verified model.", 11, BLUE)
    access = "Validated for changes" if validated else (f"{len(app.data['detected'])} editable settings" if app.data.get("detected") else ("Compatible settings" if app.data.get("forms") else "Read-only access"))
    ui.label(card, f"{access}   ·   {count} of {len(entries)} feature pages available")
    controls = ui.panel(card)
    detail = ui.panel(card)

    def toggle():
        if detail.winfo_children():
            ui.clear(detail)
            button.config(text="Show feature table")
            return
        button.config(text="Hide feature table")
        ui.label(
            detail,
            "Availability reflects the last refresh and current routing mode. Individual settings may vary.",
            10,
            wraplength=540,
        )
        table = app.table(("Section", "Feature", "Status"), entries, parent=detail)
        table.configure(selectmode="none")
        table.column("Section", width=145)
        table.column("Feature", width=160)
        table.column("Status", width=220)

    button = ui.button(controls, "Show feature table", toggle, False, "left")
    if not can_check(app.data):
        ui.label(
            card,
            "Online firmware checks are unavailable for this model or version.",
            10,
            wraplength=540,
        )
        return
    ui.label(card, "Check for a router firmware update now?", 11, BLUE, True)
    ui.label(
        card,
        "A one-time check contacts Xiaomi over the internet. Nothing will be installed.",
        10,
        wraplength=540,
    )
    actions = ui.panel(card)
    output = ui.panel(card)

    def show(offer):
        if not output.winfo_exists():
            return
        ui.clear(output)
        if not offer:
            ui.label(output, "Xiaomi reports no newer firmware.", 11, BLUE)
            return
        target, size = offer
        suffix = f" ({size / 1048576:.1f} MiB)" if size > 0 else ""
        ui.label(output, f"Firmware {target}{suffix} is available.", 11, BLUE, True)
        ui.label(
            output,
            "New firmware may switch this app to read-only access. Review Cloud updates before installing."
            if validated
            else "Use the original Xiaomi interface to stage the update. Refresh to check installation support.",
            10,
            wraplength=540,
        )

    def check():
        if app.busy:
            return
        ui.clear(output)
        app.run(
            lambda: firmware_offer(app.r, app.data),
            show,
            "Checking for router firmware with Xiaomi…",
        )

    ui.button(actions, "Check Xiaomi for firmware", check, False, "left")
