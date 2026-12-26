#!/bin/sh
# Passt die Rechte auf /data an und startet die App ohne Root-Rechte.
set -eu
umask 027

if [ "$(id -u)" != "0" ]; then
    exec "$@"
fi

case "$PUID$PGID" in
    *[!0-9]*) echo "PUID und PGID müssen Zahlen sein." >&2; exit 2 ;;
esac
if [ "$PUID" -eq 0 ] || [ "$PGID" -eq 0 ]; then
    echo "PUID und PGID dürfen nicht 0 (root) sein." >&2
    exit 2
fi

mkdir -p /data
# Nur anfassen, was noch nicht passt: das spart Zeit bei vielen PDFs.
find /data \( ! -user "$PUID" -o ! -group "$PGID" \) -exec chown -h "$PUID:$PGID" {} +

exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups "$@"
