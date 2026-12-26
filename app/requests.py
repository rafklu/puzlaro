"""Small helpers shared by the HTTP endpoints."""

import json
from typing import Annotated

from fastapi import HTTPException, Path, Request

MAX_BODY = 64 * 1024
SSE_HEADERS = {"Content-Type": "text/event-stream", "Cache-Control": "no-store"}

ID_PATTERN = r"^[A-Za-z0-9-]{8,64}$"
ClientId = Annotated[str, Path(pattern=ID_PATTERN)]


async def small_json(request: Request) -> dict:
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
