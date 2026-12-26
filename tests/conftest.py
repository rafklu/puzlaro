import asyncio
import os
import threading

import pytest
from playwright.sync_api import Error, sync_playwright

from app.__main__ import serve

NAME = "puzlaro.local"
COUNT_SOUNDS = """
window.tones = 0;
const original = AudioContext.prototype.createOscillator;
AudioContext.prototype.createOscillator = function () { window.tones++; return original.call(this); };
"""


class Runner:
    """Starts and stops the real server. Calling it returns the port number."""

    def __init__(self, data):
        self.data = data
        self.running = []

    def another(self) -> int:
        """A second brain with its own data."""
        self.data = self.data / "another"
        return self()

    def __call__(self, port: int = 0) -> int:
        ready = threading.Event()
        info = {}

        def started(server, port):
            info.update(server=server, port=port)
            ready.set()

        thread = threading.Thread(
            target=lambda: asyncio.run(serve(self.data, "127.0.0.1", port, started)), daemon=True
        )
        thread.start()
        assert ready.wait(10), "server did not start"
        self.running.append((info["server"], thread))
        return info["port"]

    def stop(self) -> None:
        for server, thread in self.running:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive(), "server did not stop"
        self.running.clear()


@pytest.fixture
def run_server(tmp_path):
    runner = Runner(tmp_path)
    yield runner
    runner.stop()


@pytest.fixture(scope="session")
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
            pytest.skip("no Chromium, Chrome or Edge")
        yield browser
        browser.close()


@pytest.fixture
def open_device(browser):
    """Every device has its own storage, like a separate phone."""
    errors = []

    def open_page(port, width=390, height=760, script=""):
        context = browser.new_context(viewport={"width": width, "height": height})
        context.add_init_script(COUNT_SOUNDS + script)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"http://localhost:{port}/")
        return page

    yield open_page
    assert errors == []


def pytest_runtest_logreport(report):
    """GitHub shows this next to the result of the run, also to people without an account."""
    if report.failed and "GITHUB_ACTIONS" in os.environ:
        reason = str(getattr(report.longrepr, "reprcrash", None) or report.longrepr)[-1500:]
        reason = reason.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"\n::error title={report.nodeid} ({report.when})::{reason}")
