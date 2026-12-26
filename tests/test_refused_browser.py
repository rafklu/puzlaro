"""The page about an address without a certificate, in Chromium."""

import re

import httpx
from conftest import NAME, WRONG
from playwright.sync_api import expect


def test_wrong_address_leads_to_the_right_one(run_server, browser):
    port = run_server()
    httpx.get(f"http://localhost:{port}/", headers={"Host": f"{NAME}:{port}"})  # the first name is learnt
    context = browser.new_context(viewport={"width": 390, "height": 760}, ignore_https_errors=True)
    page = context.new_page()
    errors, failed = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: failed.append(response.url) if response.status >= 400 else None)
    page.goto(f"http://{WRONG}:{port}/?shelf")
    expect(page.locator("h1")).to_have_text("Ten adres nie jest obsługiwany")
    expect(page.locator("#text p")).to_contain_text(WRONG)
    expect(page.locator("#text li")).to_have_text([f"https://{NAME}:{port}"])
    expect(page.locator("#face")).to_have_attribute("d", re.compile("^M"))  # the look of the other pages
    assert page.evaluate("document.fonts.check('500 17px Rubik')")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert [url for url in failed if "favicon" not in url] == [f"http://{WRONG}:{port}/?shelf"]
    expect(page.locator(".piece")).to_have_text("Otwórz właściwy adres")
    expect(page.locator(".piece")).to_be_in_viewport(ratio=1)
    page.click(".piece")
    expect(page.locator("body")).to_have_attribute("data-view", "join")
    assert page.url == f"https://{NAME}:{port}/"
    assert errors == []
    context.close()


def test_nothing_else_opens_at_a_wrong_address(run_server):
    port = run_server()
    httpx.get(f"http://localhost:{port}/", headers={"Host": f"{NAME}:{port}"})
    for path in ("/shelf", "/app.js", "/invitation", "/puzlaro-ca.crt", "/games/2026-12-01_1000/result.jpg"):
        assert httpx.get(f"http://localhost:{port}{path}", headers={"Host": WRONG}).status_code == 400, path
