import unittest
from unittest.mock import Mock

import wifi_wps as wps
from web_controls import UI, Node, Renderer

FORM = '<form method="POST" action="/cgi-bin/luci/;stok=test/api/xqnetwork/wps_pbc"><button>WPS</button></form>'


class Pairing(unittest.TestCase):
    def setUp(self):
        self.r = Mock(prefix="/;stok=test")
        self.r.request.return_value = FORM

    def test_advertised(self):
        option = wps.detect(self.r)
        self.r.api.assert_not_called()
        wps.start(self.r, option)
        self.assertEqual(self.r.request.call_count, 2)
        self.r.api.assert_called_once_with("xqnetwork/wps_pbc", {})

    def test_hidden_mode(self):
        self.r.request.return_value = FORM.replace("wps_pbc", "wps").replace(
            "<button>", '<input name="mode" type="hidden" value="pbc"><button>'
        )
        wps.start(self.r, wps.detect(self.r))
        self.r.api.assert_called_once_with("xqnetwork/wps", {"mode": "pbc"})

    def test_no_guessing(self):
        for page in (
            "WPS",
            "<!--" + FORM + "-->",
            "<template>" + FORM + "</template>",
            FORM.replace("wps_pbc", "wps"),
            FORM.replace("wps_pbc", "wps_pin"),
            FORM.replace('"/cgi', '"https://example.invalid/cgi'),
            FORM.replace("test", "other"),
            FORM.replace("POST", "GET"),
            FORM.replace("<button>", "<button disabled>"),
            FORM.replace("<button>", '<input name="pin"><button>'),
            FORM.replace("wps_pbc", "wps_pbc?other=1"),
        ):
            with self.subTest(page=page):
                self.r.request.return_value = page
                self.assertIsNone(wps.detect(self.r))
        self.r.api.assert_not_called()

    def test_changed(self):
        option = wps.detect(self.r)
        self.r.request.return_value = ""
        with self.assertRaises(ValueError):
            wps.start(self.r, option)
        self.r.api.assert_not_called()

    def test_confirmation(self):
        app = Mock(busy=False, r=self.r)
        app.ui = UI(app)
        card = app.card.return_value = Node()
        app.run.side_effect = lambda job, done, msg: done(job())
        wps.render(app)
        renderer = Renderer(False)
        self.assertIn("Start WPS pairing", renderer.node(card))
        button = next(
            x
            for x in renderer.actions.values()
            if x.props["text"] == "Start WPS pairing"
        )
        app.dialog.return_value = False
        button.props["command"]()
        self.r.api.assert_not_called()
        app.dialog.return_value = True
        button.props["command"]()
        self.r.api.assert_called_once()
        self.assertIn("accepted", Renderer(False).node(card))
