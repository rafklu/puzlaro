"""Start the server: `python -m app`."""

import asyncio
import contextlib
import logging
import os
import socket
import sys
from pathlib import Path

import uvicorn

from app.brain import Brain
from app.certs import CertStore
from app.front import start_front
from app.gate import Gate
from app.main import create_app
from app.requests import MAX_BODY
from app.storage import Storage
from app.texts import text


def _local_socket() -> socket.socket:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    return sock


async def serve(data: Path, host: str | None, port: int, started=None, ask_database: bool = True) -> None:
    """Run until interrupted. `started(server, port)` is called once the port is open."""
    certs = CertStore(data / "certs")
    plain, secure = _local_socket(), _local_socket()
    plain_port, secure_port = plain.getsockname()[1], secure.getsockname()[1]
    app = create_app(certs, Brain(Storage(data)), lambda: gate.last_host, ask_database)
    gate = Gate(app, certs, lambda: secure_port)
    server = uvicorn.Server(
        uvicorn.Config(
            gate,
            ws_max_size=MAX_BODY,
            log_level="warning",
            # Every connection comes from the front port, so forwarded headers
            # would be taken from the client, not from a trusted proxy.
            proxy_headers=False,
            timeout_graceful_shutdown=2,
        )
    )
    front: list[asyncio.Server] = []

    async def open_front() -> None:
        while not server.started:
            await asyncio.sleep(0.02)
        front.extend(
            await start_front(
                host, port, plain_port, secure_port, certs.ssl_context, lambda: certs.ready
            )
        )
        if started:
            started(server, front[0].sockets[0].getsockname()[1])

    opening = asyncio.create_task(open_front())
    # If the port is taken, stop the application instead of running unreachable.
    opening.add_done_callback(
        lambda task: setattr(server, "should_exit", True)
        if not task.cancelled() and task.exception()
        else None
    )
    try:
        await server.serve(sockets=[plain, secure])
        if opening.done():
            opening.result()
    finally:
        opening.cancel()
        for listener in front:
            listener.close()


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", stream=sys.stdout)
    logging.getLogger("puzlaro").setLevel(logging.INFO)

    data = Path(os.environ.get("DATA_DIR", "data"))
    port = int(os.environ.get("PORT", "8080"))
    ask_database = os.environ.get("BARCODE_LOOKUP", "on").lower() not in ("off", "0", "no", "false")

    def started(_server, actual_port: int) -> None:
        print(text("log.started", port=str(actual_port)), flush=True)

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(data, os.environ.get("BIND") or None, port, started, ask_database))


if __name__ == "__main__":
    main()
