"""The files of a release, without making one."""

import hashlib
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "proxmox"))
from pack import pack  # noqa: E402


def test_release_files_fit_together(tmp_path):
    version = pack(tmp_path)
    package = tmp_path / f"puzlaro-{version}.tar.gz"
    assert {file.name for file in tmp_path.iterdir()} == {package.name, "proxmox.sh", "SHA256SUMS"}

    for line in (tmp_path / "SHA256SUMS").read_text("utf-8").splitlines():
        checksum, name = line.split("  ")
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == checksum

    script = (tmp_path / "proxmox.sh").read_bytes().decode()
    assert f"\nVERSION={version}\nSHA256={hashlib.sha256(package.read_bytes()).hexdigest()}\n" in script
    assert "@VERSION@" not in script and "\r" not in script


def test_package_has_only_what_the_container_needs(tmp_path):
    version = pack(tmp_path)
    with tarfile.open(tmp_path / f"puzlaro-{version}.tar.gz") as package:
        names = [Path(name).parts for name in package.getnames()]
        modes = {member.name.rpartition("/")[2]: member.mode for member in package}
    assert {parts[0] for parts in names} == {f"puzlaro-{version}"}
    inside = {parts[1] for parts in names if len(parts) > 1}
    assert inside == {"app", "proxmox", "LICENSE", "pyproject.toml", "uv.lock"}
    assert modes["update.sh"] & 0o111, "puzlaro-update has to be executable"


def test_tag_has_to_fit_the_version(tmp_path):
    version = pack(tmp_path / "good")
    assert pack(tmp_path / "tagged", f"v{version}") == version
    with pytest.raises(SystemExit, match="v99.0"):
        pack(tmp_path / "wrong", "v99.0")
    assert not (tmp_path / "wrong").exists()
