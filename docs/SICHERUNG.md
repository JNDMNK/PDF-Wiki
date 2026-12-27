# Sicherung und Wiederherstellung

Eine Sicherung ist eine einzelne `.tar`-Datei mit allem: PDFs, Beiträge, Bilder, Notizen, Benutzer
und Einstellungen. Sie liegt unter `/mnt/user/appdata/pdf-wiki/backups`.

**Wichtig:** Kopiere Sicherungen auch auf ein anderes Gerät. Liegen sie nur auf demselben Server,
helfen sie bei einem Festplattenschaden nicht. Die Datei ist nicht verschlüsselt und enthält deine
Dokumente. Bewahre sie entsprechend auf.

## Sichern

- **Automatisch:** einmal pro Woche, die letzten drei bleiben. Ändern unter
  **Einstellungen → Sicherung**.
- **Von Hand:** dort **Jetzt sichern** und dann **Herunterladen**. Von Hand angelegte Sicherungen
  werden nie automatisch gelöscht.
- **Im Terminal:** `docker exec pdf-wiki python -m app.cli backup`

Vor jedem Datenbank-Update legt die App zusätzlich eine Kopie der Datenbank an (`vor-update-…`).

## Wiederherstellen

1. Unter **Einstellungen → Sicherung** bei der gewünschten Sicherung **Wiederherstellen** klicken.
2. Den Container neu starten (Unraid: Reiter **Docker** → Container-Symbol → **Restart**).

Alle Benutzer müssen sich danach neu anmelden. Der Stand von vorher wird nicht gelöscht, sondern
in `vor-wiederherstellung-…` im Datenordner beiseitegelegt. Wenn alles passt, kannst du diesen
Ordner löschen.

## Auf einen leeren Server umziehen

1. Die App wie in der [Unraid-Anleitung](UNRAID.md) installieren, mit **derselben APP_URL**, sonst
   funktionieren die Passkeys nicht.
2. Die Sicherungsdatei nach `/mnt/user/appdata/pdf-wiki/backups/` kopieren.
3. Im Unraid-Terminal (mit deinem Dateinamen):

   ```sh
   docker exec pdf-wiki python -m app.cli restore sicherung-20260101-120000.tar
   docker restart pdf-wiki
   ```

4. Mit deinem bisherigen Konto anmelden.

Schlägt die Wiederherstellung fehl, startet die App mit den bisherigen Daten. Der Grund steht in den
Logs.
