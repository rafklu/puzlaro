#!/usr/bin/env bash
# Installs the version of Puzlaro that this file belongs to, in a Debian 13 container.
#
# create.sh and update.sh unpack a version to /opt/puzlaro/releases/<version> and run this file there.
# It is safe to run again. It never touches the games and photos in /var/lib/puzlaro.
#
#     install.sh               prepare this version, then switch to it
#     install.sh --activate    only switch to it: update.sh returns to the previous version this way
set -euo pipefail
umask 022
export PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive

ROOT=/opt/puzlaro
UV_VERSION=0.11.8

say() { echo "puzlaro: $*"; }
fail() {
    echo "puzlaro: $*" >&2
    exit 1
}
# Without the limits a connection that goes silent would stop the script for good.
fetch() {
    curl -fsSL --connect-timeout 20 --speed-limit 1000 --speed-time 20 --retry 3 --retry-all-errors "$@" ||
        fail "the download failed, try again later"
}

install_packages() {
    local packages=(ca-certificates curl python3)
    if [[ -e $ROOT/current ]] && dpkg -s "${packages[@]}" &>/dev/null; then
        return
    fi
    say "installing Debian packages"
    apt-get -qq update
    # The Debian template of Proxmox can be months old.
    apt-get -qq -y -o Dpkg::Use-Pty=0 upgrade >/dev/null
    apt-get -qq -y -o Dpkg::Use-Pty=0 install --no-install-recommends "${packages[@]}" >/dev/null
}

install_uv() {
    if [[ $("$ROOT/bin/uv" --version 2>/dev/null) == "uv $UV_VERSION"* ]]; then
        return
    fi
    say "installing uv $UV_VERSION"
    local platform checksum folder
    platform=$(uname -m)
    case $platform in # change them together with UV_VERSION
        x86_64) checksum=56dd1b66701ecb62fe896abb919444e4b83c5e8645cca953e6ddd496ff8a0feb ;;
        aarch64) checksum=eee8dd658d20e5ac85fec9c2326b6cbc9d83a1eef09ef07433e58698ac849591 ;;
        *) fail "there is no uv for the processor $platform" ;;
    esac
    folder=$(mktemp -d)
    fetch -o "$folder/uv.tar.gz" \
        "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$platform-unknown-linux-gnu.tar.gz"
    echo "$checksum  $folder/uv.tar.gz" | sha256sum --check --quiet ||
        fail "the downloaded uv has a wrong checksum"
    tar -xzf "$folder/uv.tar.gz" -C "$folder" --strip-components=1 --no-same-owner
    install -D -m 755 "$folder/uv" "$ROOT/bin/uv"
    rm -rf "$folder"
}

install_libraries() {
    say "installing Python libraries"
    # The hashes in uv.lock protect the downloads.
    UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy "$ROOT/bin/uv" sync --quiet --project "$release" \
        --frozen --no-dev --no-cache --compile-bytecode --python /usr/bin/python3
    # Only root can change the program, and the app can read it.
    chmod -R u=rwX,go=rX "$ROOT"
}

activate() {
    ln -sfn "$release" "$ROOT/next"
    mv -T "$ROOT/next" "$ROOT/current" # one step: there is always a version to start
    install -m 644 "$release/proxmox/puzlaro.service" /etc/systemd/system/puzlaro.service
    chmod 755 "$release/proxmox/update.sh"
    ln -sf "$ROOT/current/proxmox/update.sh" /usr/bin/puzlaro-update
    systemctl daemon-reload
    systemctl enable --quiet puzlaro
    systemctl restart puzlaro
}

# The address has to be a local one. The first visit under any other address makes the certificate for it.
is_ready() {
    local port=8080 own pid
    if [[ -f /etc/puzlaro.env ]]; then
        own=$(sed -n 's/^PORT=//p' /etc/puzlaro.env | tail -n 1 | tr -d "\"' \r")
        port=${own:-$port}
    fi
    pid=$(systemctl show --property MainPID --value puzlaro)
    [[ $(readlink "/proc/$pid/cwd") == "$release" ]] &&
        curl -fs --noproxy '*' --max-time 2 -o /dev/null "http://127.0.0.1:$port/"
}

wait_until_ready() {
    for _ in {1..40}; do
        sleep 0.5
        if is_ready; then
            return
        fi
    done
    journalctl -u puzlaro -n 30 --no-pager >&2 || true
    fail "version $version does not start, the log is above"
}

main() {
    [[ $EUID == 0 ]] || fail "run it as root"
    release=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
    version=$(basename "$release")
    [[ $release == "$ROOT/releases/$version" ]] || fail "unpack this version to $ROOT/releases first"

    if [[ ${1:-} != --activate ]]; then
        install_packages
        install_uv
        id puzlaro &>/dev/null ||
            useradd --system --home-dir /var/lib/puzlaro --no-create-home --shell /usr/sbin/nologin puzlaro
        install_libraries
    fi
    activate
    wait_until_ready
    say "version $version is running"
}

main "$@"
