"""One public port for both HTTP and HTTPS.

A TLS connection always starts with byte 0x16, which no HTTP request does.
The front port reads that byte and passes the connection on:

    HTTP   -> application (plain port)
    HTTPS  -> TLS termination -> application (secure port)

The application tells the two apart by the port the connection came in on.
"""

import asyncio
import contextlib
import ssl

TLS_HANDSHAKE = b"\x16"
FIRST_BYTE_TIMEOUT = 30
CHUNK = 64 * 1024


async def _copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while data := await reader.read(CHUNK):
        writer.write(data)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()
    else:
        writer.close()


async def _pipe(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, port: int, head: bytes = b""
) -> None:
    try:
        target_reader, target_writer = await asyncio.open_connection("127.0.0.1", port)
    except OSError:
        writer.close()
        return
    target_writer.write(head)
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(_copy(reader, target_writer))
            group.create_task(_copy(target_reader, writer))
    except* (OSError, RuntimeError):
        pass  # one of the sides disconnected
    finally:
        target_writer.close()
        writer.close()


async def start_front(
    host: str | None,
    port: int,
    plain_port: int,
    secure_port: int,
    context: ssl.SSLContext,
    tls_ready,
) -> list[asyncio.Server]:
    """Open the public port. `tls_ready()` says whether a certificate exists yet."""

    async def on_tls(reader, writer):
        await _pipe(reader, writer, secure_port)

    tls_server = await asyncio.start_server(on_tls, "127.0.0.1", 0, ssl=context)
    tls_port = tls_server.sockets[0].getsockname()[1]

    async def on_connection(reader, writer):
        head = b""
        with contextlib.suppress(OSError, TimeoutError):
            head = await asyncio.wait_for(reader.read(1), FIRST_BYTE_TIMEOUT)
        if not head or (head == TLS_HANDSHAKE and not tls_ready()):
            # No certificate before the first HTTP visit: the browser falls back to HTTP.
            writer.close()
            return
        await _pipe(reader, writer, tls_port if head == TLS_HANDSHAKE else plain_port, head)

    front = await asyncio.start_server(on_connection, host, port)
    return [front, tls_server]
