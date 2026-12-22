"""Optional push-button pairing via an advertised Xiaomi Wi-Fi form."""

from html.parser import HTMLParser


class _Forms(HTMLParser):
    """Accept only ordinary POST forms with no extra settings or PIN fields."""

    def __init__(self, prefix):
        super().__init__()
        self.base = "/cgi-bin/luci" + prefix + "/api/xqnetwork/"
        self.forms = set()
        self.action = None
        self.inert = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("template", "noscript", "textarea", "title"):
            self.inert += 1
        if self.inert:
            return
        if tag == "form":
            self.action = None
            self.mode = self.submit = False
            action = a.get("action") or ""
            if (a.get("method") or "").lower() == "post" and action.startswith(
                self.base
            ):
                path = action[len(self.base) :]
                if path in ("wps_pbc", "start_wps_pbc", "wps"):
                    self.action = path
        if self.action is None:
            return
        if (
            len(a) != len(attrs)
            or "disabled" in a
            or "hidden" in a
            or a.get("aria-disabled") == "true"
            or any(k.startswith(("on", "form")) for k in a)
        ):
            self.action = None
        elif tag in ("button", "input", "select"):
            kind = (a.get("type") or ("submit" if tag == "button" else "")).lower()
            if kind == "submit" and "name" not in a and not self.submit:
                self.submit = True
            elif (
                tag == "input"
                and kind == "hidden"
                and a.get("name") == "mode"
                and a.get("value") == "pbc"
                and not self.mode
            ):
                self.mode = True
            else:
                self.action = None

    def handle_endtag(self, tag):
        if tag in ("template", "noscript", "textarea", "title"):
            self.inert = max(0, self.inert - 1)
        if not self.inert and tag == "form":
            if self.action and self.submit and (self.action != "wps" or self.mode):
                self.forms.add((self.action, self.mode))
            self.action = None


def detect(router):
    page = router.request(router.prefix + "/web/setting/wifi", html=True)
    parser = _Forms(router.prefix)
    parser.feed(page)
    parser.close()
    if len(parser.forms) == 1:
        return next(iter(parser.forms))
    return None


def start(router, expected):
    if not expected or detect(router) != expected:
        raise ValueError("The router's pairing options changed. Check WPS again.")
    path, mode = expected
    router.api("xqnetwork/" + path, {"mode": "pbc"} if mode else {})


def render(app):
    ui = app.ui
    card = app.card("WPS push-button pairing")
    box = ui.panel(card)
    router = app.r

    def message(text):
        ui.clear(box)
        ui.label(box, text, 10, wraplength=530, justify="left")

    def check():
        if app.busy:
            return
        message("Checking the router’s Wi-Fi settings…")

        def read():
            try:
                return detect(router)
            except (ValueError, RuntimeError):
                return False

        app.run(read, show, "Checking WPS support…")

    def show(option):
        if option is False:
            message("Could not read WPS options. Check your connection and try again.")
        elif not option:
            message(
                "This router does not advertise a compatible WPS button. Use a Wi-Fi QR code instead."
            )
        else:
            message(
                "Have your device ready. Start WPS here, then press its WPS button."
            )
            ui.button(box, "Start WPS pairing", lambda: confirm(option), side="left")
        ui.button(box, "Check WPS again", check, False, "left")

    def confirm(option):
        if app.busy or not ui.messagebox.askokcancel(
            "Start WPS pairing?",
            "Nearby devices may join your Wi-Fi during the pairing window. Start only when your device is ready.",
            default="cancel",
        ):
            return

        def request():
            try:
                start(router, option)
            except ValueError:
                return "Pairing options changed. Check WPS again."
            except RuntimeError:
                return "WPS start could not be confirmed. Check the router before retrying."
            return "The router accepted the request. Press WPS on your device now, then check Devices to verify it joined."

        def result(text):
            message(text)
            ui.button(box, "Check WPS again", check, False, "left")

        app.run(request, result, "Starting push-button pairing…")

    check()
