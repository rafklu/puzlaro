"""Whole server over real sockets: one port, redirect, certificate, both channels."""

import asyncio
import json
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from websockets.asyncio.client import connect as connect_async
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

from app.certs import CertStore
from app.gate import split_host
from app.texts import WEB

HOST = "192.168.1.20"
CLIENT = "abcdef123456"


def get(port, path="/", host=HOST, **kwargs):
    return httpx.get(f"http://127.0.0.1:{port}{path}", headers={"Host": f"{host}:{port}"}, **kwargs)


def trusted(tmp_path) -> ssl.SSLContext:
    return ssl.create_default_context(cadata=CertStore(tmp_path / "certs").ca_der())


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("192.168.1.20:8080", ("192.168.1.20", ":8080")),
        ("Puzlaro.Local", ("puzlaro.local", "")),
        ("[fd00::1]:8080", ("fd00::1", ":8080")),
    ],
)
def test_split_host(header, expected):
    assert split_host(header) == expected


@pytest.mark.parametrize("header", ["", "a b", "x/y", "1.2.3", "[zz]", "a..b", "x\r\ny", "a:b"])
def test_split_host_refuses_garbage(header):
    with pytest.raises(ValueError):
        split_host(header)


def test_first_visit_redirects_to_same_address_and_port(run_server):
    port = run_server()
    response = get(port, "/?a=1")
    assert response.status_code == 307
    assert response.headers["location"] == f"https://{HOST}:{port}/?a=1"


def test_tls_before_first_visit_is_closed(run_server):
    port = run_server()
    with socket.create_connection(("127.0.0.1", port), 5) as raw, pytest.raises(OSError):
        ssl.create_default_context().wrap_socket(raw, server_hostname="localhost")


def test_https_on_the_same_port_with_valid_certificate(run_server, tmp_path):
    port = run_server()
    get(port)
    context = trusted(tmp_path)
    with (
        socket.create_connection(("127.0.0.1", port), 5) as raw,
        context.wrap_socket(raw, server_hostname=HOST) as tls,
    ):
        tls.sendall(f"GET / HTTP/1.1\r\nHost: {HOST}:{port}\r\nConnection: close\r\n\r\n".encode())
        answer = b""
        while chunk := tls.recv(4096):
            answer += chunk
    assert answer.startswith(b"HTTP/1.1 200")
    assert b"/app.js" in answer


def test_certificate_page_works_without_https(run_server, tmp_path):
    port = run_server()
    assert get(port, "/trust.html").status_code == 200
    response = get(port, "/puzlaro-ca.crt")
    assert response.headers["content-type"] == "application/x-x509-ca-cert"
    assert response.content == CertStore(tmp_path / "certs").ca_der()


def test_certificate_page_has_everything_it_needs_without_https(run_server):
    port = run_server()
    waiting, seen = ["/trust.html"], set()
    while waiting:
        path = waiting.pop()
        seen.add(path)
        response = get(port, path)
        assert response.status_code == 200, path
        used = re.findall(r"""(?:src=|href=|from |import |fetch\(|url\()["'](/[^"']+)["']""", response.text)
        # The probe is one screen up, in the app, so it has the certificate already.
        waiting += [p for p in used if p not in seen and not p.endswith((".crt", "/probe.html"))]
    assert {"/trust.js", "/sheet.js", "/shape.js", "/back.js", "/help.css", "/i18n/pl.json"} <= seen
    assert {f"/fonts/{file.name}" for file in (WEB / "fonts").glob("*.woff2")} <= seen


def test_private_keys_are_not_served(run_server):
    port = run_server()
    get(port)
    for path in ("/certs/ca.pem", "/../data/certs/ca.pem", "/%2e%2e/%2e%2e/data/certs/ca.pem"):
        response = get(port, path, host="localhost")
        assert response.status_code == 404
        assert b"PRIVATE" not in response.content


def test_foreign_host_gets_a_page_with_working_address(run_server):
    port = run_server()
    get(port)
    response = get(port, host="evil.example.com")
    assert response.status_code == 400
    assert f"https://{HOST}:{port}" in response.text


def test_localhost_works_over_http(run_server):
    port = run_server()
    response = get(port, host="localhost")
    assert response.status_code == 200


def test_forwarded_header_does_not_bypass_https(run_server):
    port = run_server()
    response = httpx.get(
        f"http://127.0.0.1:{port}/",
        headers={"Host": f"{HOST}:{port}", "X-Forwarded-Proto": "https"},
    )
    assert response.status_code == 307


def test_restart_keeps_the_authority(run_server, tmp_path):
    first = get(run_server(), "/puzlaro-ca.crt").content
    second = get(run_server(), "/puzlaro-ca.crt").content
    assert first == second


def test_websocket_over_tls(run_server, tmp_path):
    port = run_server()
    get(port)

    # Not the threaded client: it reads and writes one TLS 1.3 socket from two threads,
    # which now and then loses the first request before it leaves the client.
    async def talk() -> str:
        raw = socket.create_connection(("127.0.0.1", port), 5)
        async with connect_async(
            f"wss://{HOST}:{port}/probe/ws", sock=raw, ssl=trusted(tmp_path), server_hostname=HOST
        ) as ws:
            await ws.send("raz")
            return await asyncio.wait_for(ws.recv(), 5)

    # In a thread of its own, because the test browser keeps an event loop in this one.
    with ThreadPoolExecutor(1) as executor:
        assert executor.submit(asyncio.run, talk()).result(15) == "raz"


def test_sse_and_post(run_server):
    port = run_server()
    local = {"Host": f"localhost:{port}"}
    base = f"http://127.0.0.1:{port}"
    with httpx.stream("GET", f"{base}/probe/sse/{CLIENT}", headers=local, timeout=5) as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.iter_lines()
        assert next(lines) == ": ok"
        assert httpx.post(f"{base}/probe/send/{CLIENT}", headers=local, json={"id": 7}).status_code == 204
        data = next(line for line in lines if line.startswith("data: "))
    assert json.loads(data.removeprefix("data: ")) == {"id": 7}


def test_post_without_stream_is_reported(run_server):
    port = run_server()
    response = httpx.post(
        f"http://127.0.0.1:{port}/probe/send/{CLIENT}", headers={"Host": "localhost"}, json={}
    )
    assert response.status_code == 404


def test_large_report_is_refused(run_server):
    port = run_server()
    response = httpx.post(
        f"http://127.0.0.1:{port}/probe/report", headers={"Host": "localhost"}, json={"x": "a" * 70000}
    )
    assert response.status_code == 413


def test_foreign_website_cannot_play(run_server):
    port = run_server()
    base = f"127.0.0.1:{port}"
    local = {"Host": f"localhost:{port}"}
    for origin in ("https://evil.example.com", "null", f"http://localhost:{port + 1}"):
        response = httpx.post(
            f"http://{base}/probe/send/{CLIENT}", headers={**local, "Origin": origin}, json={}
        )
        assert response.status_code == 403
        with pytest.raises(InvalidStatus):
            connect(f"ws://{base}/ws", origin=origin)
    with connect(f"ws://{base}/ws", origin=f"http://{base}") as ws:
        ws.send(json.dumps({"type": "hello", "device": CLIENT, "sent": 5}))
        welcome = json.loads(ws.recv(timeout=5))
    assert (welcome["type"], welcome["sent"], welcome["state"]) == ("welcome", 5, None)


def test_invitation_uses_the_address_of_the_visitor(run_server):
    port = run_server()
    get(port)
    assert get(port, "/invitation", host="localhost").json() == {
        "url": f"https://{HOST}:{port}",
        "editable": True,
    }
    code = get(port, "/invitation.svg?url=https://evil.example.com", host="localhost")
    assert code.content.startswith(b"<svg")
    assert code.content == get(port, "/invitation.svg", host="localhost").content


def wait_for(ws, kind):
    while True:
        message = json.loads(ws.recv(timeout=5))
        if message["type"] == kind:
            return message


def test_photo_from_request_to_file(run_server, tmp_path):
    port = run_server()
    base, local = f"http://127.0.0.1:{port}", {"Host": f"localhost:{port}"}
    photo = b"\xff\xd8\xff" + b"x" * 3_000_000
    with connect(f"ws://127.0.0.1:{port}/ws") as ws:
        ws.send(json.dumps({"type": "hello", "device": CLIENT, "roles": ["camera"]}))
        ws.send(json.dumps({"type": "start", "id": "start-01"}))
        request = wait_for(ws, "take_photo")
        assert (request["number"], request["reason"]) == (1, "idle")
        url = f"{base}/photos/{request['game']}/1"
        query = {"id": "photo-01", "device": CLIENT, "at": 1, "width": 3024, "height": 4032}

        def send(url=url, content=photo, **changes):
            return httpx.post(
                url, params=query | changes, content=content, headers=local, timeout=20
            ).status_code

        assert send() == 204
        assert wait_for(ws, "state")["state"]["photos"] == 1
        assert send() == 204  # sent again after a lost answer
        assert send(id="photo-02") == 204  # the same camera, the same request
        assert send(url.removesuffix("1") + "2") == 404
        assert send(f"{base}/photos/2020-01-01_0000/1") == 404
        assert send(id="../../x") == 422
        assert send(device="another-01", content=b"<svg/>") == 415
    folder = tmp_path / "games" / request["game"]
    assert [p.name for p in (folder / "photos").iterdir()] == ["0000_z0001_cisza_kamera-1.jpg"]
    assert (folder / "photos" / "0000_z0001_cisza_kamera-1.jpg").read_bytes() == photo
    log = [json.loads(x) for x in (folder / "events.jsonl").read_text("utf-8").splitlines()]
    assert [e["type"] for e in log] == ["start", "take_photo", "photo"]
    assert (log[-1]["width"], log[-1]["height"], log[-1]["bytes"]) == (3024, 4032, len(photo))


def test_pages_use_only_existing_texts():
    texts = json.loads((WEB / "i18n" / "pl.json").read_text(encoding="utf-8"))
    used = set()
    for file in WEB.glob("*.html"):
        used |= set(re.findall(r'data-i18n="([^"]+)"', file.read_text(encoding="utf-8")))
    for file in WEB.glob("*.js"):
        used |= set(re.findall(r"'((?:probe|detail|trust|app|start|join|remote|say|guest|game|display|role|camera)\.\w+)'", file.read_text(encoding="utf-8")))
    assert used
    assert used <= texts.keys()
