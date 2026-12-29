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

docker exec "$name" tesseract --list-langs 2>&1 | grep -qx deu
# PDF-Verarbeitung samt Texterkennung funktioniert im Image (Testseite wird dort erzeugt)
docker exec -u 99:100 -w /app "$name" python -c '
import pathlib, pdfplumber, pypdfium2
from PIL import Image, ImageDraw, ImageFont
from app.processing import extract
image = Image.new("L", (1654, 2339), 255)
ImageDraw.Draw(image).text((150, 200), "Der Leitungsschutzschalter wird getestet.",
                           font=ImageFont.load_default(size=44), fill=0)
image.save("/tmp/scan.pdf", resolution=200)
with pdfplumber.open("/tmp/scan.pdf") as plumber:
    page = extract.process_page(plumber, pypdfium2.PdfDocument("/tmp/scan.pdf"), 0,
                                pathlib.Path("/tmp"))
assert page["source"] == "ocr" and "Leitungsschutzschalter" in page["text"], page["text"]
'

# Sauberes Herunterfahren und erneuter Start mit denselben Daten
docker stop -t 30 "$name" >/dev/null
code="$(docker inspect -f '{{.State.ExitCode}}' "$name")"
[ "$code" = "0" ] || { echo "Beenden mit Code $code"; docker logs "$name"; exit 1; }
docker start "$name" >/dev/null
wait_healthy
# Sichern und Wiederherstellen über die Befehle im Container
backup="$(docker exec "$name" python -m app.cli backup | sed -n 's#.*/##p')"
docker exec "$name" python -m app.cli restore "$backup" >/dev/null
docker restart -t 30 "$name" >/dev/null
wait_healthy
docker logs "$name" 2>&1 | grep -q "wiederhergestellt" || { echo "Nicht wiederhergestellt"; docker logs "$name"; exit 1; }
# Paketstand ins Protokoll schreiben: Grundlage für die wöchentliche Sicherheitsprüfung
echo "--- Debian-Pakete (Quelle Version)"
docker run --rm --entrypoint dpkg-query "$image" -W -f='${source:Package} ${source:Version}\n' | sort -u
echo "--- Python-Pakete"
docker run --rm --entrypoint pip "$image" list --format=freeze
echo "Smoke-Test bestanden"
