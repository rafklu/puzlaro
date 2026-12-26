"""Small helpers shared by the HTTP endpoints."""

import asyncio
import contextlib
import json
import os
import shutil
import uuid
from collections.abc import AsyncIterator
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import HTTPException, Path, Request

MAX_BODY = 64 * 1024
SSE_HEADERS = {"Content-Type": "text/event-stream", "Cache-Control": "no-store"}

JPEG = b"\xff\xd8\xff"
# Photos must not take the last space, because the log of the game needs it.
RESERVE = 300 * 1024 * 1024

ID_PATTERN = r"^[A-Za-z0-9-]{8,64}$"
ClientId = Annotated[str, Path(pattern=ID_PATTERN)]


def free_space(folder: FilePath) -> int:
    """In bytes. The folder may not exist yet."""
    while not folder.exists():
        folder = folder.parent
    return shutil.disk_usage(folder).free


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


@contextlib.asynccontextmanager
async def uploaded_jpeg(request: Request, folder: FilePath, limit: int) -> AsyncIterator[tuple[FilePath, int]]:
    """The body of the request as a file on disk, with its size. Move it, or it disappears."""
    folder.mkdir(parents=True, exist_ok=True)
    if free_space(folder) < RESERVE:
        raise HTTPException(507)
    # Unfinished uploads are hidden files, so they never look like photos.
    upload = folder / f".{uuid.uuid4().hex}.part"
    size, head = 0, b""
    try:
        with upload.open("wb") as file:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413)
                if len(head) < len(JPEG):
                    head += chunk[: len(JPEG)]
                file.write(chunk)
            file.flush()
            await asyncio.to_thread(os.fsync, file.fileno())
        if not head.startswith(JPEG):
            raise HTTPException(415)
        yield upload, size
    finally:
        upload.unlink(missing_ok=True)
