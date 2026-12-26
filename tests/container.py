"""Follows README like a stranger and plays a short game against the real container.

It clones the last commit of this repository, so commit first. The part of README without cloning
needs an image that was built before: docker build -t ghcr.io/rafklu/puzlaro .

    uv run python tests/container.py            the image for this computer
    uv run python tests/container.py linux/arm64

Set PUZLARO_PORT when port 8080 is taken.

Not a pytest file: GitHub runs it for every platform, see .github/workflows/ci.yml.
"""

import asyncio
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

ROOT = Path(__file__).parent.parent
IMAGE = "ghcr.io/rafklu/puzlaro"
HOST = "192.168.1.20"
PORT = int(os.environ.get("PUZLARO_PORT", "8080"))  # as in compose.yml
README = (ROOT / "README.md").read_text("utf-8")
PHOTO = b"\xff\xd8\xff" + os.urandom(2_000_000)


def run(*command, cwd=None, check=True) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and result.returncode:
        raise SystemExit(f"{' '.join(command)}\n{result.stdout}{result.stderr}")
    return (result.stdout + result.stderr).strip()


def readme(command: str, cwd=None) -> None:
    """Runs a command that a stranger copies from README, so it has to be there."""
    assert re.search(rf"^{re.escape(command)}$", README, re.M), f"not in README: {command}"
    run(*command.split(), cwd=cwd)


def step(text: str) -> None:
    print(f"ok: {text}", flush=True)


def wait_until_healthy(seconds=120) -> None:
    for _ in range(seconds):
        status = run("docker", "inspect", "-f", "{{.State.Health.Status}}", "puzlaro", check=False)
        if status == "healthy":
            return
        time.sleep(1)
    raise SystemExit(f"not healthy: {status}\n{run('docker', 'logs', 'puzlaro', check=False)}")


def get(path="/", host=HOST) -> httpx.Response:
    headers = {"Host": f"{host}:{PORT}"}
    return httpx.get(f"http://127.0.0.1:{PORT}{path}", headers=headers, timeout=30)


def secure_socket(authority: bytes) -> tuple[socket.socket, ssl.SSLContext]:
    """A phone that trusts the authority and opens the app under the address of the computer."""
    return (
        socket.create_connection(("127.0.0.1", PORT), 30),
        ssl.create_default_context(cadata=authority),
    )


async def play(authority: bytes, actions) -> list[dict]:
    raw, context = secure_socket(authority)
    url = f"wss://{HOST}:{PORT}/ws"
    async with connect(url, sock=raw, ssl=context, server_hostname=HOST, open_timeout=60) as phone:
        await phone.send(json.dumps({"type": "hello", "device": "phone-0001", "roles": ["camera"]}))
        return await actions(phone)


async def receive(phone, kind: str) -> dict:
    while True:
        message = json.loads(await asyncio.wait_for(phone.recv(), 60))
        if message["type"] == kind:
            return message


async def first_game(phone) -> dict:
    await receive(phone, "welcome")
    await phone.send(json.dumps({"type": "start", "id": "start-01", "utc_offset": 60}))
    game = (await receive(phone, "ack"))["state"]["game"]
    for number in range(3):
        await phone.send(json.dumps({"type": "click", "id": f"click-00{number}", "game": game}))
        await receive(phone, "ack")
    request = await receive(phone, "take_photo")
    query = {"id": "photo-01", "device": "phone-0001", "at": 1, "width": 3024, "height": 4032}
    answer = await asyncio.to_thread(
        httpx.post,
        f"http://127.0.0.1:{PORT}/photos/{game}/{request['number']}",
        params=query,
        content=PHOTO,
        headers={"Host": f"localhost:{PORT}"},
        timeout=60,
    )
    assert answer.status_code == 204, answer.text
    while (state := (await receive(phone, "state"))["state"])["photos"] == 0:
        pass  # sent before the photo arrived
    return state


async def look(phone) -> dict:
    return (await receive(phone, "welcome"))["state"]


def check_state(authority: bytes, when: str) -> None:
    state = asyncio.run(play(authority, look))
    assert (state["count"], state["photos"]) == (3, 1), state
    assert get("/puzlaro-ca.crt").content == authority, "a new authority"
    step(f"the game, the photo and the certificate are still there after {when}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # the logs are in Polish and Windows may use cp1252
    platform = sys.argv[1] if len(sys.argv) > 1 else None
    built_for = run("docker", "image", "inspect", "-f", "{{.Os}}/{{.Architecture}} {{.Size}}", IMAGE)
    system, size = built_for.split()
    assert platform in (None, system), f"the image is for {system}"
    step(f"image for {system}, {int(size) / 1e6:.0f} MB")

    inside = run("docker", "run", "--rm", "--entrypoint", "sh", IMAGE, "-c",
                 "ls -A /data; find / -name '*.pem' -path '*data*' 2>/dev/null; ls /srv")  # fmt: skip
    assert inside.split() == ["app"], f"unexpected files in the image: {inside}"
    step("no data and no keys in the image")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        clone = Path(folder) / "puzlaro"
        assert "\ngit clone https://github.com/rafklu/puzlaro\ncd puzlaro\n" in README
        run("git", "clone", "-q", str(ROOT), str(clone))
        try:
            started = time.monotonic()
            readme("docker compose up -d", clone)
            wait_until_healthy()
            built = run("docker", "inspect", "-f", "{{.Image}}", "puzlaro")
            running = run("docker", "image", "inspect", "-f", "{{.Os}}/{{.Architecture}}", built)
            assert running == system, f"compose built it for {running}"
            step(f"a clone starts with one command, in {time.monotonic() - started:.0f} s")

            answer = get()
            assert (answer.status_code, answer.headers["location"]) == (
                307, f"https://{HOST}:{PORT}/",
            )  # fmt: skip
            authority = get("/puzlaro-ca.crt").content
            step("first visit: certificate for the visited address and redirect to HTTPS")

            state = asyncio.run(play(authority, first_game))
            assert (state["count"], state["photos"]) == (3, 1), state
            step("a game over HTTPS: 3 pieces and a photo")

            [photo] = (clone / "data" / "games").glob("*/photos/*.jpg")
            assert photo.read_bytes() == PHOTO
            owner = run("docker", "exec", "puzlaro", "stat", "-c", "%u", f"/data/games/{photo.parts[-3]}")
            user = re.search(r"^Uid:\s+(\d+)", run("docker", "exec", "puzlaro", "cat", "/proc/1/status"), re.M)
            assert user[1] == owner != "0", (user[1], owner)
            step(f"the photo is in the data folder and belongs to user {owner}, not to root")

            started = time.monotonic()
            run("docker", "compose", "restart", cwd=clone)
            assert time.monotonic() - started < 9, "it does not stop by itself"
            wait_until_healthy()
            check_state(authority, "a restart")
            changes = run("git", "status", "--porcelain", cwd=clone)
            assert not changes, f"git pull would complain: {changes}"
            page = clone / "app" / "web" / "manifest.webmanifest"
            page.write_text(page.read_text("utf-8") + "\n", "utf-8")  # a new version of the app
            before = run("docker", "inspect", "-f", "{{.Image}}", "puzlaro")
            readme("docker compose up -d --build", clone)
            wait_until_healthy()
            assert run("docker", "inspect", "-f", "{{.Image}}", "puzlaro") != before, "still the old version"
            check_state(authority, "an update")
        finally:
            print(run("docker", "compose", "logs", "--no-log-prefix", cwd=clone, check=False))
            run("docker", "compose", "down", "--rmi", "local", cwd=clone, check=False)
            # The files belong to another user, so only a container may delete them.
            run("docker", "run", "--rm", "-v", f"{clone}/data:/data", "--entrypoint", "sh", IMAGE,
                "-c", "rm -rf /data/*", check=False)  # fmt: skip

    # The ready-made image, without cloning.
    [command] = re.findall(r"^docker run .*$", README, re.M)
    command = command.replace("-p 8080:", f"-p {PORT}:")
    try:
        run(*command.split()[:2], "--pull", "never", *command.split()[2:])
        wait_until_healthy()
        assert get().status_code == 307
        step(f"README: {command}")
    finally:
        run("docker", "rm", "-f", "puzlaro", check=False)
        run("docker", "volume", "rm", "-f", "puzlaro", check=False)


if __name__ == "__main__":
    main()
