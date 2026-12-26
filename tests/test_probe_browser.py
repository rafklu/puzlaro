"""The probe page in Chromium with a fake camera. Says nothing about real phones."""

import logging

from playwright.sync_api import expect

NAME = "puzlaro.local"


def test_all_four_probes_pass_over_https(run_server, browser, caplog):
    caplog.set_level(logging.INFO, "puzlaro")
    port = run_server()
    page = browser.new_context(ignore_https_errors=True).new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    page.goto(f"http://{NAME}:{port}/probe.html")
    assert page.url == f"https://{NAME}:{port}/probe.html"

    def probe(name):
        return page.locator(f"#probe-{name}")

    expect(probe("websocket")).to_have_text("działa")
    expect(probe("sse")).to_have_text("działa")

    page.click("#try-camera")
    expect(page.locator("body")).to_have_attribute("data-camera", "live")
    expect(page.locator("#big")).to_contain_text(" x ")
    expect(probe("camera")).to_have_text("działa", timeout=9000)

    page.click("#try-sound")
    page.click("#heard-2")
    expect(probe("sound")).to_have_text("działa")

    page.wait_for_timeout(1000)
    assert '"sound": {"status": "ok"' in caplog.messages[-1]
    assert errors == []

    page.click("#trust")
    expect(page.locator("h1")).to_have_text("Zaufaj temu serwerowi")
    with page.expect_download() as download:
        page.click("#download")
    assert download.value.suggested_filename == "puzlaro-ca.crt"
    page.click("#back")  # one screen up, not to the beginning
    expect(probe("websocket")).to_have_text("działa")


def test_failed_websocket_does_not_stop_the_other_channel(run_server, browser):
    """What iPhone is expected to do: no WebSocket, SSE works."""
    port = run_server()
    page = browser.new_context(ignore_https_errors=True).new_page()
    page.route_web_socket("**/probe/ws", lambda socket: socket.close())
    page.goto(f"http://{NAME}:{port}/probe.html")
    expect(page.locator("#probe-websocket")).to_have_text("nie działa")
    expect(page.locator("#probe-sse")).to_have_text("działa")
