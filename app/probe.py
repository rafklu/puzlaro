"""Echo channels used by the connectivity probe page. Not part of the game."""

import asyncio
import json
import logging

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.requests import SSE_HEADERS, ClientId, small_json

log = logging.getLogger("puzlaro")

KEEPALIVE = 15
MAX_STREAMS = 50


def create_router() -> APIRouter:
    router = APIRouter(prefix="/probe")
    streams: dict[str, asyncio.Queue[str]] = {}

    @router.websocket("/ws")
    async def echo_socket(socket: WebSocket) -> None:
        await socket.accept()
        try:
            while True:
                await socket.send_text(await socket.receive_text())
        except WebSocketDisconnect:
            pass

    @router.get("/sse/{client}")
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
                        message = await asyncio.wait_for(queue.get(), KEEPALIVE)
                        yield f"data: {message}\n\n"
                    except TimeoutError:
                        yield ": ok\n\n"
            finally:
                if streams.get(client) is queue:
                    del streams[client]

        return StreamingResponse(stream(), headers=SSE_HEADERS)

    @router.post("/send/{client}", status_code=204)
    async def send(client: ClientId, request: Request) -> None:
        message = await small_json(request)
        queue = streams.get(client)
        if queue is None:
            raise HTTPException(404)
        try:
            queue.put_nowait(json.dumps(message))
        except asyncio.QueueFull:
            raise HTTPException(429) from None

    @router.post("/report", status_code=204)
    async def report(request: Request) -> None:
        # json.dumps escapes line breaks, so a report cannot forge log lines.
        log.info("PROBE %s", json.dumps(await small_json(request), ensure_ascii=True))

    return router
