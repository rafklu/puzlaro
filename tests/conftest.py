import asyncio
import threading

import pytest

from app.__main__ import serve


@pytest.fixture
def run_server(tmp_path):
    """Starts the real server on a free port and returns the port number."""
    running = []

    def start() -> int:
        ready = threading.Event()
        info = {}

        def started(server, port):
            info.update(server=server, port=port)
            ready.set()

        thread = threading.Thread(
            target=lambda: asyncio.run(serve(tmp_path, "127.0.0.1", 0, started)), daemon=True
        )
        thread.start()
        assert ready.wait(10), "serwer nie wystartował"
        running.append((info["server"], thread))
        return info["port"]

    yield start
    for server, thread in running:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive(), "serwer się nie zatrzymał"
