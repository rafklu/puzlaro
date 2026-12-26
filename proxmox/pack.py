"""Makes the files of a release from the last commit.

    uv run python proxmox/pack.py dist                 try it out
    uv run python proxmox/pack.py dist --tag v0.1.0    also check that the tag fits pyproject.toml
"""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
# What the app needs in the container. create.sh runs on the server and is a file of its own.
CONTENT = ["app", "proxmox/install.sh", "proxmox/puzlaro.service", "proxmox/update.sh",
           "LICENSE", "pyproject.toml", "uv.lock"]  # fmt: skip


def git(*command) -> bytes:
    return subprocess.run(["git", *command], cwd=ROOT, capture_output=True, check=True).stdout


def pack(folder: Path, tag: str | None = None) -> str:
    """Writes the files to `folder` and returns the version."""
    version = re.search(r'^version = "(.+)"', git("show", "HEAD:pyproject.toml").decode(), re.M)[1]
    if tag not in (None, f"v{version}"):
        raise SystemExit(f"the tag is {tag}, but pyproject.toml says {version}")

    package = git("archive", "--format=tar.gz", f"--prefix=puzlaro-{version}/", "HEAD", *CONTENT)
    script = git("show", "HEAD:proxmox/create.sh").decode()
    for name, value in {"VERSION": version, "SHA256": hashlib.sha256(package).hexdigest()}.items():
        before, line, after = script.partition(f"\n{name}=@{name}@\n")
        assert line, f"no {name} in create.sh"
        script = f"{before}\n{name}={value}\n{after}"

    files = {f"puzlaro-{version}.tar.gz": package, "proxmox.sh": script.encode()}
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(content).hexdigest()}  {name}\n" for name, content in files.items()
    ).encode()
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (folder / name).write_bytes(content)
        print(f"{name}: {len(content) / 1000:.0f} kB")
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--tag")
    options = parser.parse_args()
    pack(options.folder, options.tag)
