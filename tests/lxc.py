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
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import container  # plays the game, the same as in the Docker image
import httpx

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "proxmox"))
from pack import CONTENT, git, pack  # noqa: E402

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


# Stands in for pct, pveam, pvesm, pvesh and pveversion: writes down what create.sh wants from Proxmox.
# The output has the same columns as in Proxmox VE 9. PUZLARO_REAL=1 really runs what goes to the container.
PROXMOX = r"""#!/bin/bash
name=$(basename "$0")
echo "$name $*" >>/root/calls
case "$name $1" in
"pveversion ") echo "pve-manager/${FAKE_VERSION:-9.1.2/9d436f37a0ac4172} (running kernel: 6.17.2-1-pve)" ;;
"pvesh get") echo 105 ;;
"pvesm status")
    [ "$3" = rootdir ] && list=${FAKE_DISKS-local-lvm} || list=${FAKE_TEMPLATES-local}
    printf '%-10s %10s %10s %15s %15s %15s %8s\n' Name Type Status 'Total (KiB)' 'Used (KiB)' 'Available (KiB)' %
    for storage in $list; do
        printf '%-10s %10s %10s %15d %15d %15d  %6s%%\n' "$storage" dir active 209715200 104857600 104857600 50.00
    done
    printf '%-10s %10s %10s %15d %15d %15d  %6s\n' old-nas nfs inactive 0 0 0 0.00%
    printf '%-10s %10s %10s %15d %15d %15d  %6s\n' spare dir disabled 0 0 0 N/A ;;
"pveam available")
    for template in debian-12-standard_12.12-1 debian-13-standard_13.1-2 debian-13-standard_13.10-1 \
        debian-13-standard_13.9-1 ubuntu-25.04-standard_25.04-1.1; do
        printf '%-15s %-60s %s\n' system "${template}_amd64.tar.zst" amd64
    done ;;
"pveam list")
    printf '%-60s %-6s\n' NAME SIZE
    [ "$2" != "${FAKE_READY:-}" ] || printf '%-60s %-6s\n' "$2:vztmpl/debian-13-standard_13.10-1_amd64.tar.zst" 123.45MB ;;
"pct create") [ -z "${FAKE_TAKEN:-}" ] || { echo "CT 105 already exists on node 'pve'" >&2; exit 255; } ;;
"pct push") [ -z "${PUZLARO_REAL:-}" ] || cp "$3" "$4" ;;
"pct exec")
    shift 3
    if [ "$*" = "hostname -I" ]; then
        echo "${FAKE_ADDRESS-192.168.1.20 fd00::be24:11ff:fe00:1}"
    elif [ -n "${PUZLARO_REAL:-}" ]; then
        exec env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin container=lxc "$@"
    else
        exit "${FAKE_INSTALL:-0}"
    fi ;;
esac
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
    archive = git("archive", f"--prefix=puzlaro-{version}/", "HEAD", *CONTENT)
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


def create() -> None:
    def run(answers="", works=True, script="/root/proxmox.sh", **settings) -> tuple[str, list[str]]:
        """Runs create.sh like the command in README. Returns its output and what it wanted from Proxmox."""
        machine.sh("rm -f /root/calls; touch /root/calls")
        environment = [f"{name}={value}" for name, value in settings.items()]
        result = machine.run("env", *environment, "bash", "-c", f'exec bash -c "$(cat {script})"',
                             data=answers.encode(), check=False)  # fmt: skip
        output = text(result)
        assert (result.returncode == 0) == works, output
        calls = machine.sh("cat /root/calls").splitlines()
        assert not machine.sh("ls -d /tmp/tmp.* 2>/dev/null || true"), "temporary files are left"
        return output, calls

    def changes(calls: list[str]) -> list[str]:
        return [call for call in calls if re.match("pct (?!exec)|pveam download", call)]

    def created(calls: list[str]) -> str:
        [call] = [call for call in calls if call.startswith("pct create")]
        return call

    template = "debian-13-standard_13.10-1_amd64.tar.zst"
    latest = "https://github.com/rafklu/puzlaro/releases/latest/download/proxmox.sh"
    for command in (f'bash -c "$(curl -fsSL {latest})"', f"curl -fsSLO {latest}",
                    "pct exec 105 -- /usr/bin/puzlaro-update"):  # fmt: skip
        assert command in container.README, f"not in README: {command}"
    with GitHub("create") as github, Machine("create") as machine, tempfile.TemporaryDirectory() as folder:
        machine.sh("apt-get -qq update; apt-get -qq -y install --no-install-recommends curl ca-certificates")
        machine.write("/usr/local/bin/pct", PROXMOX.encode())
        machine.sh("cd /usr/local/bin; chmod 755 pct; for name in pveam pvesm pvesh pveversion; do ln -s pct $name; done")
        version = pack(Path(folder))
        files = {file.name: file.read_bytes() for file in Path(folder).iterdir()}
        machine.write("/root/proxmox.sh", files["proxmox.sh"])
        for name, content in files.items():
            github.write(f"releases/download/v{version}/{name}", content)
        here = {"PUZLARO_RELEASES": github.releases}

        output, calls = run("n\n", works=False, **here)
        assert "nothing was created" in output and not changes(calls), output
        output, calls = run("", works=False, **here)
        assert "PUZLARO_YES=1" in output and not changes(calls), output
        machine.step("without a yes nothing happens")

        output, calls = run("\n", **here)
        assert "Where should" not in output and "http://192.168.1.20:8080" in output, output
        assert changes(calls)[:4] == [
            f"pveam download local {template}",
            f"pct create 105 local:vztmpl/{template} --hostname puzlaro --unprivileged 1 --features nesting=1"
            " --cores 1 --memory 512 --swap 512 --rootfs local-lvm:20"
            " --net0 name=eth0,bridge=vmbr0,ip=dhcp --onboot 1 --timezone host",
            "pct start 105",
            changes(calls)[3],
        ], calls
        assert changes(calls)[3].endswith("/puzlaro.tar.gz /root/puzlaro.tar.gz"), calls
        assert "pct set 105 --description # Puzlaro" in calls and not any("destroy" in call for call in calls)
        machine.step("one storage: no question about it, the defaults, the newest template")

        disks = {"FAKE_DISKS": "big-zfs local-lvm", "FAKE_TEMPLATES": "backup local", **here}
        output, calls = run("7\nx\n1\ny\n", **disks)
        assert "1) big-zfs, 100 GB free" in output and "old-nas" not in output, output
        assert "--rootfs big-zfs:20" in created(calls) and f"pveam download local {template}" in calls, calls
        output, calls = run("\n", PUZLARO_STORAGE="big-zfs", FAKE_READY="backup", **disks)
        assert "Where should" not in output and "--rootfs big-zfs:20" in created(calls), output
        assert f"backup:vztmpl/{template}" in created(calls) and not any("download" in call for call in calls)
        output, calls = run("\n", works=False, PUZLARO_STORAGE="old-nas", **disks)
        assert "only: big-zfs local-lvm" in output and not changes(calls), output
        output, calls = run("", works=False, **disks)
        assert "Set PUZLARO_STORAGE" in output and not changes(calls), output
        machine.step("several storages: a question or PUZLARO_STORAGE, a ready template is not downloaded")

        for missing in ("FAKE_DISKS", "FAKE_TEMPLATES"):
            output, calls = run("\n", works=False, **{missing: ""}, **here)
            assert "no storage accepts" in output and not changes(calls), output
        machine.step("no storage: a message, nothing is created")

        output, calls = run(
            PUZLARO_YES=1, PUZLARO_ID=200, PUZLARO_HOSTNAME="puzzle", PUZLARO_CORES=2, PUZLARO_MEMORY=1024,
            PUZLARO_SWAP=0, PUZLARO_DISK=8, PUZLARO_BRIDGE="vmbr1", PUZLARO_IP="192.168.1.20/24",
            PUZLARO_GATEWAY="192.168.1.1", PUZLARO_VLAN=30, PUZLARO_ONBOOT=0, **here,
        )  # fmt: skip
        assert created(calls) == (
            f"pct create 200 local:vztmpl/{template} --hostname puzzle --unprivileged 1 --features nesting=1"
            " --cores 2 --memory 1024 --swap 0 --rootfs local-lvm:8"
            " --net0 name=eth0,bridge=vmbr1,ip=192.168.1.20/24,gw=192.168.1.1,tag=30 --onboot 0 --timezone host"
        ), calls
        machine.step("every setting can be changed, PUZLARO_YES=1 asks nothing")

        output, calls = run("\ny\n", works=False, FAKE_INSTALL=1, **here)
        assert changes(calls)[-2:] == ["pct stop 105", "pct destroy 105"], calls
        for answers_, settings in (("\nn\n", {}), ("\n", {}), ("", {"PUZLARO_YES": 1})):
            output, calls = run(answers_, works=False, FAKE_INSTALL=1, **settings, **here)
            assert "container 105 stays" in output and not any("destroy" in call for call in calls), output
        machine.sh("mkdir /root/fast; ln -s /bin/true /root/fast/sleep")
        fast = {"PATH": "/root/fast:/usr/local/bin:/usr/sbin:/usr/bin"}
        output, calls = run("\ny\n", works=False, FAKE_ADDRESS="", **fast, **here)
        assert "has no address" in output and changes(calls)[-1] == "pct destroy 105", output
        machine.step("a failed installation: the new container is removed only after a yes")

        output, calls = run("\ny\n", works=False, FAKE_TAKEN=1, **here)
        assert "already exists" in output and not any(re.search("stop|destroy", call) for call in calls), output
        machine.step("a container that was there before is never removed")

        for old in ("8.3.5/dac3aa88bac3f300", "7.4-20/x", "10.0.1/x"):
            output, calls = run("\n", works=False, FAKE_VERSION=old, **here)
            assert "only 8.4 and 9.x" in output and not changes(calls), output
        run("\n", FAKE_VERSION="8.4.14/b502d23c55afcba1", **here)
        machine.write("/root/create.sh", git("show", "HEAD:proxmox/create.sh"))
        output, calls = run("\n", works=False, script="/root/create.sh")
        assert "belongs to no release" in output and not changes(calls), output
        lines = files["proxmox.sh"].splitlines(keepends=True)
        for cut in range(len(lines) // 8, len(lines), len(lines) // 8):
            machine.write("/root/cut.sh", b"".join(lines[:cut])[:-3])
            machine.sh("rm -f /root/calls; bash -c \"$(cat /root/cut.sh)\" &>/dev/null || true; "
                       "! test -e /root/calls")  # fmt: skip
        github.write(f"releases/download/v{version}/puzlaro-{version}.tar.gz", b"something else")
        output, calls = run("\n", works=False, **here)
        assert "wrong checksum" in output and not changes(calls), output
        machine.step("a wrong Proxmox, a copy from no release, a cut script and a wrong checksum change nothing")

        machine.write("/root/trial.tar.gz", files[f"puzlaro-{version}.tar.gz"])
        output, calls = run("\n", PUZLARO_PACKAGE="/root/trial.tar.gz", PUZLARO_REAL=1)
        assert f"version {version}~trial is running" in output and answers(machine), output
        github.publish(version, files[f"puzlaro-{version}.tar.gz"])
        output = machine.sh(f"env PUZLARO_RELEASES={github.releases} /usr/bin/puzlaro-update")
        assert f"updated from version {version}~trial to {version}" in output, output
        machine.step("a real installation from a file, then an update to the release with the same number")


PARTS = {"install": install, "update": update, "interrupted": interrupted, "create": create}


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
