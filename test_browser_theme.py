import unittest
from flask import Flask, g, render_template


class Theme(unittest.TestCase):
    def test_picker_and_nonce(self):
        app = Flask(__name__)
        with app.test_request_context("/"):
            g.nonce = "sample"
            for template, data in (
                ("signin.html", {}),
                ("lan.html", {"pair": True}),
                ("lan.html", {"csrf": "testing", "links": []}),
                ("manage.html", {"modal": ("confirm", "Title", "Details")}),
            ):
                with self.subTest(template=template, data=data):
                    page = render_template(template, **data)
                    self.assertEqual(page.count('id="appearance"'), 1)
                    self.assertEqual(
                        page.count("<script"), page.count('<script nonce="sample">')
                    )
                    for theme in ("system", "light", "dark"):
                        self.assertIn('value="' + theme + '"', page)
                    self.assertIn("prefers-color-scheme: dark", page)
                    self.assertIn("localStorage.setItem", page)
