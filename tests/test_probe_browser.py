"""The probe page in Chromium with a fake camera. Says nothing about real phones."""

import logging

import pytest
from playwright.sync_api import Error, expect, sync_playwright

NAME = "puzlaro.local"


@pytest.fixture
def browser():
    with sync_playwright() as playwright:
        for channel in (None, "chrome", "msedge"):
            try:
                browser = playwright.chromium.launch(
                    channel=channel,
                    args=[
                        "--use-fake-device-for-media-stream",
                        "--use-fake-ui-for-media-stream",
                        f"--host-resolver-rules=MAP {NAME} 127.0.0.1",
                    ],
                )
                break
            except Error:
                continue
        else:
            pytest.skip("brak Chromium, Chrome i Edge")
        yield browser
        browser.close()


def test_all_four_probes_pass_over_https(run_server, browser, caplog):
    caplog.set_level(logging.INFO, "puzlaro")
    port = run_server()
    page = browser.new_context(ignore_https_errors=True).new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    page.goto(f"http://{NAME}:{port}/")
    assert page.url == f"https://{NAME}:{port}/"

    def probe(name):
        return page.locator(f"[data-probe={name}]")

    expect(probe("websocket")).to_have_attribute("data-status", "ok")
    expect(probe("sse")).to_have_attribute("data-status", "ok")

    page.click("#camera")
    expect(probe("camera")).to_have_attribute("data-status", "ok")
    expect(probe("camera")).to_contain_text(" x ")

    page.click("#sound")
    page.click("[data-heard='2']")
    expect(probe("sound")).to_have_attribute("data-status", "ok")

    page.wait_for_timeout(1000)
    assert '"sound": {"status": "ok"' in caplog.messages[-1]
    assert errors == []

    page.click("text=Zaufaj temu serwerowi")
    expect(page.locator("h1")).to_have_text("Zaufaj temu serwerowi")
    with page.expect_download() as download:
        page.click("text=Pobierz certyfikat")
    assert download.value.suggested_filename == "puzlaro-ca.crt"


def test_failed_websocket_does_not_stop_the_other_channel(run_server, browser):
    """What iPhone is expected to do: no WebSocket, SSE works."""
    port = run_server()
    page = browser.new_context(ignore_https_errors=True).new_page()
    page.route_web_socket("**/ws", lambda socket: socket.close())
    page.goto(f"http://{NAME}:{port}/")
    expect(page.locator("[data-probe=websocket]")).to_have_attribute("data-status", "failed")
    expect(page.locator("[data-probe=sse]")).to_have_attribute("data-status", "ok")
