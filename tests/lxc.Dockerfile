# Debian 13 with systemd, as in the Proxmox template. Only for tests/lxc.py.
FROM debian:13
RUN apt-get update \
    && apt-get install -y --no-install-recommends dbus systemd systemd-sysv \
    && rm -rf /var/lib/apt/lists/*
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
