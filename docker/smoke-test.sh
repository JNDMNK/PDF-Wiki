#!/bin/sh
# Startet das gebaute Image und prüft das Wichtigste. Aufruf: docker/smoke-test.sh <image>
set -eu
image="$1"
name="smoke-$$"
data="$(mktemp -d)"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

wait_healthy() {
    for _ in $(seq 1 60); do
        docker exec "$name" python -c \
            "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3003/api/health')" \
            >/dev/null 2>&1 && return 0
        sleep 1
    done
    docker logs "$name"
    return 1
}

docker run -d --name "$name" -e PUID=99 -e PGID=100 -v "$data:/data" "$image" >/dev/null
wait_healthy

uid="$(docker exec "$name" awk '/^Uid:/ {print $2}' /proc/1/status)"
[ "$uid" = "99" ] || { echo "App läuft als Benutzer $uid statt 99"; exit 1; }
docker exec "$name" test -f /data/db/wiki.sqlite3

# Ohne Anmeldung keine Inhalte, Einrichtungscode steht im Log
status="$(docker exec "$name" python -c \
    "import urllib.request, urllib.error
try: print(urllib.request.urlopen('http://127.0.0.1:3003/api/app').status)
except urllib.error.HTTPError as error: print(error.code)")"
[ "$status" = "401" ] || { echo "/api/app ohne Anmeldung: $status"; exit 1; }
docker logs "$name" 2>&1 | grep -q "Einrichtungscode:" || { echo "Kein Einrichtungscode im Log"; exit 1; }

# Der Befehl für ausgesperrte Admins läuft im Image
docker exec "$name" python -m app.cli reset-admin niemand | grep -q "gibt es nicht"

# Sauberes Herunterfahren und erneuter Start mit denselben Daten
docker stop -t 30 "$name" >/dev/null
code="$(docker inspect -f '{{.State.ExitCode}}' "$name")"
[ "$code" = "0" ] || { echo "Beenden mit Code $code"; docker logs "$name"; exit 1; }
docker start "$name" >/dev/null
wait_healthy
echo "Smoke-Test bestanden"
