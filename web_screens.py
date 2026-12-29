"""Per-browser presentation and lifetime of the shared router workflows."""

import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from flask import render_template

import app
import profiles
import settings as s
from web_controls import UI, Node, Renderer, token


class BrowserScreens(app.App):
    """Use the same screen callbacks as Windows without a Tk interpreter."""

    def __getattr__(self, name):
        raise AttributeError(name)

    def __init__(self, router, peer, *, compatibility=False):
        self.ui = UI(self)
        self.r = router
        self.peer = peer
        self.compatibility = compatibility
        self.last = router.host
        self.cv = threading.Condition()
        self.timers = set()
        self.balance = None
        self.balance_log = []
        self.balance_status = "Automatic balancing is off"
        self.data = {}
        self.busy = self.executing = self.closing = self.signed_out = False
        self.idle = threading.Event()
        self.idle.set()
        self.body, self.toolbar, self.canvas, self.titlebar, self.note = [
            Node() for _ in range(5)
        ]
        self.links = {}
        self.current = "Overview"
        self.notice = ""
        self.modal = None
        self.answer = None
        self.revision = ""
        self.files = TemporaryDirectory(prefix="MyXiaomiRouter-")
        self.downloads = {}

    def login(self):
        self.signed_out = True
        self.notice = self.notice or "Reconnect to verify the new router settings."

    def loaded(self, data):
        if self.compatibility == s.validated(data):
            self.login()
            return
        self.data = data
        self.available = profiles.menu(data)
        self.links = {name: Node() for name in self.available}
        self.show(self.current if self.current in self.available else "Overview")

    def show(self, title):
        if self.busy:
            return
        if self.balance and title != "Adaptive balancing":
            self.notice = "Stop automatic balancing and restore the baseline before switching screens."
            return
        if title not in self.links:
            self.notice = (
                "This feature is unavailable on the current firmware or routing mode."
            )
            return
        if title != self.current:
            self.purge()
        super().show(title)

    def draw_topology(self, body, nodes):
        if not nodes:
            return super().draw_topology(body, nodes)
        folded = set()
        parents = {n["parent"] for n in nodes}

        def draw():
            self.ui.clear(body)
            hidden = set()
            for i, n in enumerate(nodes):
                if n["parent"] in folded or n["parent"] in hidden:
                    hidden.add(i)
                    continue
                f = self.ui.panel(body)
                self.ui.label(f, "↳ " * n["depth"] + n["name"], 13)
                self.ui.label(
                    f,
                    f"{n['hardware']} · {n['ip']} · {n['link']} · {n['clients'] if n['clients'] is not None else '—'} online",
                )
                if i in parents:
                    self.ui.button(
                        f,
                        "Expand" if i in folded else "Collapse",
                        lambda i=i: toggle(i),
                        False,
                    )
                if not i:
                    self.ui.button(f, "Devices", lambda: self.show("Devices"))
                elif n["ip"]:
                    self.ui.button(
                        f, "Sign in to node", lambda ip=n["ip"]: self.node_login(ip)
                    )

        def toggle(i):
            folded.symmetric_difference_update({i})
            draw()

        draw()

    def node_login(self, ip):
        self.last = app.transport.address(ip)
        self.notice = f"Select {self.last} on sign-in. Save it in the host profiles first if missing."
        self.login()

    def apply(self, title, read, write, data, check, get=False, *, both=False):
        if write == "xqsystem/set_mac_filter":
            for row in self.data[s.DEV]["list"]:
                if row["mac"] == data["mac"] and (
                    not row.get("ip")
                    or any(ip.get("ip") == self.peer for ip in row["ip"])
                ):
                    raise ValueError("Choose a different client with a known address.")
        return super().apply(title, read, write, data, check, get, both=both)

    def after(self, ms, fn):
        if self.closing:
            return

        def fire():
            with self.cv:
                self.timers.discard(timer)
                if not self.closing:
                    if self.modal or self.executing:
                        self.after(500, fn)
                    else:
                        self.safe(fn)

        timer = threading.Timer(ms / 1000, fire)
        timer.daemon = True
        self.timers.add(timer)
        timer.start()

    def safe(self, fn):
        try:
            fn()
        except (RuntimeError, ValueError) as e:
            self.notice = str(e)
        except Exception:
            self.notice = (
                "Unexpected router response. Refresh and verify before retrying."
            )

    def run(self, job, done, msg="Reading router settings…"):
        if self.busy or self.closing or self.signed_out:
            return
        self.busy = True
        self.idle.clear()
        self.note.config(text=msg)

        def worker():
            try:
                result = job()
                error = None
            except (RuntimeError, ValueError) as exc:
                error = str(exc) or "Request failed"
            except Exception:
                error = "Request interrupted. Verify the router before retrying."
            with self.cv:
                self.busy = False
                self.revision = ""
                self.note.config(text=error or "Ready")
                if error:
                    self.notice = error
                elif not self.closing:
                    self.safe(lambda: done(result))
                if not self.busy:
                    self.idle.set()
                self.cv.notify_all()

        threading.Thread(target=worker, daemon=True).start()

    def dialog(self, kind, title, message):
        if self.closing:
            return None
        self.answer = None
        self.modal = (
            kind,
            title,
            str(message).replace(self.files.name, "Session files"),
        )
        self.cv.notify_all()
        self.cv.wait_for(lambda: self.modal is None or self.closing, timeout=180)
        self.modal = None
        self.revision = ""
        answer, self.answer = self.answer, None
        return answer

    def output(self, name):
        filename = Path(self.files.name) / token()
        self.downloads[token()] = (filename, name)
        return str(filename)

    def purge(self):
        self.downloads.clear()
        for path in Path(self.files.name).iterdir():
            path.unlink(missing_ok=True)

    def dispatch(self, form, upload=None):
        with self.cv:
            if (
                self.closing
                or not self.revision
                or form.get("revision") != self.revision
            ):
                return
            cmd = form.get("cmd", "")
            self.revision = ""
            self.notice = ""
            if self.modal:
                kind = self.modal[0]
                if cmd == "accept":
                    if kind == "upload":
                        if not upload or Path(upload.filename).suffix.lower() not in (
                            ".gz",
                            ".mpk",
                            ".bin",
                        ):
                            self.notice = "Choose a .bin, .gz or .mpk file."
                            return
                        if (
                            sum(
                                f.stat().st_size
                                for f in Path(self.files.name).iterdir()
                            )
                            > 128 * 1024**2
                        ):
                            self.notice = "Leave this page to clear previous uploads before retrying."
                            return
                        path = Path(self.files.name) / (
                            token() + Path(upload.filename).suffix.lower()
                        )
                        upload.save(path)
                        if path.stat().st_size > 128 * 1024**2:
                            path.unlink()
                            self.notice = "File exceeds 128 MiB."
                            return
                        self.answer = str(path)
                    elif kind == "confirm":
                        self.answer = True
                    else:
                        self.answer = form.get("answer", "")
                self.modal = None
                self.cv.notify_all()
                return
            if self.executing or self.signed_out:
                return
            if cmd in self.renderer.actions:
                w = self.renderer.actions[cmd]
                if not w.winfo_exists() or w.props.get("state") == "disabled":
                    return
                callback = w.props["command"]
                if self.busy and w.props["text"] not in (
                    "Stop and restore",
                    "WAN1 paused",
                    "WAN1 resumed",
                    "Cancel download",
                    "Stop test",
                ):
                    return
            elif self.busy or self.balance:
                return
            elif cmd == "page" and form.get("page") in self.links:
                callback = lambda: self.show(form["page"])
            elif cmd == "refresh":
                callback = self.refresh
            elif cmd == "update":
                callback = lambda: None
            else:
                return
            self.executing = True

            def execute():
                with self.cv:

                    def act():
                        if not self.busy and cmd not in ("page", "refresh"):
                            self.renderer.update(form)
                        if cmd not in self.renderer.actions or w.winfo_exists():
                            callback()

                    try:
                        self.safe(act)
                    finally:
                        self.executing = False
                        self.cv.notify_all()

            threading.Thread(target=execute, daemon=True).start()
            self.cv.wait_for(lambda: self.modal or not self.executing, timeout=0.5)

    def render(self, csrf):
        with self.cv:
            import profiles
            wan = profiles.wan_formatter(self.r.host)
            self.renderer = Renderer(self.busy, wan)
            def page_title(title):
                return wan("WAN1 settings" if title == "WAN settings" and wan("WAN1") != "WAN1" else title)
            self.revision = token()
            content = self.renderer.node(self.toolbar) + self.renderer.node(self.body)
            sections = [
                (group, [p for p in pages if p in self.links])
                for group, pages in self.sections
            ]
            files = [
                (key, name)
                for key, (path, name) in self.downloads.items()
                if not self.busy and path.is_file()
            ]
            return render_template(
                "manage.html",
                csrf=csrf,
                revision=self.revision,
                content=content,
                sections=sections,
                current=self.current, wan=page_title,
                notice=wan(self.notice),
                active=self.balance is not None,
                modal=(self.modal[0], self.modal[1] if self.modal[0] == "text" else wan(self.modal[1]), wan(self.modal[2])) if self.modal else None,
                busy=self.busy or self.executing,
                host=self.r.host,
                status=wan(self.note.props.get("text", "")),
                files=files,
                logout=self.signed_out,
            )

    def close(self):
        with self.cv:
            if self.closing:
                return
            self.closing = True
            self.cv.notify_all()
            for timer in self.timers:
                timer.cancel()
            if self.busy:
                for action in running_actions(self):
                    if action.props["text"] in (
                        "Stop test",
                        "Stop and restore",
                        "Cancel download",
                    ):
                        self.safe(action.props["command"])
        self.idle.wait()
        with self.cv:
            try:
                if self.balance and self.balance.adjusted:
                    self.balance.apply(self.r, "", monotonic())
            finally:
                self.balance = None
                self.files.cleanup()


def running_actions(screen):
    renderer = Renderer(True)
    renderer.node(screen.toolbar)
    renderer.node(screen.body)
    return renderer.actions.values()
