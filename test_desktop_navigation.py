"""Offline Windows navigation regressions. Never write settings or user preferences."""
import tempfile
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

import app
import profiles
import settings
from test_internet import partial


def descendants(parent):
    for widget in parent.winfo_children():
        yield widget
        yield from descendants(widget)


class SignInLayout(unittest.TestCase):
    def test_control_alignment_in_both_themes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            profiles, "location", return_value=Path(folder) / "profiles.json"
        ):
            root = app.App()
            self.addCleanup(root.destroy)
            root.attributes("-alpha", 0)
            for _ in range(2):
                root.update()
                selector = root.selector
                for action in selector.master.winfo_children():
                    self.assertEqual(action.winfo_height(), selector.winfo_height())
                    self.assertEqual(action.winfo_y(), selector.winfo_y())
                for widget in descendants(root):
                    if isinstance(widget, ttk.Checkbutton):
                        self.assertEqual(ttk.Style(root).lookup("TCheckbutton", "background"),
                                         widget.master.cget("bg"))
                    if isinstance(widget, ttk.Entry) and widget.cget("show"):
                        eye = next(v for v in widget.master.winfo_children()
                                   if isinstance(v, app.tk.Button))
                        self.assertEqual(eye.winfo_height(), widget.winfo_height())
                root.toggle_theme()


class DesktopNavigation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        location = patch.object(profiles, "location", return_value=Path(folder.name)/"profiles.json")
        location.start()
        self.addCleanup(location.stop)
        self.root = app.App()
        self.addCleanup(self.root.destroy)
        self.root.attributes("-alpha", 0)
        self.root.geometry("870x600")
        data = partial()
        data[settings.WAN]["info"].update(
            details={"wanType": "dhcp", "dns": ["8.8.8.8", "8.8.4.4"], "peerdns": 0},
            ipv6_info={"ipv6_mode": "pi_relay", "up": True},
        )
        with patch.object(profiles, "menu", return_value=set(self.root.pages)):
            self.root.dashboard((Mock(host="192.168.31.1", https=False), data))
        self.root.show("WAN settings")
        self.root.update()

    def test_each_page_fits_and_remembers_last_tab(self):
        root = self.root
        nav = root.navigation
        self.assertCountEqual(root.links, root.pages)
        for size in ("870x600", "1250x850"):
            root.geometry(size)
            for group, titles in nav.groups.items():
                nav.select(titles[-1])
                root.update()
                self.assertEqual(nav.last[group], titles[-1])
                for title in titles:
                    link = root.links[title]
                    self.assertTrue(link.winfo_ismapped())
                    self.assertLessEqual(link.winfo_x()+link.winfo_width(), nav.sub.winfo_width())
        root.show("WAN settings")
        nav.tabs["Internet"].invoke()
        self.assertEqual(root.current, "WAN settings")

    def test_keyboard_focus_reveals_settings(self):
        root = self.root
        fields = [w for w in descendants(root.body)
                  if isinstance(w, ttk.Entry) and w.winfo_ismapped()]
        for widget in (fields[-1], fields[0]):
            widget.event_generate("<FocusIn>")
            root.update()
            y = widget.winfo_rooty() - root.canvas.winfo_rooty()
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(y + widget.winfo_height(), root.canvas.winfo_height())

    def test_dns_mode_and_theme_preserve_form(self):
        root = self.root
        radios = {w.cget("text"): w for w in descendants(root.body)
                  if isinstance(w, ttk.Radiobutton)}
        self.assertTrue(radios["Manual"].instate(["selected"]))
        def entries():
            return [w.get() for w in descendants(root.body) if isinstance(w, ttk.Entry)]
        self.assertIn("8.8.8.8", entries())
        radios["Automatic"].invoke()
        self.assertNotIn("8.8.8.8", entries())
        root.navigation.toggle()
        self.assertTrue(radios["Automatic"].instate(["selected"]))
        radios["Manual"].invoke()
        self.assertIn("8.8.4.4", entries())
        self.assertFalse(root.r.api.called)

    def test_wan_names_are_display_only(self):
        root = self.root
        for key, name in (("WAN1", "Fiber"), ("WAN2", "Cable")):
            profiles.name_wan(root.r.host, key, name)
        root._wan_text = profiles.wan_formatter(root.r.host)
        panel = app.panel(root.body)
        first = "Prefer WAN1, WAN2 backup"
        second = "Prefer WAN2, WAN1 backup"
        var = app.field(panel, "Routing mode", first, [first, second])
        combo = next(w for w in descendants(panel) if isinstance(w, ttk.Combobox))
        self.assertEqual(combo.get(), "Prefer WAN1 · Fiber, WAN2 · Cable backup")
        combo.current(1)
        combo.event_generate("<<ComboboxSelected>>")
        self.assertEqual(var.get(), second)
        var.set(first)
        self.assertEqual(combo.current(), 0)
        self.assertFalse(root.r.api.called)

    def test_icon_controls(self):
        root = self.root
        if root.tk.call("tk", "windowingsystem") != "win32":
            self.skipTest("Windows glyphs")
        root.navigation.select("Internet")
        root.update()
        target = root.links["WAN settings"]
        self.assertEqual(target.description, "WAN settings")
        self.assertEqual(len(target.cget("text")), 1)
        positions = [(root.links[t].winfo_x(), root.links[t].winfo_width())
                     for t in root.navigation.groups["Internet"]]
        target.invoke()
        root.update()
        self.assertEqual(root.titlebar.cget("text"), "WAN settings")
        self.assertEqual(positions, [(root.links[t].winfo_x(), root.links[t].winfo_width())
                                     for t in root.navigation.groups["Internet"]])
        self.assertEqual(len(set(w for _, w in positions)), 1)
        self.assertTrue(any(getattr(w,"description","") == "Refresh" for w in descendants(root.toolbar)))
