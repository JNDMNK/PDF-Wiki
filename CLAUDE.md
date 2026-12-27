# pdf-wiki

Selbst gehostetes Wiki aus PDFs und eigenen Seiten. Auftraggeber: Jan (Techniker, kein
Softwareentwickler). Mit Jan Deutsch sprechen und verständlich erklären.

## Regeln

- Oberfläche, Fehlermeldungen, Doku und Changelog auf Deutsch.
- Jede Phase endet mit laufenden Tests, Commit und kurzer Anleitung zum Ausprobieren. Danach ohne
  Rückfrage mit der nächsten Phase weitermachen (Jan, 2026-12-27).
- Änderungen an `main` nur über Pull Requests. Bei grünen Tests selbst mergen.
- Releases erst, nachdem Jan die vorgeschlagene Versionsnummer bestätigt hat.
- Keine Zugangsdaten, echten PDFs oder Normtexte im Repository, Image oder in Tests.
- Keine externen Dienste, Schriften oder Skripte.
- Rechte immer im Backend prüfen. Ab 0.2.0 ist ohne Anmeldung nur die Login-Seite erreichbar.
- Entscheidungen in `docs/ENTSCHEIDUNGEN.md`, neue Ideen in `docs/IDEEN.md` (nicht ungefragt einbauen).

## Befehle

```sh
# Backend (Tests brauchen tesseract-ocr mit deu und eng)
cd backend && uv venv .venv && uv pip install -p .venv -r requirements-dev.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/pytest
APP_URL=http://localhost:3003 DATA_DIR=../data .venv/bin/python -m app

# Frontend (leitet /api an den Server auf Port 3003 weiter)
cd frontend && npm ci && npm run dev
npm run build && npm test

# Container
docker build -f docker/Dockerfile -t pdf-wiki:test . && docker/smoke-test.sh pdf-wiki:test
```

## Versionen

Format `HAUPT.NEBEN.KORREKTUR`. Haupt: großes Update, bei dem Jan etwas umstellen muss.
Neben: neue Funktion ohne Beeinträchtigung. Korrektur: Fehlerbehebung.

- Die Version steht nur in `VERSION`, der App-Name nur in `app.json`
  (Image-Name, Compose-Datei und Unraid-Vorlage heißen ebenfalls `pdf-wiki`).
- Unter `0.x.y` bis Phase 6; `1.0.0` ist die erste vollständige Fassung.
- `CHANGELOG.md` je Version mit „Neu“, „Geändert“, „Behoben“, bei großen Updates „Das musst du beachten“.
- Ein Git-Tag wie `1.2.3` löst Tests, Image-Build und GitHub-Release aus. Er muss zu `VERSION` passen.
  Aus der Cloud-Sitzung lassen sich keine Tags pushen (403): Jan startet das Release auf GitHub
  unter Actions → Release → „Run workflow“. Dieser Klick ist sein OK.
- `main` wird zusätzlich als Image-Tag `edge` veröffentlicht (nur zum Testen, kein Release).

## PDF-Verarbeitung

- Nie falsch zusammengesetzte Werte als Text zeigen: im Zweifel Bildausschnitt (`processing/layout.py`).
- Die Originaldatei wird nie verändert. Alles unter `/data/derived` ist neu erzeugbar.
- Test-PDFs nur selbst erzeugen (`backend/tests/pdfs.py`).

## Sicherung

Neue Datenordner unter `/data` gehören in `backups.FOLDERS`, sonst fehlen sie in der Sicherung.

## Datenbank

Jede Änderung ist eine neue Datei `backend/app/migrations/NNNN_name.sql` (lückenlos nummeriert,
ohne eigenes `BEGIN`/`COMMIT`). Bestehende Dateien nie ändern. Vor dem Anwenden sichert die App
automatisch; schlägt etwas fehl, startet sie nicht.
