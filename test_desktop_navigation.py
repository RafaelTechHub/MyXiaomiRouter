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

    def test_coffee(self):
        with patch("webbrowser.open_new_tab",return_value=True) as launch:
            control = next(w for w in descendants(self.root.toolbar)
                           if isinstance(w,app.tk.Button) and "Buy me a coffee" in w.cget("text"))
            launch.assert_not_called()
            control.invoke()
            launch.assert_called_once_with("https://buymeacoffee.com/rafaeltechhub")
            self.assertFalse(self.root.r.api.called)

    def test_icon_controls(self):
        root = self.root
        if root.tk.call("tk", "windowingsystem") != "win32":
            self.skipTest("Windows glyphs")
        root.navigation.select("Internet")
        root.update()
        target = root.links["WAN settings"]
        self.assertEqual(target.description, "WAN settings")
        self.assertEqual(len(target.cget("text")), 1)
        target.invoke()
        root.update()
        self.assertEqual(target.cget("text"), "WAN settings")
        self.assertTrue(any(getattr(w,"description","") == "Refresh" for w in descendants(root.toolbar)))
