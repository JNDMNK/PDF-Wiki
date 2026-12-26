# Installation auf Unraid

> Diese Version hat noch **keine Anmeldung**. Bitte nur im Heimnetz testen und noch nicht über
> den Nginx Proxy Manager ins Internet stellen.

1. In Unraid oben rechts das Terminal öffnen und die Vorlage laden:

   ```sh
   wget -O /boot/config/plugins/dockerMan/templates-user/my-pdf-wiki.xml \
     https://raw.githubusercontent.com/JNDMNK/PDF-Wiki/main/unraid/pdf-wiki.xml
   ```

2. Reiter **Docker** → **Add Container** → bei **Template** den Eintrag `pdf-wiki` wählen.
3. Ist Port 3003 belegt, bei **Web-Port** eine andere Zahl eintragen.
4. **APP_URL** kannst du für den Test so lassen. **Apply** klicken.
5. Nach etwa einer halben Minute auf das Container-Symbol klicken → **WebUI**.

## Was du prüfen kannst

- Die Startseite zeigt „Server und Datenbank: in Ordnung“.
- Unter **Einstellungen** steht die Version 0.1.0, Hell/Dunkel lässt sich umschalten.
- In `/mnt/user/appdata/pdf-wiki/db` liegt die Datenbank.
- Am Handy ist die Navigation unten, am PC links.

## Wenn etwas nicht klappt

Auf das Container-Symbol klicken → **Logs**, und mir den Text schicken.

## Test-Stand oder fertige Version

Die Vorlage nutzt zurzeit `ghcr.io/jndmnk/pdf-wiki:edge`, also den neuesten Test-Stand. Nach
einer Veröffentlichung kannst du beim Container unter **Edit** bei **Repository** das Ende in
`:latest` ändern, dann bekommst du nur fertige Versionen.

## Neue Version holen

Reiter **Docker** → beim Container **Check for Updates** → **apply update**.

## Von Port 8000 auf 3003 wechseln

Nur nötig, wenn du die App schon mit der ersten Vorlage (Port 8000) angelegt hast. Deine Daten
bleiben erhalten.

1. Reiter **Docker** → auf das Container-Symbol → **Remove**.
2. Die Vorlage mit dem Befehl aus Schritt 1 neu laden.
3. Den Container wie oben ab Schritt 2 neu anlegen.
