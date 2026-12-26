#!/bin/sh
# The app does not run as root. It takes over the owner of the data folder, so that the photos
# belong to the person who made the folder. A folder made by Docker belongs to root and is
# given to the first ordinary user of a Linux computer.
set -e
if [ "$(id -u)" = 0 ]; then
    if [ "$(stat -c %u /data)" = 0 ]; then
        chown -R 1000:1000 /data
    fi
    exec setpriv --reuid "$(stat -c %u /data)" --regid "$(stat -c %g /data)" --clear-groups "$@"
fi
exec "$@"
