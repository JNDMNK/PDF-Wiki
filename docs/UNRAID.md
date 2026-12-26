# Installation auf Unraid (Stand 0.1.0)

> Diese Version hat noch **keine Anmeldung**. Bitte nur im Heimnetz testen und noch nicht über
> den Nginx Proxy Manager ins Internet stellen.

1. In Unraid oben rechts das Terminal öffnen und die Vorlage laden:

   ```sh
   wget -O /boot/config/plugins/dockerMan/templates-user/my-pdf-wiki.xml \
     https://raw.githubusercontent.com/JNDMNK/PDF-Wiki/main/unraid/pdf-wiki.xml
   ```

2. Reiter **Docker** → **Add Container** → bei **Template** den Eintrag `pdf-wiki` wählen.
3. Ist Port 8000 belegt, bei **Web-Port** eine andere Zahl eintragen.
4. **APP_URL** kannst du für den Test so lassen. **Apply** klicken.
5. Nach etwa einer halben Minute auf das Container-Symbol klicken → **WebUI**.

## Was du prüfen kannst

- Die Startseite zeigt „Server und Datenbank: in Ordnung“.
- Unter **Einstellungen** steht die Version 0.1.0, Hell/Dunkel lässt sich umschalten.
- In `/mnt/user/appdata/pdf-wiki/db` liegt die Datenbank.
- Am Handy ist die Navigation unten, am PC links.

## Wenn etwas nicht klappt

Auf das Container-Symbol klicken → **Logs**, und mir den Text schicken.

## Neueren Test-Stand holen

Reiter **Docker** → beim Container **Check for Updates** → **apply update**.
