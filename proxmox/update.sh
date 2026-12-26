#!/usr/bin/env bash
# Updates Debian and Puzlaro in this container. Run it as: puzlaro-update
#
# The new version is prepared next to the old one, which still serves the game. If the new version
# does not start, the old one comes back. The games and photos in /var/lib/puzlaro are not touched.
set -euo pipefail
umask 022
export PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive

RELEASES=${PUZLARO_RELEASES:-https://github.com/rafklu/puzlaro/releases}
ROOT=/opt/puzlaro
# Exists only during an update and holds the version to return to. It outlives a killed update.
UPDATING=$ROOT/updating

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

running() {
    local pid
    pid=$(systemctl show --property MainPID --value puzlaro)
    readlink "/proc/$pid/cwd" || true
}

# Back to the version from before the update. A version that is still running is not restarted.
go_back() {
    trap '' HUP INT TERM
    local old
    old=$(<"$UPDATING")
    if [[ $(readlink "$ROOT/current") != "$old" || $(running) != "$old" ]]; then
        say "returning to version $(basename "$old")"
        # Without it the next update would only try this again, also when a fixed version is out.
        bash "$old/proxmox/install.sh" --activate || say "version $(basename "$old") does not start either"
    fi
    rm -f "$UPDATING"
    trap - HUP INT TERM
}

update_debian() {
    say "updating Debian"
    apt-get -qq update &&
        apt-get -qq -y -o Dpkg::Use-Pty=0 -o Dpkg::Options::=--force-confold upgrade >/dev/null
}

find_newest() {
    local address
    # GitHub redirects to the newest release. Its API would allow only 60 questions per hour.
    address=$(fetch --head -o /dev/null -w '%{url_effective}' "$RELEASES/latest")
    [[ $address == */tag/v* ]] || fail "there is no release yet"
    newest=${address##*/tag/v}
    [[ $newest =~ ^[0-9]+(\.[0-9]+)*$ ]] || fail "unknown version: $newest"
}

download() {
    local package=puzlaro-$newest.tar.gz folder=$ROOT/download
    say "downloading version $newest"
    rm -rf "$folder" "$new"
    mkdir -p "$folder" "$new"
    fetch -o "$folder/$package" "$RELEASES/download/v$newest/$package"
    fetch -o "$folder/SHA256SUMS" "$RELEASES/download/v$newest/SHA256SUMS"
    (cd "$folder" && grep -E " \*?$package\$" SHA256SUMS | sha256sum --check --quiet) ||
        fail "the downloaded file has a wrong checksum, nothing was changed"
    tar -xzf "$folder/$package" -C "$new" --strip-components=1 --no-same-owner
    rm -rf "$folder"
}

remove_old_versions() {
    local folder
    for folder in "$ROOT"/releases/*; do
        [[ $folder == "$old" || $folder == "$new" ]] || rm -rf "$folder"
    done
}

main() {
    [[ $EUID == 0 ]] || fail "run it as root"
    exec 9>"$ROOT/lock"
    flock --nonblock 9 || fail "another update is running"

    if [[ -f $UPDATING ]]; then
        say "the last update was interrupted"
        go_back
    fi

    local packages
    packages=$(dpkg-query -W)
    update_debian || say "Debian was not updated, see the messages above"

    old=$(readlink "$ROOT/current")
    current=$(basename "$old")
    find_newest
    if [[ $(printf '%s\n' "$newest" "$current" | sort -V | tail -n 1) == "$current" ]]; then
        # The running app still uses the old libraries of Debian.
        [[ $(dpkg-query -W) == "$packages" ]] || bash "$old/proxmox/install.sh" --activate
        say "version $current is the newest one"
        return
    fi

    new=$ROOT/releases/$newest
    download
    echo "$old" >"$UPDATING"
    trap 'go_back; exit 1' HUP INT TERM
    if ! bash "$new/proxmox/install.sh"; then
        go_back
        rm -rf "$new"
        fail "the update to version $newest failed, version $current stays"
    fi
    rm -f "$UPDATING"
    trap - HUP INT TERM
    remove_old_versions
    say "updated from version $current to $newest"
}

main "$@"
