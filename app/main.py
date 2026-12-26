"""The web application: pages, both device channels and the invitation."""

import asyncio
import io
import json
import logging
import mimetypes
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

import segno
from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app import lookup, probe
from app.brain import Brain, UnknownPhoto
from app.certs import CertStore, HostNotAllowed, is_local
from app.gate import is_loopback, link, split_host
from app.hub import Connection, Hub, TooManyConnections
from app.photos import placed
from app.puzzles import FOREVER, Puzzles
from app.requests import ID_PATTERN, SSE_HEADERS, ClientId, free_space, small_json, uploaded_jpeg
from app.texts import WEB

log = logging.getLogger("puzlaro")

# Windows can report .js as text/plain, which blocks ES modules.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/wasm", ".wasm")

SSE_KEEPALIVE = 10
TICK = 0.2
MAX_PHOTO = 40 * 1024 * 1024

# After an update the browser must not mix old and new files.
REVALIDATE = {"Cache-Control": "no-cache"}
NO_STORE = {"Cache-Control": "no-store"}


class WebFiles(StaticFiles):
    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.update(REVALIDATE)
        return response


def wall_clock() -> int:
    return time.time_ns() // 1_000_000


def create_app(
    certs: CertStore,
    brain: Brain,
    last_host: Callable[[], str | None] = lambda: None,
    ask_database: bool = True,
) -> FastAPI:
    """`ask_database`: whether barcodes may be looked up on the internet."""
    puzzles = Puzzles(brain, wall_clock)
    hub = Hub(brain, wall_clock, puzzles.describe, lambda: free_space(brain.storage.games))
    streams: dict[str, Connection] = {}
    typed_host: str | None = None  # given by hand on the computer with the container

    async def keep_ticking() -> None:
        while True:
            await asyncio.sleep(TICK)
            try:
                hub.tick()
            except Exception:
                log.exception("Tick failed")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        ticking = asyncio.create_task(keep_ticking())
        yield
        ticking.cancel()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.include_router(probe.create_router())
    app.include_router(puzzles.create_router(hub.changed))
    app.include_router(lookup.create_router(ask_database))

    @app.get("/")
    async def start() -> FileResponse:
        return FileResponse(WEB / "index.html", headers=REVALIDATE)

    @app.get("/puzlaro-ca.crt")
    async def ca_certificate() -> Response:
        if not certs.ready:
            raise HTTPException(404)
        return Response(certs.ca_der(), media_type="application/x-x509-ca-cert")

    @app.websocket("/ws")
    async def device_socket(socket: WebSocket) -> None:
        try:
            connection = hub.connect()
        except TooManyConnections:
            await socket.close(1013)
            return
        await socket.accept()

        async def deliver() -> None:
            while (message := await connection.next()) is not None:
                await socket.send_text(json.dumps(message))
            await socket.close()

        delivering = asyncio.create_task(deliver())
        try:
            while True:
                hub.receive(connection, json.loads(await socket.receive_text()))
        except (WebSocketDisconnect, ValueError, KeyError, RuntimeError):
            pass
        finally:
            hub.disconnect(connection)
            delivering.cancel()

    @app.get("/sse/{client}")
    async def device_stream(client: ClientId) -> StreamingResponse:
        if client in streams:
            hub.disconnect(streams.pop(client))
        try:
            connection = hub.connect()
        except TooManyConnections:
            raise HTTPException(503) from None
        streams[client] = connection

        async def stream():
            try:
                yield ": ok\n\n"
                while True:
                    try:
                        message = await connection.next(SSE_KEEPALIVE)
                    except TimeoutError:
                        yield ": ok\n\n"
                        continue
                    if message is None:
                        return
                    yield f"data: {json.dumps(message)}\n\n"
            finally:
                hub.disconnect(connection)
                if streams.get(client) is connection:
                    del streams[client]

        return StreamingResponse(stream(), headers=SSE_HEADERS)

    @app.post("/send/{client}", status_code=204)
    async def device_message(client: ClientId, request: Request) -> None:
        message = await small_json(request)
        connection = streams.get(client)
        if connection is None:
            raise HTTPException(404)
        hub.receive(connection, message)

    @app.post("/photos/{game}/{number}", status_code=204)
    async def upload_photo(
        game: str,
        number: int,
        request: Request,
        id: Annotated[str, Query(pattern=ID_PATTERN)],
        device: Annotated[str, Query(pattern=ID_PATTERN)],
        at: Annotated[int, Query(ge=0, lt=10**14)],
        width: Annotated[int, Query(ge=1, le=20_000)],
        height: Annotated[int, Query(ge=1, le=20_000)],
        markers: Annotated[str | None, Query(max_length=400)] = None,
    ) -> None:
        """A photo as the body of the request. Sending it again changes nothing. `markers`: where the
        phone sees the corners of the mat."""
        try:
            folder = brain.photo_folder(game, number, device)
        except UnknownPhoto:
            raise HTTPException(404) from None
        if folder is None:
            return
        async with uploaded_jpeg(request, folder, MAX_PHOTO) as (upload, size):
            brain.add_photo(
                game, number, id, device, at, wall_clock(), upload,
                width=width, height=height, bytes=size, **placed(markers),
            )  # fmt: skip
        hub.changed()

    @app.post("/games/{game}/result", status_code=204)
    async def upload_result(
        game: str,
        request: Request,
        id: Annotated[str, Query(pattern=ID_PATTERN)],
        device: Annotated[str, Query(pattern=ID_PATTERN)],
        at: Annotated[int, Query(ge=0, lt=10**14)],
        width: Annotated[int, Query(ge=1, le=20_000)],
        height: Annotated[int, Query(ge=1, le=20_000)],
    ) -> None:
        """A photo of what we made, from any device. Sending it again changes nothing."""
        try:
            folder = brain.result_folder(game, id)
        except UnknownPhoto:
            raise HTTPException(404) from None
        if folder is None:
            return
        async with uploaded_jpeg(request, folder, MAX_PHOTO) as (upload, size):
            brain.add_result(
                game, id, device, at, wall_clock(), upload, width=width, height=height, bytes=size
            )
        hub.changed()

    @app.get("/games/{game}/result.jpg")
    async def result(game: str) -> FileResponse:
        photo = brain.result_file(game)
        if photo is None or not photo.is_file():
            raise HTTPException(404)
        return FileResponse(photo, media_type="image/jpeg", headers=FOREVER)

    def invitation(request: Request) -> str | None:
        """Address for guests. A phone cannot open `localhost`, so use a known one instead."""
        host, port = split_host(request.headers["host"])
        if not is_loopback(host):
            return link(host, port)
        known = typed_host or last_host() or (certs.hosts[-1] if certs.hosts else None)
        return link(known, port) if known else None

    @app.get("/invitation")
    async def invitation_address(request: Request, response: Response) -> dict:
        response.headers.update(NO_STORE)
        host, _ = split_host(request.headers["host"])
        return {"url": invitation(request), "editable": is_loopback(host)}

    @app.post("/invitation")
    async def set_invitation_address(request: Request) -> dict:
        nonlocal typed_host
        own_host, port = split_host(request.headers["host"])
        if not is_loopback(own_host):
            raise HTTPException(403)
        try:
            host, _ = split_host(str((await small_json(request)).get("address", "")))
            if is_loopback(host) or not (is_local(host) or host in certs.hosts):
                raise ValueError
            certs.ensure(host, datetime.now(UTC))
        except (ValueError, HostNotAllowed):
            raise HTTPException(422) from None
        typed_host = host
        return {"url": link(host, port), "editable": True}

    @app.get("/invitation.svg")
    async def invitation_code(request: Request, url: str = "") -> Response:
        # `url` only picks one of our own addresses, it never becomes arbitrary text.
        _, port = split_host(request.headers["host"])
        allowed = {link(host, port) for host in certs.hosts}
        target = url if url in allowed else invitation(request)
        if target is None:
            raise HTTPException(404)
        picture = io.BytesIO()
        segno.make(target + "/", error="m", micro=False).save(
            picture, kind="svg", border=4, light="#fff", omitsize=True, xmldecl=False
        )
        return Response(picture.getvalue(), media_type="image/svg+xml", headers=NO_STORE)

    app.mount("/", WebFiles(directory=WEB))
    return app
