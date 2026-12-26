"""Decides what to do with a request based on the address it was opened with.

The container does not know its own address, so it learns it from the Host
header: prepares a certificate for it and redirects from HTTP to HTTPS.
"""

import html
import ipaddress
import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.certs import CertStore, HostNotAllowed
from app.texts import text

log = logging.getLogger("puzlaro")

_HOST = re.compile(r"^(?:\[(?P<v6>[0-9a-fA-F:.]+)\]|(?P<name>[A-Za-z0-9.-]{1,253}))(?::(?P<port>\d{1,5}))?$")

PAGE = (Path(__file__).parent / "refused.html").read_text(encoding="utf-8")

# What a page with a sheet of text looks like. It is the same for everyone and says nothing about us,
# so the page about a wrong address may use it too.
LOOK = {
    "/base.css",
    "/help.css",
    "/fonts/rubik-latin-400-normal.woff2",
    "/fonts/rubik-latin-500-normal.woff2",
    "/fonts/rubik-latin-ext-400-normal.woff2",
    "/fonts/rubik-latin-ext-500-normal.woff2",
    "/sheet.js",
    "/back.js",
    "/shape.js",
    "/store.js",
}

# Available over plain HTTP, so the certificate can be installed before the warning.
OPEN_PATHS = LOOK | {"/trust.html", "/trust.js", "/i18n.js", "/i18n/pl.json", "/puzlaro-ca.crt"}


def split_host(header: str) -> tuple[str, str]:
    """`Host` header -> (address, ":port" or ""). Raises ValueError when malformed."""
    match = _HOST.match(header.strip())
    if not match:
        raise ValueError(header)
    port = f":{match['port']}" if match["port"] else ""
    if match["v6"]:
        return str(ipaddress.IPv6Address(match["v6"])), port
    name = match["name"].lower().rstrip(".")
    if not name or any(not label or len(label) > 63 for label in name.split(".")):
        raise ValueError(header)
    if re.fullmatch(r"[\d.]+", name):
        name = str(ipaddress.IPv4Address(name))
    return name, port


def is_loopback(host: str) -> bool:
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def link(host: str, port: str) -> str:
    return f"https://[{host}]{port}" if ":" in host else f"https://{host}{port}"


class Gate:
    def __init__(
        self,
        app: ASGIApp,
        certs: CertStore,
        secure_port: Callable[[], int],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.app = app
        self.certs = certs
        self.secure_port = secure_port
        self.now = now
        self.last_host: str | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        secure = scope["server"][1] == self.secure_port()
        is_http = scope["type"] == "http"
        scope["scheme"] = ("https" if secure else "http") if is_http else ("wss" if secure else "ws")

        header = dict(scope["headers"]).get(b"host", b"").decode("latin-1")
        try:
            host, port = split_host(header)
        except ValueError:
            await self._refuse(scope, receive, send, header, "")
            return

        if self._is_foreign_origin(scope, host, port):
            # Another website open in the same browser must not play our game.
            if is_http:
                await PlainTextResponse("", 403)(scope, receive, send)
            else:
                await send({"type": "websocket.close", "code": 1008})
            return

        if not is_loopback(host):
            try:
                if self.certs.ensure(host, self.now()):
                    log.info(text("log.certificate", hosts=", ".join(self.certs.hosts)))
                self.last_host = host
            except HostNotAllowed:
                await self._refuse(scope, receive, send, host, port)
                return
            if not secure and scope["path"] not in OPEN_PATHS:
                if not is_http:
                    await send({"type": "websocket.close", "code": 1008})
                    return
                target = link(host, port) + scope["raw_path"].decode("latin-1")
                if scope["query_string"]:
                    target += "?" + scope["query_string"].decode("latin-1")
                response = RedirectResponse(target, 307, {"Cache-Control": "no-store"})
                await response(scope, receive, send)
                return

        await self.app(scope, receive, send)

    @staticmethod
    def _is_foreign_origin(scope: Scope, host: str, port: str) -> bool:
        if scope["type"] == "http" and scope["method"] in ("GET", "HEAD"):
            return False
        origin = dict(scope["headers"]).get(b"origin")
        if origin is None:
            return False
        try:
            _, separator, address = origin.decode("latin-1").partition("://")
            return not separator or split_host(address) != (host, port)
        except ValueError:
            return True

    async def _refuse(self, scope: Scope, receive: Receive, send: Send, host: str, port: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["method"] in ("GET", "HEAD") and scope["path"] in LOOK:
            await self.app(scope, receive, send)
            return
        known = [link(host, port) for host in self.certs.hosts]
        best = link(self.last_host, port) if self.last_host else known[-1] if known else None
        listed = "".join(f"<li>{html.escape(address)}</li>" for address in known)
        parts = {
            "title": html.escape(text("refused.title")),
            "body": html.escape(text("refused.body", host=host)),
            "addresses": f"<h2>{html.escape(text('refused.known'))}</h2><ul>{listed}</ul>" if known else "",
            "button": (
                f'<a class="piece" data-place="big" data-tone="blue" href="{html.escape(best)}/">'
                f"{html.escape(text('refused.open'))}</a>"
                if best
                else ""
            ),
        }
        page = re.sub(r"{{(\w+)}}", lambda match: parts[match[1]], PAGE)
        await HTMLResponse(page, 400, {"Cache-Control": "no-store"})(scope, receive, send)
