"""Installs Puzlaro in Debian 13 with systemd, as proxmox/create.sh does in an LXC container on Proxmox.

It packs the last commit of this repository, so commit first. The parts run at the same time,
each in its own Docker container with the limits of the Proxmox container.

    uv run python tests/lxc.py              everything
    uv run python tests/lxc.py install      one part, the names are in PARTS

A Docker container is not an unprivileged LXC with AppArmor. Only a real Proxmox server can confirm that.

Not a pytest file: GitHub runs it, see .github/workflows/ci.yml.
"""

import asyncio
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import container  # plays the game, the same as in the Docker image
import httpx

ROOT = Path(__file__).parent.parent
IMAGE = "puzlaro-test-lxc"
NETWORK = f"puzlaro-test-{os.getpid()}"
VERSION = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text("utf-8"), re.M)[1]
# What "pct exec" leaves of the environment.
CLEAN = ["env", "-i", "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "container=lxc"]
UNPACK = """
    folder=/opt/puzlaro/releases/{version}
    mkdir -p "$folder"
    tar -xzf /root/puzlaro.tar.gz -C "$folder" --strip-components=1 --no-same-owner
"""


# The addresses of GitHub releases that the scripts use. The newest version is in the file "latest".
GITHUB = """
import http.server, pathlib, time
class Releases(http.server.SimpleHTTPRequestHandler):
    def do_HEAD(self):
        latest = pathlib.Path("latest")
        if self.path == "/releases/latest":
            self.send_response(302)
            tag = f"/tag/{latest.read_text()}" if latest.exists() else ""
            self.send_header("Location", "/releases" + tag)
            self.end_headers()
        elif self.path.startswith("/releases/tag/") or self.path == "/releases":
            self.send_response(200)
            self.end_headers()
        else:
            super().do_HEAD()
    def do_GET(self):
        silent = pathlib.Path("silent")
        if silent.exists():
            silent.unlink()
            time.sleep(600)
        super().do_GET()
http.server.ThreadingHTTPServer(("", 80), Releases).serve_forever()
"""


def docker(*command, data: bytes | None = None, check=True) -> subprocess.CompletedProcess:
    result = subprocess.run(["docker", *command], input=data, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"docker {' '.join(command)[:300]}\n{text(result)}")
    return result


def text(result: subprocess.CompletedProcess) -> str:
    return (result.stdout + result.stderr).decode("utf-8", "replace").strip()


def package(version=VERSION, changes: dict[str, Callable[[str], str]] | None = None) -> bytes:
    """The last commit as puzlaro-<version>.tar.gz, with some files changed."""
    archive = subprocess.run(
        ["git", "archive", f"--prefix=puzlaro-{version}/", "HEAD",
         "app", "proxmox", "pyproject.toml", "uv.lock"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout  # fmt: skip
    changes = dict(changes or {})
    if version != VERSION:
        changes["pyproject.toml"] = lambda old: old.replace(f'"{VERSION}"', f'"{version}"', 1)
    packed = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(archive)) as old, tarfile.open(fileobj=packed, mode="w:gz") as new:
        for member in old:
            content = old.extractfile(member).read() if member.isfile() else b""
            if change := changes.pop(member.name.partition("/")[2], None):
                before = content.decode("utf-8")
                content = change(before).encode("utf-8")
                assert content.decode("utf-8") != before, f"no change in {member.name}"
            member.size = len(content)
            new.addfile(member, io.BytesIO(content))
    assert not changes, f"no such files: {list(changes)}"
    return packed.getvalue()


class Machine:
    """A small Debian that stands in for the LXC container."""

    def __init__(self, part: str):
        self.name = f"{NETWORK}-{part}"
        self.part = part

    def __enter__(self):
        docker("run", "-d", "--name", self.name, "--network", NETWORK, "--privileged", "--cgroupns", "private",
               "--tmpfs", "/run", "--cpus", "1", "--memory", "512m", "--memory-swap", "1g",
               "-p", "127.0.0.1::8080", IMAGE)  # fmt: skip
        self.wait_for_system()
        return self

    def __exit__(self, error, *_):
        if error:
            print(self.sh("journalctl -u puzlaro -n 60 --no-pager", check=False), flush=True)
        docker("rm", "-f", "-v", self.name, check=False)

    def wait_for_system(self) -> None:
        for _ in range(60):
            state = self.sh("systemctl is-system-running", check=False)
            if state in ("running", "degraded"):
                return
            time.sleep(0.5)
        raise RuntimeError(f"systemd does not start: {state}")

    def run(self, *command, data: bytes | None = None, check=True) -> subprocess.CompletedProcess:
        return docker("exec", "-i", self.name, *CLEAN, *command, data=data, check=check)

    def sh(self, script: str, check=True) -> str:
        return text(self.run("bash", "-euo", "pipefail", "-c", script, check=check))

    def write(self, path: str, content: bytes) -> None:
        self.run("sh", "-c", f'mkdir -p "$(dirname {path})" && cat > {path}', data=content)

    def step(self, message: str) -> None:
        print(f"ok: {self.part}: {message}", flush=True)

    def port(self) -> int:
        return int(text(docker("port", self.name, "8080/tcp")).splitlines()[0].rpartition(":")[2])

    def pid(self) -> str:
        return self.sh("systemctl show --property MainPID --value puzlaro")

    def data(self) -> str:
        """Every file of the data folder with its owner, mode, time and checksum."""
        return self.sh("cd /var/lib/puzlaro; find . -printf '%p %u %m %T@ ' -exec sh -c "
                       "'[ -d \"$1\" ] && echo || sha256sum < \"$1\"' _ {} \\; | sort")  # fmt: skip

    def install(self) -> None:
        self.write("/root/puzlaro.tar.gz", package())
        self.sh(UNPACK.format(version=VERSION))
        started = time.monotonic()
        output = self.sh(f"bash /opt/puzlaro/releases/{VERSION}/proxmox/install.sh")
        assert f"puzlaro: version {VERSION} is running" in output, output
        self.step(f"installed in {time.monotonic() - started:.0f} s")


class GitHub:
    """Serves releases under http://<name>/releases in the network of the test."""

    def __init__(self, part: str):
        self.name = f"{NETWORK}-{part}-github"
        self.releases = f"http://{self.name}/releases"

    def __enter__(self):
        docker("run", "-d", "--name", self.name, "--network", NETWORK, "-w", "/srv",
               "python:3.13-slim", "python", "-c", GITHUB)  # fmt: skip
        return self

    def __exit__(self, *_):
        docker("rm", "-f", "-v", self.name, check=False)

    def write(self, path: str, content: bytes) -> None:
        docker("exec", "-i", self.name, "sh", "-c", f'mkdir -p "$(dirname {path})" && cat > {path}', data=content)

    def publish(self, version: str, packed: bytes, checksum: str | None = None) -> None:
        folder, name = f"releases/download/v{version}", f"puzlaro-{version}.tar.gz"
        checksum = checksum or hashlib.sha256(packed).hexdigest()
        self.write(f"{folder}/{name}", packed)
        self.write(f"{folder}/SHA256SUMS", f"{'0' * 64}  proxmox.sh\n{checksum}  {name}\n".encode())
        self.write("latest", f"v{version}".encode())


def wait_until(check: Callable[[], bool], what: str, seconds=20) -> None:
    for _ in range(seconds * 4):
        if check():
            return
        time.sleep(0.25)
    raise RuntimeError(f"timeout: {what}")


def answers(machine: Machine, port=8080) -> bool:
    return not machine.run("curl", "-fs", "-o", "/dev/null", f"http://127.0.0.1:{port}/", check=False).returncode


def install() -> None:
    with Machine("install") as machine:
        machine.install()
        files = machine.sh("find /var/lib/puzlaro -type f")
        assert not files, f"the health check left files: {files}"

        container.PORT = machine.port()
        answer = container.get()
        assert (answer.status_code, answer.headers["location"]) == (
            307, f"https://{container.HOST}:{container.PORT}/",
        )  # fmt: skip
        authority = container.get("/puzlaro-ca.crt").content
        state = asyncio.run(container.play(authority, container.first_game))
        assert (state["count"], state["photos"]) == (3, 1), state
        machine.step("first visit with a certificate, then a game: 3 pieces and a photo")

        owners = set(machine.sh("find /var/lib/puzlaro/ -printf '%u %m\\n'").splitlines())
        assert owners == {"puzlaro 700", "puzlaro 600"}, owners
        user = machine.sh(f"ps -o user= -p {machine.pid()} 2>/dev/null || stat -c %U /proc/{machine.pid()}")
        assert user == "puzlaro", user
        writable = machine.sh("find /opt/puzlaro /etc/systemd/system/puzlaro.service ! -type l "
                              r"\( ! -user root -o -perm /022 \)")  # fmt: skip
        assert not writable, f"not only root can change: {writable}"
        machine.step("the app runs as puzlaro, its files belong to root and only it can read the data")

        before = machine.data()
        old = machine.pid()
        machine.sh(f"kill -9 {old}")
        wait_until(lambda: machine.pid() not in ("0", old) and answers(machine), "a start after kill -9")
        assert machine.data() == before
        machine.step("a killed app starts again")

        machine.sh(f"bash /opt/puzlaro/releases/{VERSION}/proxmox/install.sh")
        assert machine.data() == before
        machine.step("a second installation changes nothing")

        started = time.monotonic()
        docker("restart", "-t", "30", machine.name)
        assert time.monotonic() - started < 25, "it does not stop by itself"
        machine.wait_for_system()
        wait_until(lambda: answers(machine), "a start with the system")
        container.PORT = machine.port()  # Docker has given another one
        container.check_state(authority, "a restart of the whole container")

        machine.write("/etc/puzlaro.env", b"PORT=8090\n")
        machine.sh(f"bash /opt/puzlaro/releases/{VERSION}/proxmox/install.sh --activate")
        assert answers(machine, 8090) and not answers(machine)
        machine.step("PORT in /etc/puzlaro.env changes the port")


@contextmanager
def installed(part: str):
    """A container with some data and the releases that it can update to."""

    def puzlaro_update(expected: str, works=True) -> None:
        result = machine.run("env", f"PUZLARO_RELEASES={github.releases}", "/usr/bin/puzlaro-update", check=False)
        assert (result.returncode == 0) == works and expected in text(result), text(result)
        assert answers(machine), "the app does not answer"
        assert machine.data() == data, "the update has changed the data"

    def state() -> tuple[str, str]:
        return machine.sh("basename $(readlink /opt/puzlaro/current)"), machine.pid()

    def versions() -> list[str]:
        return machine.sh("ls /opt/puzlaro/releases").split()

    with GitHub(part) as github, Machine(part) as machine:
        machine.install()
        machine.sh("curl -fs -H 'Host: 192.168.1.20:8080' http://127.0.0.1:8080/puzlaro-ca.crt >/dev/null")
        machine.sh("runuser -u puzlaro -- sh -c 'umask 077; mkdir -p ~/games/1; echo a photo > ~/games/1/1.jpg'")
        data = machine.data()
        assert "ca" in data and "1.jpg" in data, data
        yield SimpleNamespace(
            machine=machine, github=github, data=data, update=puzlaro_update, state=state, versions=versions
        )


def update() -> None:
    with installed("update") as test:
        machine, github, puzlaro_update = test.machine, test.github, test.update
        state, versions = test.state, test.versions
        puzlaro_update("there is no release yet", works=False)
        github.publish(VERSION, package())
        # The first update also brings new Debian packages, so the app may start again.
        puzlaro_update(f"version {VERSION} is the newest one")
        before = state()
        puzlaro_update(f"version {VERSION} is the newest one")
        assert state() == before, "a restart without a reason"
        machine.step("no release or no new release: nothing changes")

        github.publish("7.1", package("7.1"), checksum="1" * 64)
        puzlaro_update("wrong checksum", works=False)
        assert state() == before
        machine.step("a wrong checksum stops the update, the game goes on")

        github.publish("7.1", package("7.1"))
        github.write("silent", b"")  # the first download never answers
        puzlaro_update(f"updated from version {VERSION} to 7.1")
        assert state()[0] == "7.1" and versions() == [VERSION, "7.1"]
        machine.step("an update, also after a download that went silent, the data is the same")

        before = state()
        broken_lock = {"uv.lock": lambda old: re.sub(r"sha256:[0-9a-f]{8}", "sha256:00000000", old)}
        github.publish("7.2", package("7.2", broken_lock))
        puzlaro_update("the update to version 7.2 failed, version 7.1 stays", works=False)
        assert state() == before and versions() == [VERSION, "7.1"]
        machine.step("a library with a wrong checksum stops the update, the game goes on")

        broken_app = {"app/__main__.py": lambda old: "raise SystemExit('broken')\n" + old}
        github.publish("7.3", package("7.3", broken_app))
        puzlaro_update("the update to version 7.3 failed, version 7.1 stays", works=False)
        assert state()[0] == "7.1" and versions() == [VERSION, "7.1"]
        machine.step("a version that does not start: the previous one comes back")


def interrupted() -> None:
    def killed(line: str) -> Callable[[str], str]:
        """The whole update dies in the middle, like after a power cut, just before this line."""
        return lambda old: old.replace(line, f"kill -9 $PPID $$\n{line}", 1)

    with installed("interrupted") as test:
        machine, github, puzlaro_update = test.machine, test.github, test.update
        moments = {
            "7.4": ('    say "installing Python libraries"', "before the switch"),
            "7.5": ("    install -m 644", "after the switch, before the restart"),
            "7.6": ('    say "version $version is running"', "after the restart"),
        }
        for version, (line, moment) in moments.items():
            github.publish(version, package(version, {"proxmox/install.sh": killed(line)}))
            result = machine.run(
                "env", f"PUZLARO_RELEASES={github.releases}", "/usr/bin/puzlaro-update", check=False
            )
            assert result.returncode == 137, text(result)
            assert answers(machine) and machine.data() == test.data
            github.publish(VERSION, package())
            puzlaro_update("the last update was interrupted")
            assert test.state()[0] == VERSION
            machine.step(f"an update killed {moment}: the next one returns to the previous version")

        github.publish("8.0", package("8.0"))
        puzlaro_update(f"updated from version {VERSION} to 8.0")
        github.publish("8.1", package("8.1"))
        puzlaro_update("updated from version 8.0 to 8.1")
        assert test.versions() == ["8.0", "8.1"]
        machine.step("good versions install after that, only the previous one is kept")


PARTS = {"install": install, "update": update, "interrupted": interrupted}


def report(parts: dict[str, Future]) -> None:
    """Ends the script with an error if a part has failed. GitHub shows the logs only after a login."""
    failed = {name: part.exception() for name, part in parts.items() if part.exception()}
    for name, error in failed.items():
        message = f"{name}: {type(error).__name__}: {error}"
        if os.environ.get("GITHUB_ACTIONS"):
            print("::error::" + message[-3000:].replace("%", "%25").replace("\r", "").replace("\n", "%0A"))
        else:
            print(f"FAILED: {message}")
    sys.exit(bool(failed))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # the logs are in Polish and Windows may use cp1252
    names = sys.argv[1:] or list(PARTS)
    docker("build", "-q", "-t", IMAGE, "-f", str(ROOT / "tests" / "lxc.Dockerfile"), str(ROOT / "tests"))
    docker("network", "create", NETWORK)
    try:
        with ThreadPoolExecutor() as pool:
            parts = {name: pool.submit(PARTS[name]) for name in names}
    finally:
        docker("network", "rm", NETWORK, check=False)
        docker("rmi", IMAGE, check=False)
    report(parts)


if __name__ == "__main__":
    main()
