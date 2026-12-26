"""The web application. Stage A: connectivity probe, no game yet."""

import asyncio
import json
import logging
import mimetypes
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.certs import CertStore
from app.texts import WEB

log = logging.getLogger("puzlaro")

# Windows can report .js as text/plain, which blocks ES modules.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/manifest+json", ".webmanifest")

SSE_KEEPALIVE = 15
MAX_STREAMS = 50
MAX_BODY = 8 * 1024

# After an update the browser must not mix old and new files.
REVALIDATE = {"Cache-Control": "no-cache"}

ClientId = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{8,64}$")]


class WebFiles(StaticFiles):
    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.update(REVALIDATE)
        return response


async def _small_json(request: Request) -> dict:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise HTTPException(413)
    try:
        data = json.loads(body)
    except ValueError:
        raise HTTPException(400) from None
    if not isinstance(data, dict):
        raise HTTPException(400)
    return data


def create_app(certs: CertStore) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    streams: dict[str, asyncio.Queue[str]] = {}

    @app.get("/")
    async def start() -> FileResponse:
        return FileResponse(WEB / "probe.html", headers=REVALIDATE)

    @app.get("/puzlaro-ca.crt")
    async def ca_certificate() -> Response:
        if not certs.ready:
            raise HTTPException(404)
        return Response(certs.ca_der(), media_type="application/x-x509-ca-cert")

    @app.websocket("/ws")
    async def echo_socket(socket: WebSocket) -> None:
        await socket.accept()
        try:
            while True:
                await socket.send_text(await socket.receive_text())
        except WebSocketDisconnect:
            pass

    @app.get("/sse/{client}")
    async def events(client: ClientId) -> StreamingResponse:
        if len(streams) >= MAX_STREAMS and client not in streams:
            raise HTTPException(503)
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        streams[client] = queue

        async def stream():
            try:
                yield ": ok\n\n"
                while True:
                    try:
                        message = await asyncio.wait_for(queue.get(), SSE_KEEPALIVE)
                        yield f"data: {message}\n\n"
                    except TimeoutError:
                        yield ": ok\n\n"
            finally:
                if streams.get(client) is queue:
                    del streams[client]

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    @app.post("/send/{client}", status_code=204)
    async def send(client: ClientId, request: Request) -> None:
        message = await _small_json(request)
        queue = streams.get(client)
        if queue is None:
            raise HTTPException(404)
        try:
            queue.put_nowait(json.dumps(message))
        except asyncio.QueueFull:
            raise HTTPException(429) from None

    @app.post("/report", status_code=204)
    async def report(request: Request) -> None:
        # json.dumps escapes line breaks, so a report cannot forge log lines.
        log.info("PROBE %s", json.dumps(await _small_json(request), ensure_ascii=True))

    app.mount("/", WebFiles(directory=WEB))
    return app
