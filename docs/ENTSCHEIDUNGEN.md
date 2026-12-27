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

## Anmeldung (0.2.0)

- **Sitzungen:** höchstens 30 Tage, nach 7 Tagen ohne Nutzung abgemeldet. In der Datenbank steht
  nur ein Prüfwert des Cookies.
- **Anmeldebremse:** 5 Fehlversuche je Adresse und Benutzer (30 je Adresse) in 15 Minuten. Es gibt
  keine dauerhafte Kontosperre. Die Zähler liegen im Arbeitsspeicher.
- **CSRF-Schutz:** Cookie mit `SameSite=Strict`, Prüfung der Herkunft und ein eigener Anfrage-Kopf.
- **Zurücksetzen:** entfernt Passkeys, Codes und Sitzungen. Der Link verlangt neues Passwort und
  neuen Passkey, damit ein bekanntes Passwort allein nie reicht.
- **Links:** der geheime Teil steht hinter `#` und landet so in keinem Server-Protokoll.
- **Benutzer** werden gesperrt, nicht gelöscht, damit Protokoll und Inhalte zugeordnet bleiben.
- **Offen ohne Anmeldung:** nur die Oberfläche selbst, `/api/health` und die Anmelde-Adressen.

## PDFs (0.3.0)

- **Texterkennung direkt mit Tesseract** statt OCRmyPDF: Es wird nur das gebraucht, was die
  Leseansicht zeigt (Text, Sicherheit, Wortpositionen), nur für Seiten ohne brauchbaren Text, und
  es wird kein zusätzliches Ghostscript (AGPL) nötig.
- **Lieber Bild als falscher Text:** Tabellen (auch ohne Linien), Formeln, Zeilen mit Hoch- oder
  Tiefstellung, Zeichnungen und in Scans jede Zahl mit unter 90 % Sicherheit werden Bildausschnitte.
  Ganz unsichere Scanseiten erscheinen komplett als Bild.
- **Verarbeitung in eigenem Prozess** mit Speicher- (`PROCESSING_MEMORY_MB`, 2048) und Zeitgrenze
  (`PROCESSING_TIMEOUT_MINUTES`, 120), eine Datei nach der anderen.
- **Ausgaben:** Die zuletzt hochgeladene Datei ist die aktuelle; das lässt sich umstellen.
- **Hochladen** als einzelner Datenstrom je Datei, damit große Dateien nicht im Speicher landen.
- **Löschen:** Papierkorb für Bearbeiter, endgültig löschen nur für Admins.

## Suche (0.4.0)

- **Zwei Indizes** in SQLite FTS5: Wortteile (Trigramme, ab drei Zeichen) und ganze Wörter (für
  FI, PE, TN und "Wortgruppen").
- **Vereinheitlichung:** klein, ß als ss, ä/ö/ü als ae/oe/ue, Bindestriche und Schrägstriche als
  Leerzeichen. "Prüfung" findet man auch mit "pruefung", nicht aber mit "prufung".
- **Treffer:** Alle Begriffe müssen auf derselben Seite stehen (oder in Titel, Nummer, Tags).
- **Ausschnitte nur aus dem Text der Leseansicht:** Tabellenwerte werden nie nachgesetzt.
- **Tempo** (500 PDFs, 50.000 Seiten, erzeugte Daten, gemessen 2026-12-27): alle Beispielsuchen
  unter 0,7 Sekunden, Datenbank 0,7 GB. Nachmessen: `python tools/measure_search.py` im Ordner
  `backend`. Auf dem Unraid-Server hängt das Tempo von dessen Hardware ab.

## Geplant

- **PDF-Bibliotheken:** pypdfium2 und pdfplumber statt PyMuPDF (PyMuPDF steht unter AGPL).
- **Ausgaben:** Ein Dokument hat eine oder mehrere Ausgaben (je eine unveränderte PDF). Darauf baut
  der Vergleich in 1.1.0 auf.

## Notizen und Beiträge (0.5.0)

- Eine Notiz merkt sich Seite, markierten Text und den Text davor und danach, keine Bildschirmposition.
  So übersteht sie eine erneute Verarbeitung. Wird die Stelle nicht mehr gefunden, bleibt sie an der Seite.
- Notizen gehören zu einer Ausgabe. Bei einer neuen Ausgabe bleiben sie bei der alten, weil sich Inhalte
  geändert haben können. Eine Übernahme gehört zum späteren Vergleich zweier PDFs.
- Fremde private Notizen sieht niemand, auch kein Admin. Geteilte Notizen ändert nur, wer sie geschrieben
  hat; löschen darf sie zusätzlich ein Admin.
- Eine Markierung über mehrere Absätze wird im Text nur im ersten Absatz hervorgehoben.
- Beiträge werden als Markdown gespeichert. Angezeigt wird mit react-markdown: HTML wird nie ausgeführt,
  Bilder nur aus dem eigenen Wiki. Der Editor ist ein Textfeld mit Knöpfen und Vorschau statt eines
  großen Editor-Pakets.
- Entwurf und veröffentlichter Stand sind getrennt. Leser und Suche sehen nur den veröffentlichten.
  Verweise („Verlinkt von“) zählen ab dem Veröffentlichen.
- Bilder sind PNG, JPG, GIF oder WebP bis 10 MB. SVG ist ausgeschlossen, weil es Skripte enthalten kann.
  Sie liegen unter `/data/assets` und gehören in die Sicherung.

## Abschluss (1.0.0)

- Eine Sicherung ist eine unkomprimierte `.tar` mit Datenbank, Originalen, Bildern und erzeugten
  Ansichten. So ist eine wiederhergestellte App sofort benutzbar, ohne alles neu zu verarbeiten.
- Wiederhergestellt wird nur beim Start, bevor die Datenbank geöffnet ist. Der bisherige Stand wird
  verschoben, nicht gelöscht. Alte Sitzungen werden ungültig.
- Automatisch: wöchentlich, drei Stück. Häufiger braucht bei vielen PDFs viel Platz.
- Installierbar als App über ein Manifest, ohne Service Worker: geschützte Inhalte sollen nicht auf
  dem Gerät zwischengespeichert werden.
- `/manifest.webmanifest` und die Symbole sind ohne Anmeldung abrufbar. Sie enthalten nur den Namen.

## Gedrehte Schrift und Verzeichnisse

- Gedrehte Schrift in den äußeren 10 % der Seitenbreite gilt als Randvermerk (z. B. Lizenzhinweis) und
  fehlt in Leseansicht und Suche. Gedrehte Schrift weiter innen wird zum Bildausschnitt und bleibt suchbar.
- Eine Zeile mit genau einer Punktreihe und Seitenzahl am Ende ist ein Verzeichniseintrag und darf
  als Text erscheinen.

## PDF-Vergleich (1.1.0)

- Eine neue Ausgabe wartet auf Prüfung und wird erst durch „Ersetzen“ zur aktuellen. Es wartet höchstens eine.
- Verglichen wird Wort für Wort, erst zeilenweise, damit auch große Normen schnell sind
  (300 Seiten: gut 2 Sekunden).
- Die Änderungen werden auf den Originalseiten markiert, nicht als Text ausgegeben: so erscheint nie ein
  falsch zusammengesetzter Tabellenwert.
- Seiten mit gleichem Text werden zusätzlich als Bild verglichen, damit geänderte Zeichnungen auffallen.
  Sehr kleine Änderungen und Zeichnungen auf Seiten mit Textänderung werden nicht gesondert gemeldet.
- Notizen werden kopiert, die Originale bleiben bei der alten Ausgabe. Ohne markierten Text nur,
  wenn eine Seite mit gleichem Wortlaut vorhanden ist.
- Nur ungeprüfte Ausgaben lassen sich verwerfen. Geprüfte bleiben als Verlauf.


## Lage der Wörter auf der Seite

- Die Unterlänge aus dem PDF wird nicht verwendet: sie ist oft falsch und verschiebt ganze Zeilen.
  Für alle Schriften gilt derselbe Wert zur Grundlinie.
- Alle Positionen beziehen sich auf den sichtbaren Ausschnitt der Seite (CropBox).

## Zerrissener Text

- Besteht eine Seite auffällig oft aus sinnlosen Bruchstücken, wird dem Textteil der PDF nicht
  vertraut: Die Texterkennung liest das gerenderte Bild. Unsichere Zahlen bleiben dabei Bild.
