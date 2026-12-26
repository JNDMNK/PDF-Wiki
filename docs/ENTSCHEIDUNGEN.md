# Entscheidungen

## Grundgerüst

- **Datenbankzugriff:** direkt mit dem in Python eingebauten `sqlite3`, ohne Zusatzbibliothek.
  Die Volltextsuche braucht ohnehin eigene SQL-Befehle.
- **Datenbank-Updates:** nummerierte SQL-Dateien. Alle offenen Updates laufen in einem Schritt
  (alles oder nichts), vorher entsteht eine geprüfte Sicherung unter `/data/backups`.
- **Test-Image `edge`:** jeder Stand von `main`, damit sich das Image vor einem Release auf dem
  Server testen lässt.
- **Keine öffentliche API-Dokumentation** (`/docs`), weil ohne Anmeldung nichts sichtbar sein soll.
- **Port:** 3003, im Container und nach außen (Wunsch von Jan).
- **Standard-Benutzer im Container:** `PUID=99`, `PGID=100` (üblich bei Unraid).
- **Unraid:** SQLite legt Daten am besten auf eine SSD/Cache-Freigabe. `appdata` liegt dort
  normalerweise bereits.

## Geplant

- **PDF-Bibliotheken:** pypdfium2 und pdfplumber statt PyMuPDF (PyMuPDF steht unter AGPL).
- **Suche:** SQLite FTS5 mit Trigramm-Index für Wortteile, zusätzlich ein Wort-Index für kurze
  Begriffe wie FI, PE, TN.
- **Ausgaben:** Ein Dokument hat eine oder mehrere Ausgaben (je eine unveränderte PDF). Darauf baut
  der Vergleich in 1.1.0 auf.
