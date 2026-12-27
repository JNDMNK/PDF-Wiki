# Installation auf Unraid

Die Anmeldung braucht HTTPS mit deiner Domain. Richte nach der Installation den
[Nginx Proxy Manager](NGINX-PROXY-MANAGER.md) ein.

1. In Unraid oben rechts das Terminal öffnen und die Vorlage laden:

   ```sh
   wget -O /boot/config/plugins/dockerMan/templates-user/my-pdf-wiki.xml \
     https://raw.githubusercontent.com/JNDMNK/PDF-Wiki/main/unraid/pdf-wiki.xml
   ```

2. Reiter **Docker** → **Add Container** → bei **Template** den Eintrag `pdf-wiki` wählen.
3. Ist Port 3003 belegt, bei **Web-Port** eine andere Zahl eintragen.
4. Bei **APP_URL** deine Adresse eintragen, z. B. `https://wiki.example.de`. **Apply** klicken.
5. Weiter mit der [Proxy-Anleitung](NGINX-PROXY-MANAGER.md).

## Was du prüfen kannst

- Über die IP-Adresse erscheint nur „Falsche Adresse“ mit dem Link zu deiner Domain.
- Über die Domain richtest du mit dem Code aus den Logs dein Admin-Konto ein.
- Abmelden und wieder anmelden, am PC und am Handy.
- Unter **Einstellungen → Mein Konto** einen zweiten Passkey anlegen.
- Unter **Einstellungen → Benutzer** einen Einladungslink erstellen.
- In der **Bibliothek** ein PDF mit Text und einen Scan hochladen, dann beide Ansichten ansehen.

## Als App aufs Handy

Die Seite im Browser öffnen, dann **Zum Startbildschirm hinzufügen** (iPhone: über das
Teilen-Menü, Android: über das Menü mit den drei Punkten). Die App braucht eine Verbindung zum
Server, sie speichert aus Sicherheitsgründen keine Dokumente auf dem Gerät.

## Sicherung

Siehe [Sicherung und Wiederherstellung](SICHERUNG.md).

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
