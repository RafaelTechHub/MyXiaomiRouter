"""Server-side controls for the shared router screens. No desktop widgets are created."""

import secrets
from html import escape
from types import SimpleNamespace


def esc(x):
    return escape(str(x), quote=True)


def token():
    return secrets.token_hex(12)


class Var:
    def __init__(self, value=""):
        self.value = value
        self.listeners = []

    def set(self, value):
        self.value = value if isinstance(value, bool) else str(value)
        for fn in self.listeners:
            fn()

    def get(self):
        return self.value

    def trace_add(self, mode, fn):
        self.listeners.append(fn)


class Node:
    def __init__(self, parent=None, kind="panel", **props):
        self.id = token()
        self.parent = parent
        self.kind = kind
        self.props = props
        self.children = []
        self.visible = True
        self.dead = False
        self.rows = {}
        self.row_tags = {}
        self.tag_colors = {}
        self.selected = []
        self.onselect = None
        self.var = props.get("variable", Var())
        if parent is not None:
            parent.children.append(self)

    def __getitem__(self, key):
        return self.props[key]

    def config(self, **kw):
        self.props.update(kw)

    configure = config

    def winfo_children(self):
        return list(self.children)

    def winfo_exists(self):
        return not self.dead and (self.parent is None or self.parent.winfo_exists())

    def destroy(self):
        self.dead = True
        if self.parent and self in self.parent.children:
            self.parent.children.remove(self)

    def pack_forget(self):
        self.visible = False

    def pack(self, **kw):
        self.visible = True

    def bind(self, event, fn):
        self.onselect = fn

    def ignore(self, *args, **kw):
        pass

    yview = yview_moveto = set = heading = column = ignore

    def tag_configure(self, name, *, foreground):
        self.tag_colors[name] = foreground

    def insert(self, *args, values=None, iid=None, **kw):
        if self.kind == "field":
            self.var.set(args[-1])
        else:
            key = str(iid) if iid is not None else str(len(self.rows))
            self.rows[key] = values if values is not None else (args[-1],)
            if kw.get("tags"):
                self.row_tags[key] = kw["tags"]

    def get_children(self):
        return list(self.rows)

    def delete(self, *keys):
        for key in keys:
            self.rows.pop(key, None)
            self.row_tags.pop(key, None)
        self.selected = []

    def selection(self):
        return self.selected

    curselection = selection

    def item(self, key, what):
        return self.rows[key]

    def get(self, key):
        return self.rows[key][0]

    def index(self, key):
        return list(self.rows).index(key)

    def device_chart(self, height, paint, command, expanded):
        return Node(self, "chart", height=height, paint=paint, command=command,
                    text="Toggle devices", expanded=expanded).ignore

    def chart(self, height, paint, responsive=False):
        chart = Node(self, "chart", height=height, paint=paint, responsive=responsive)
        return chart.ignore


class Entry(Node):
    def __init__(self, parent, **kw):
        super().__init__(parent, "field", **kw)


class UI:
    def __init__(self, owner):
        self.owner = owner
        self.messagebox = self.simpledialog = self.filedialog = self
        self.tk = SimpleNamespace(
            Frame=Node,
            BooleanVar=lambda value=False: Var(value),
            StringVar=Var,
            Listbox=lambda p, **kw: Node(p, "table", selectmode="browse", **kw),
        )
        self.ttk = SimpleNamespace(
            Entry=Entry,
            Treeview=lambda p, **kw: Node(p, "table", **kw),
            Scrollbar=lambda p, **kw: Node(p, "skip"),
            Checkbutton=lambda p, **kw: Node(p, "check", **kw),
        )

    def panel(self, parent, *args, **kw):
        return Node(parent)

    def wifi_code(self, parent, qr):
        return Node(parent, "wifi_code", matrix=qr.matrix)

    def traffic(self, parent, svg):
        return Node(parent, "traffic", svg=svg)

    def clear(self, parent):
        for child in parent.winfo_children():
            child.destroy()

    def label(self, parent, text, size=11, color="", bold=False, *args, **kw):
        return Node(parent, "label", text=text, size=size, bold=bold)

    def field(self, parent, title, value="", choices=None, secret=False):
        row = Node(parent, "row")
        field = Entry(
            row, text=title, choices=list(map(str, choices or [])), secret=secret
        )
        field.var.set(value)
        if secret and title == "Wi-Fi password":
            def toggle():
                field.props["revealed"] = not field.props.get("revealed")
                reveal.props["text"] = "Hide" if field.props["revealed"] else "Show"
            reveal = self.button(row, "Show", toggle, False)
        return field.var

    def button(self, parent, text, action, primary=True, *args, **kw):
        return Node(parent, "button", text=text, command=action, primary=primary)

    def askokcancel(self, title, message, **kw):
        return self.owner.dialog("confirm", title, message)

    def askstring(self, title, message, **kw):
        return self.owner.dialog(
            "password" if kw.get("show") else "text", title, message
        )

    def showinfo(self, title, message, **kw):
        self.owner.notice = f"{title} · {message}"

    showerror = showwarning = showinfo

    def askopenfilename(self, **kw):
        return self.owner.dialog(
            "upload",
            kw.get("title", "Choose a file"),
            "Select a trusted file from this device. Maximum size 128 MiB.",
        )

    def asksaveasfilename(self, **kw):
        return self.owner.output(kw["initialfile"])


def svg(props, overlay="", wan=None, width=660):
    parts = []

    def text(x, y, value, color="#10274d", bold=False, anchor="w"):
        pos = {"w": "start", "e": "end"}.get(anchor, "middle")
        parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{pos}" dominant-baseline="middle" fill="{esc(color)}" font-size="13" font-weight="{700 if bold else 400}">{esc(value)}</text>'
        )

    def rect(x, y, w, h, color):
        parts.append(
            f'<rect x="{x}" y="{y}" width="{max(0, w)}" height="{max(0, h)}" fill="{esc(color)}"/>'
        )

    def node(x, y, key, color):
        from network_icons import svg as icon
        drawing = icon(key).replace('<svg ', '<svg width="44" height="44" style="min-width:0;width:44px;height:44px" ')
        parts.append(f'<g transform="translate({x-22} {y-22})" color="{color}">{drawing}</g>')

    rect.node = node
    text.wan = wan
    props["paint"](width, text, rect)
    return (
        f'<div class="scroll"><svg viewBox="0 0 {width} {props["height"]}">'
        + "".join(parts)
        + overlay + "</svg></div>"
    )


class Renderer:
    def __init__(self, busy, wan=None):
        self.wan = wan or (lambda value, limit=None: value)
        self.busy = busy
        self.fields = {}
        self.actions = {}

    def node(self, w, depth=0):
        if not w.visible or w.dead:
            return ""
        key = w.id
        k = w.kind
        p = w.props
        raw_title = p.get("text", "")
        title = esc(self.wan(raw_title))
        locked = p.get("state") in ("disabled", "readonly")
        if k == "skip":
            return ""
        if k == "button":
            if self.busy and raw_title not in (
                "Stop test",
                "Stop and restore",
                "WAN1 paused",
                "WAN1 resumed",
                "Cancel download",
            ):
                locked = True
            if not locked:
                self.actions[key] = w
            style = "primary" if p.get("primary") else "secondary"
            return f'<button class="{style}" name="cmd" value="{key}" {"disabled" if locked else ""}>{title}</button>'
        if k == "label":
            tag = "h2" if p["size"] >= 13 else "strong" if p["bold"] else "p"
            return f"<{tag}>{title}</{tag}>" if title else ""
        if k == "chart":
            if p.get("responsive"):
                return ('<div class="responsive-chart">' + svg(p, wan=self.wan)
                        + svg(p, wan=self.wan, width=312) + '</div>')
            if "expanded" in p and not self.busy and not locked:
                self.actions[key] = w
                state = "true" if p["expanded"]() else "false"
                return svg(p, f'<foreignObject x="12" y="48" width="114" height="114">'
                           f'<button name="cmd" value="{key}" aria-label="Toggle devices" aria-expanded="{state}" '
                           'style="cursor:pointer;width:100%;height:100%;background:transparent;border:0"></button></foreignObject>')
            return svg(p, wan=self.wan)
        if k == "traffic":
            return '<div class="traffic">' + p["svg"] + '</div>'
        if k == "wifi_code":
            matrix = p["matrix"]
            size = len(matrix) + 8
            path = "".join(
                f"M{x + 4} {y + 4}h1v1h-1z"
                for y, row in enumerate(matrix)
                for x, bit in enumerate(row)
                if bit
            )
            return (
                f'<svg viewBox="0 0 {size} {size}" style="background:white;min-width:0;max-width:320px" '
                'role="img" aria-label="Wi-Fi QR code" shape-rendering="crispEdges">'
                f'<path fill="black" d="{path}"/></svg>'
            )
        if k in ("check", "field", "table"):
            if k == "field" and p.get("state") == "readonly" and not p.get("secret"):
                return f'<code class="readonly">{esc(w.var.get())}</code>'
            attr = f'name="{key}"'
            if locked or self.busy:
                attr += " disabled"
            else:
                self.fields[key] = w
            if w.var.listeners or w.onselect:
                attr += " data-change"
            if k == "check":
                return f'<label class="check"><input type="checkbox" {attr} {"checked" if w.var.get() else ""}>{title}</label>'
            if k == "table":
                columns = p.get("columns", ("Rule",))
                select = p.get("selectmode") != "none"
                header = ("<th>Pick</th>" if select else "") + "".join(
                    f"<th>{esc(self.wan(c))}</th>" for c in columns
                )
                body = []
                for i, row in w.rows.items():
                    mode = (
                        "radio"
                        if p.get("selectmode") == "browse" or w.onselect
                        else "checkbox"
                    )
                    color = next(
                        (
                            w.tag_colors[t]
                            for t in w.row_tags.get(i, ())
                            if t in w.tag_colors
                        ),
                        None,
                    )
                    style = f' style="color:{esc(color)}"' if color else ""
                    item = (
                        f'<td><input type="{mode}" {attr} aria-label="Select {esc(row[0])}" value="{esc(i)}" {"checked" if i in w.selected else ""}></td>'
                        if select
                        else ""
                    )
                    body.append(
                        f"<tr{style}>"
                        + item
                        + "".join(f"<td>{esc(self.wan(c))}</td>" for c in row)
                        + "</tr>"
                    )
                return (
                    '<div class="scroll"><table><thead><tr>'
                    + header
                    + "</tr></thead><tbody>"
                    + "".join(body)
                    + "</tbody></table></div>"
                )
            value = str(w.var.get())
            if p.get("choices"):
                options = "".join(
                    f'<option value="{esc(c)}" {"selected" if c == value else ""}>{esc(self.wan(c))}</option>'
                    for c in p["choices"]
                )
                if value not in p["choices"]:
                    options = '<option value="" selected>Choose…</option>' + options
                control = f"<select {attr}>{options}</select>"
            elif p.get("secret"):
                placeholder = ("•••••••• · replace to change" if title == "Wi-Fi password" else "Entered • replace to change") if value else ""
                control = f'<input type="password" {attr} autocomplete="new-password" placeholder="{placeholder}">'
                if p.get("revealed"):
                    control = f'<input type="text" {attr} value="{esc(value)}" autocomplete="off" spellcheck="false">'
            else:
                control = f'<input {attr} value="{esc(value)}" autocomplete="off">'
            if w.var.listeners and not p.get("choices") and not p.get("secret"):
                return (
                    f"<label>{title}{control}</label>"
                    f'<button name="cmd" value="update" {"disabled" if locked or self.busy else ""}>'
                    "Search devices</button>"
                )
            return f"<label>{title}{control}</label>"
        if p.get("network_class") == "toner":
            level = max(0, min(100, int(p["level"])))
            color = "#d97706" if level <= 20 else "#2563eb"
            return (f'<svg role="img" aria-label="Supply remaining {level}%" width="100%" height="12">'
                    f'<rect width="100%" height="12" rx="5" fill="#dbeafe"/>'
                    f'<rect width="{level}%" height="12" rx="5" fill="{color}"/></svg>')
        if p.get("network_class") == "spokes":
            import network_icons as icons
            lines, buttons = [], []
            for child in w.children:
                node = child.props
                side = "right" if node["side"] else "left"
                x = 65 if node["side"] else 35
                y = node["position"] * 100
                color = esc(node["color"])
                lines.append(
                    f'<path d="M50 50 C{(50+x)/2} 50 {(50+x)/2} {y} {x} {y}" stroke="{color}" '
                    'stroke-width="2" vector-effect="non-scaling-stroke" fill="none"/>'
                )
                buttons.append(
                    f'<div class="branch" style="{side}:0;top:{y}%;--band:{color}">'
                    + icons.svg(node["icon"])
                    + self.node(child, depth+1)
                    + f'<span>{esc(node["link"])}</span></div>'
                )
            return (
                f'<div class="spokes" style="height:{int(p["height"])}px">'
                '<svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">'
                + "".join(lines) + '</svg><div class="hub">'+icons.svg("router")+'Router</div>'
                + "".join(buttons) + '</div>'
            )
        body = "".join(self.node(child, depth + 1) for child in w.children)
        if not body:
            return ""
        if p.get("network_class") == "node-detail":
            return f'<div class="{p["network_class"]}">{body}</div>'
        tag = "section" if depth == 1 else "div"
        return f"<{tag}>{body}</{tag}>"

    def update(self, form):
        changes = []
        for key, w in self.fields.items():
            values = form.getlist(key)
            if w.kind == "table":
                if w.props.get("selectmode") == "none":
                    continue
                if (w.props.get("selectmode") == "browse" or w.onselect) and len(
                    values
                ) > 1:
                    raise ValueError("Select one row.")
                if not all(i in w.rows for i in values):
                    raise ValueError("Refresh the table.")
                if values != w.selected:
                    w.selected = values
                    if w.onselect:
                        changes.append(lambda w=w: w.onselect(None))
                continue
            if w.kind == "check":
                value = bool(values)
            elif not values:
                continue
            else:
                value = values[0]
                if w.props.get("secret") and not value:
                    continue
                if w.props.get("choices") and value not in w.props["choices"]:
                    if not value:
                        continue
                    raise ValueError("Choose a listed option.")
            if value != w.var.get():
                w.var.value = value
                changes.extend(w.var.listeners)
        for fn in changes:
            fn()
