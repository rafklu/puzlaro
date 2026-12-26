"""Installs Puzlaro in Debian 13 with systemd, as proxmox/create.sh does in an LXC container on Proxmox.

It packs the last commit of this repository, so commit first. The parts run at the same time,
each in its own Docker container with the limits of the Proxmox container.

    uv run python tests/lxc.py              everything
    uv run python tests/lxc.py install      one part, the names are in PARTS

A Docker container is not an unprivileged LXC with AppArmor. Only a real Proxmox server can confirm that.

Not a pytest file: GitHub runs it, see .github/workflows/ci.yml.
"""

import asyncio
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


PARTS = {"install": install}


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
