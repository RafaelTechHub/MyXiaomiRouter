"""Optional offline responsive checks. Requires Playwright and Microsoft Edge."""

from playwright.sync_api import sync_playwright
from test_lan import Browser, URL, s
from flask import render_template, g


def check():
    t = Browser()
    t.setUp()
    try:
        run(t)
    finally:
        t.doCleanups()


def run(t):
    t.data[s.STATUS]["wan"] = {"downspeed": 15000000, "upspeed": 2750000}
    t.post("pair", code="sample")
    login = t.get()
    t.post("connect", host="192.168.31.1", password="dummy")
    dash = t.get()
    with t.app.test_request_context("/settings", base_url=URL):
        g.nonce = "test"
        manage = render_template(
            "manage.html",
            host="192.168.31.1",
            sections=[
                ("Dashboard", ["Overview", "Devices"]),
                (
                    "Internet",
                    ["Internet", "WAN settings", "Multi-WAN", "DNS benchmark"],
                ),
            ],
            current="Overview",
            content="<section><h2>Network health</h2></section>",
            files=[],
            csrf="test",
        )
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for w in [320, 390, 1280]:
            page.set_viewport_size(dict(width=w, height=815))
            for key, html in [
                ("login", login),
                ("dashboard", dash),
                ("manage", manage),
            ]:
                page.goto("about:blank")
                page.set_content(html)
                assert not errors, errors
                print(
                    w,
                    key,
                    page.locator("svg.symbol").count(),
                    page.evaluate("document.documentElement.scrollWidth"),
                )
                support = page.get_by_role("link", name="Buy me a coffee")
                assert support.count() == 1 and support.is_visible()
                assert support.get_attribute("href") == "https://buymeacoffee.com/rafaeltechhub"
                assert support.get_attribute("target") == "_blank"
                assert "noreferrer" in support.get_attribute("rel")
                if key == "login":
                    page.get_by_role("button", name="Show password").click(timeout=1200)
                    assert (
                        page.locator("[name=password]").get_attribute("type") == "text"
                    )
                    page.get_by_role("button", name="Hide password").click()
                    assert (
                        page.locator("[name=password]").get_attribute("type")
                        == "password"
                    )
                if key == "dashboard":
                    assert page.locator(".shortcuts a").count() >= 3
                    assert page.locator(".meter:visible").count() == 2
                if key == "manage":
                    assert page.locator("[aria-current=page]").count() == 1
                if w == 390:
                    page.select_option("#appearance", "dark")
                    assert page.locator("html").get_attribute("data-theme") == "dark"
                assert page.evaluate("document.documentElement.scrollWidth") <= w
        browser.close()


if __name__ == "__main__":
    check()
