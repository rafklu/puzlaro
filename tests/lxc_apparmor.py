"""Installs Puzlaro in a real unprivileged LXC container: the Debian template of Proxmox, its AppArmor settings.

    uv run python tests/lxc_apparmor.py

It needs Linux with AppArmor, the package lxc and sudo without a password, so it runs on GitHub.
Proxmox starts its containers with the same LXC, but on another kernel and with its own network and disks.
"""

import hashlib
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import lxc

IMAGES = "https://download.proxmox.com/images"
# Without nesting the journal and some services of systemd do not work, but Puzlaro does.
# From make_apparmor_config in https://github.com/proxmox/pve-container/blob/master/src/PVE/LXC.pm
APPARMOR = {
    "nesting": ["lxc.apparmor.allow_nesting = 1"],
    "no-nesting": ["lxc.apparmor.raw = deny mount -> /proc/,", "lxc.apparmor.raw = deny mount -> /sys/,"],
}
# From setup_systemd_preset in PVE/LXC/Setup/Base.pm and Debian.pm: what the first start turns on and off.
PRESET = b"""\
enable container-getty@.service
disable getty@.service
disable sys-kernel-config.mount
disable sys-kernel-debug.mount
disable systemd-networkd.service
"""
IDS = "0:100000:65536"


def sudo(*command, data: bytes | None = None, check=True) -> subprocess.CompletedProcess:
    result = subprocess.run(["sudo", *command], input=data, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"{' '.join(command)[:300]}\n{lxc.text(result)}")
    return result


def download_template(folder: Path) -> Path:
    index = httpx.get(f"{IMAGES}/aplinfo-pve-9.dat").raise_for_status().text
    location, checksum = re.search(
        r"^Location: (system/debian-13-standard_\S+_amd64\.tar\.zst)$.*?^sha512sum: (\w+)$", index, re.M | re.S
    ).groups()
    content = httpx.get(f"{IMAGES}/{location}", timeout=300).raise_for_status().content
    assert hashlib.sha512(content).hexdigest() == checksum
    print(f"ok: {location}", flush=True)
    template = folder / Path(location).name
    template.write_bytes(content)
    return template


class Container(lxc.Machine):
    def __init__(self, part: str, template: Path):
        self.name = f"puzlaro-{part}"
        self.part = part
        self.template = template
        self.folder = f"/var/lib/lxc/{self.name}"

    def __enter__(self):
        root = f"{self.folder}/rootfs"
        config = [
            "lxc.include = /usr/share/lxc/config/common.conf", "lxc.include = /usr/share/lxc/config/userns.conf",
            f"lxc.uts.name = {self.name}", f"lxc.rootfs.path = dir:{root}", "lxc.arch = amd64",
            "lxc.net.0.type = veth", "lxc.net.0.link = lxcbr0", "lxc.net.0.flags = up", "lxc.net.0.name = eth0",
            f"lxc.idmap = u {IDS.replace(':', ' ')}", f"lxc.idmap = g {IDS.replace(':', ' ')}",
            "lxc.cgroup2.memory.max = 512M", "lxc.apparmor.profile = generated", *APPARMOR[self.part], "",
        ]  # fmt: skip
        sudo("mkdir", "-p", root)
        sudo("chown", "100000:100000", root)
        sudo("lxc-usernsexec", "-m", f"u:{IDS}", "-m", f"g:{IDS}", "--",
             "tar", "-C", root, "--zstd", "-xpf", str(self.template), "--exclude", "./dev/*")  # fmt: skip
        # Proxmox does it too. Containers with the same number would have the same network address.
        sudo("rm", "-f", f"{root}/etc/machine-id", f"{root}/var/lib/dbus/machine-id")
        sudo("mkdir", "-p", f"{root}/etc/systemd/system-preset")
        sudo("tee", f"{root}/etc/systemd/system-preset/00-pve.preset", data=PRESET)
        network = b"auto lo\niface lo inet loopback\n\nauto eth0\niface eth0 inet dhcp\n"
        sudo("tee", f"{root}/etc/network/interfaces", data=network)
        sudo("tee", f"{self.folder}/config", data="\n".join(config).encode())
        self.start()
        return self

    def __exit__(self, error, *_):
        if error:
            print(self.sh("journalctl -n 80 --no-pager", check=False), flush=True)
            print(lxc.text(sudo("sh", "-c", f"tail -n 30 /tmp/{self.name}.log; dmesg | tail -n 20", check=False)))
        sudo("lxc-destroy", "-f", "-n", self.name, check=False)

    def start(self) -> None:
        sudo("lxc-start", "-n", self.name, "-o", f"/tmp/{self.name}.log", "-l", "WARN")
        self.wait_for_system()
        lxc.wait_until(lambda: self.sh("hostname -I", check=False).count(".") >= 3, "an address", 60)

    def run(self, *command, data: bytes | None = None, check=True) -> subprocess.CompletedProcess:
        return sudo("lxc-attach", "-n", self.name, "--clear-env", "--", *command, data=data, check=check)


def trial(part: str, template: Path) -> None:
    with Container(part, template) as machine:
        machine.install()
        pid = machine.pid()
        label = lxc.text(sudo("sh", "-c", "ps -eo label:200,args | grep -- 'python -m app' | grep -v grep"))
        assert f"{machine.name}_" in label and "(enforce)" in label, label
        mounts = machine.sh(f"cut -d ' ' -f 5,6 /proc/{pid}/mountinfo")
        assert re.search("^/ ro,", mounts, re.M) and re.search("^/var/lib/puzlaro rw,", mounts, re.M), mounts
        machine.step("under AppArmor, the app can write only to its data")

        # Proxmox VE 8 and 9 keep the environment of the server, later versions may clear it.
        for policy in ("--clear-env", "--keep-env"):
            attach = ["lxc-attach", "-n", machine.name, policy, "--", "/usr/bin/puzlaro-update"]
            output = lxc.text(sudo(*attach, check=False))
            assert "puzlaro: updating Debian" in output, output
        assert lxc.answers(machine)
        machine.step("puzlaro-update runs as with pct exec")

        sudo("lxc-stop", "-n", machine.name)
        machine.start()
        lxc.wait_until(lambda: lxc.answers(machine), "a start with the container")
        if part == "nesting":
            assert machine.sh("systemctl is-system-running") == "running"
            assert "8080" in machine.sh("journalctl -u puzlaro --no-pager")
        machine.step("it starts together with the container")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory() as folder:
        Path(folder).chmod(0o755)  # the container has other users
        template = download_template(Path(folder))
        with ThreadPoolExecutor() as pool:
            parts = {part: pool.submit(trial, part, template) for part in APPARMOR}
    lxc.report(parts)


if __name__ == "__main__":
    main()
