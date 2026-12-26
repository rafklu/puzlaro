#!/usr/bin/env bash
# Creates an LXC container on Proxmox VE and installs Puzlaro in it. Run it as root on the Proxmox server.
#
# It only calls pct, pveam, pvesm and pvesh. It installs nothing on the server and changes no settings there.
# It adds one container and, if it is missing, the Debian template. It can remove only the container that
# the same run has created, when the installation fails.
#
# Settings, all optional:
#     PUZLARO_STORAGE    where the disk of the container goes, otherwise it asks if there are several places
#     PUZLARO_DISK=20    GB. "pct resize" makes it bigger later
#     PUZLARO_CORES=1  PUZLARO_MEMORY=512  PUZLARO_SWAP=512    MB
#     PUZLARO_BRIDGE=vmbr0  PUZLARO_VLAN=
#     PUZLARO_IP=dhcp    or a fixed address: PUZLARO_IP=192.168.1.20/24 PUZLARO_GATEWAY=192.168.1.1
#     PUZLARO_ONBOOT=1   start together with the server
#     PUZLARO_ID         number of the container, otherwise the first free one
#     PUZLARO_HOSTNAME=puzlaro
#     PUZLARO_YES=1      do not ask for confirmation
#     PUZLARO_PACKAGE    install from this .tar.gz file instead of a release: a trial of an unreleased version
set -euo pipefail

# proxmox/pack.py fills them in for a release.
VERSION=@VERSION@
SHA256=@SHA256@
RELEASES=${PUZLARO_RELEASES:-https://github.com/rafklu/puzlaro/releases}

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

check_server() {
    [[ $EUID == 0 ]] || fail "run it as root on the Proxmox server"
    command -v pveversion pct pveam pvesm pvesh >/dev/null || fail "this is not a Proxmox VE server"
    [[ $(dpkg --print-architecture) == amd64 ]] || fail "only servers with an Intel or AMD processor are supported"
    local proxmox
    proxmox=$(pveversion)
    if [[ $proxmox =~ ^pve-manager/([0-9]+)\.([0-9]+) ]]; then
        local major=${BASH_REMATCH[1]} minor=${BASH_REMATCH[2]}
        [[ $major == 9 || ($major == 8 && $minor -ge 4) ]] ||
            fail "Proxmox VE $major.$minor is not supported, only 8.4 and 9.x are"
    else
        fail "unknown version of Proxmox VE: $proxmox"
    fi
}

check_package() {
    if [[ -n ${PUZLARO_PACKAGE:-} ]]; then
        [[ -f $PUZLARO_PACKAGE ]] || fail "there is no file $PUZLARO_PACKAGE"
        VERSION=$(tar -xzOf "$PUZLARO_PACKAGE" --wildcards '*/pyproject.toml' |
            sed -n 's/^version = "\([0-9.]*\)".*/\1/p')
        [[ -n $VERSION ]] || fail "$PUZLARO_PACKAGE is not a package of Puzlaro"
        # Older than the release with this number, so puzlaro-update will replace it.
        VERSION+="~trial"
    elif [[ $VERSION == @* ]]; then
        fail "this copy belongs to no release. Use proxmox.sh from a release or set PUZLARO_PACKAGE"
    fi
}

# Name and free space in KiB of every working storage for the given kind of content.
storages() {
    pvesm status --content "$1" | awk 'NR > 1 && $3 == "active" { print $1, $6 }'
}

choose_storage() {
    local all names=() free=() name space answer
    all=$(storages rootdir)
    while read -r name space; do
        [[ -z $name ]] || { names+=("$name") && free+=("$((space / 1024 / 1024))"); }
    done <<<"$all"
    ((${#names[@]})) || fail "no storage accepts containers. Allow it in the panel: Datacenter, Storage, Content"

    local index
    if [[ -n ${PUZLARO_STORAGE:-} ]]; then
        for index in "${!names[@]}"; do
            [[ ${names[index]} != "$PUZLARO_STORAGE" ]] || break
        done
        [[ ${names[index]} == "$PUZLARO_STORAGE" ]] ||
            fail "containers cannot use the storage $PUZLARO_STORAGE, only: ${names[*]}"
    elif ((${#names[@]} == 1)); then
        index=0
    else
        echo "Where should the disk of the container go?"
        for index in "${!names[@]}"; do
            echo "  $((index + 1))) ${names[index]}, ${free[index]} GB free"
        done
        while true; do
            read -r -p "Number: " answer || fail "no answer. Set PUZLARO_STORAGE to one of: ${names[*]}"
            [[ $answer =~ ^[1-9][0-9]?$ ]] && ((answer <= ${#names[@]})) && break
        done
        index=$((answer - 1))
    fi
    storage=${names[index]}
    storage_free=${free[index]}
}

choose_template() {
    local all name
    all=$(storages vztmpl | awk '{ print $1 }')
    [[ -n $all ]] ||
        fail "no storage accepts container templates. Allow it in the panel: Datacenter, Storage, Content"
    pveam update >/dev/null || say "the list of templates is not fresh"
    template=$(pveam available --section system | awk '{ print $2 }' |
        grep -E '^debian-13-standard_[0-9.-]+_amd64\.tar\.' | sort -V | tail -n 1) ||
        fail "Proxmox does not offer a Debian 13 template"

    template_storage=
    for name in $all; do
        if pveam list "$name" | awk '{ print $1 }' | grep -xF "$name:vztmpl/$template" >/dev/null; then
            template_storage=$name
            template_ready=1
            return
        fi
        [[ -n $template_storage && $name != local ]] || template_storage=$name
    done
    template_ready=
}

confirm() {
    cat <<END

Puzlaro $VERSION in a new container:
  number     $id, name $hostname
  system     Debian 13, unprivileged
  resources  $cores CPU, $memory MB of memory, $swap MB of swap
  disk       $disk GB on $storage ($storage_free GB free)
  network    $network
  autostart  $([[ $onboot == 1 ]] && echo yes || echo no)

END
    if [[ ${PUZLARO_YES:-} != 1 ]]; then
        local answer
        read -r -p "Create it? [Y/n] " answer || fail "no answer. Set PUZLARO_YES=1 to skip the question"
        [[ ${answer,,} =~ ^(y|yes|)$ ]] || fail "nothing was created"
    fi
}

get_package() {
    if [[ -n ${PUZLARO_PACKAGE:-} ]]; then
        package=$PUZLARO_PACKAGE
        return
    fi
    say "downloading Puzlaro $VERSION"
    package=$folder/puzlaro.tar.gz
    fetch -o "$package" "$RELEASES/download/v$VERSION/puzlaro-$VERSION.tar.gz"
    echo "$SHA256  $package" | sha256sum --check --quiet || fail "the downloaded file has a wrong checksum"
}

wait_for_address() {
    for _ in {1..60}; do
        address=$(inside hostname -I 2>/dev/null | grep -oE '\b([0-9]+\.){3}[0-9]+\b' | head -n 1) || true
        if [[ -n $address ]]; then
            return
        fi
        sleep 1
    done
    fail "the container has no address in the network $network"
}

# Without the redirection it would read the answers meant for this script.
inside() {
    pct exec "$id" -- "$@" </dev/null
}

finish() {
    local code=$? answer
    trap - EXIT
    rm -rf "$folder"
    if [[ -n $created && $code != 0 ]]; then
        echo
        say "the installation failed, the reason is above"
        if [[ ${PUZLARO_YES:-} != 1 ]] &&
            read -r -p "Remove the unfinished container $created? [Y/n] " answer && [[ ${answer,,} =~ ^(y|yes|)$ ]]; then
            pct stop "$created" 2>/dev/null || true
            pct destroy "$created"
        else
            say "container $created stays. To remove it: pct stop $created; pct destroy $created"
        fi
    fi
    exit "$code"
}

main() {
    check_server
    check_package

    local storage storage_free template template_storage template_ready
    choose_storage
    choose_template

    id=${PUZLARO_ID:-$(pvesh get /cluster/nextid | tr -d '"')}
    local hostname=${PUZLARO_HOSTNAME:-puzlaro}
    local cores=${PUZLARO_CORES:-1} memory=${PUZLARO_MEMORY:-512} swap=${PUZLARO_SWAP:-512}
    local disk=${PUZLARO_DISK:-20} onboot=${PUZLARO_ONBOOT:-1}
    local network=bridge=${PUZLARO_BRIDGE:-vmbr0},ip=${PUZLARO_IP:-dhcp}
    network+=${PUZLARO_GATEWAY:+,gw=$PUZLARO_GATEWAY}${PUZLARO_VLAN:+,tag=$PUZLARO_VLAN}
    confirm

    # From now on something can be left behind.
    folder=$(mktemp -d)
    created=
    trap finish EXIT
    trap 'exit 130' HUP INT TERM

    local package address
    get_package
    if [[ -z $template_ready ]]; then
        say "downloading the Debian template"
        pveam download "$template_storage" "$template" >/dev/null
    fi

    say "creating container $id"
    pct create "$id" "$template_storage:vztmpl/$template" --hostname "$hostname" --unprivileged 1 \
        --features nesting=1 --cores "$cores" --memory "$memory" --swap "$swap" \
        --rootfs "$storage:$disk" --net0 "name=eth0,$network" --onboot "$onboot" --timezone host >/dev/null
    created=$id
    pct start "$id"
    wait_for_address

    say "installing Puzlaro, this takes a minute or two"
    pct push "$id" "$package" /root/puzlaro.tar.gz
    # shellcheck disable=SC2016 # the container expands it
    inside bash -euc '
        umask 022
        folder=/opt/puzlaro/releases/$1
        mkdir -p "$folder"
        tar -xzf /root/puzlaro.tar.gz -C "$folder" --strip-components=1 --no-same-owner
        rm /root/puzlaro.tar.gz
        bash "$folder/proxmox/install.sh"
    ' _ "$VERSION"

    pct set "$id" --description "# Puzlaro

http://$address:8080 (the address from the installation, it can change if the router gives another one)

Update, in the shell of the Proxmox server: \`pct exec $id -- /usr/bin/puzlaro-update\`

The games, the photos and the key of the certificate are in \`/var/lib/puzlaro\`. A Proxmox backup of this
container has them all. Keep \`nesting\` turned on and do not expose the container to the internet.
"
    cat <<END

Puzlaro is ready. Open it on a phone in the same network:

    http://$address:8080

Update it later with:  pct exec $id -- /usr/bin/puzlaro-update
Give the container a fixed address in your router, so that the phones find it every time.
It has no passwords and is meant only for a home network: do not expose it to the internet.
END
}

# In the last line, so a download that breaks off does nothing.
main "$@"
