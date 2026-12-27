# Einrichtung mit dem Nginx Proxy Manager

Die Anmeldung mit Passkey funktioniert nur über **HTTPS mit einer eigenen Domain oder Subdomain**,
zum Beispiel `wiki.example.de`. Ein Unterordner wie `example.de/wiki` geht nicht.

Wähle die Adresse mit Bedacht: **Passkeys gelten nur für diese Domain.** Änderst du sie später,
müssen alle Passkeys neu angelegt werden.

## 1. Domain

Lege bei deinem Domain-Anbieter einen DNS-Eintrag an, der `wiki.example.de` auf deinen Anschluss
zeigt (so wie bei deinen anderen Diensten hinter dem Proxy).

## 2. Proxy Host anlegen

Im Nginx Proxy Manager: **Hosts → Proxy Hosts → Add Proxy Host**.

Reiter **Details**:

| Feld | Wert |
| --- | --- |
| Domain Names | `wiki.example.de` |
| Scheme | `http` |
| Forward Hostname / IP | IP-Adresse deines Unraid-Servers |
| Forward Port | `3003` |
| Block Common Exploits | an |

Reiter **SSL**: **Request a new SSL Certificate**, dazu **Force SSL** und **HTTP/2 Support** an.

Reiter **Advanced** (bei neueren Versionen das Zahnrad), in das Textfeld:

```nginx
client_max_body_size 200m;     # größte Datei beim Hochladen, passend zu MAX_UPLOAD_MB
client_body_timeout 300s;      # Zeit für langsame Uploads
proxy_send_timeout 300s;
proxy_read_timeout 300s;
```

**Save** klicken.

## 3. App einstellen

Unraid: Reiter **Docker** → Container `pdf-wiki` → **Edit**.

- **APP_URL**: `https://wiki.example.de` (genau deine Adresse, ohne Schrägstrich am Ende)

**Apply** klicken. Öffne dann `https://wiki.example.de`. Es erscheint „App einrichten“. Den
Einrichtungscode findest du unter dem Container-Symbol → **Logs**.

## 4. Vertrauenswürdigen Proxy eintragen

Damit die App die echte Adresse der Besucher sieht (für Protokoll und Anmeldebremse):

1. Melde dich an und öffne **Einstellungen → Protokoll**.
2. Am Ende des Eintrags „Angemeldet“ steht eine IP-Adresse. Ohne diese Einstellung ist das die
   Adresse, mit der der Proxy bei der App ankommt.
3. Trage genau diese IP beim Container unter **Vertrauenswürdige Proxys** ein und klicke **Apply**.
4. Nach dem nächsten Anmelden steht im Protokoll deine eigene Adresse.

Nach einem Neustart des Proxy Managers kann sich seine interne IP ändern. Steht im Protokoll wieder
bei allen dieselbe Adresse, trage die neue ein.

## Wenn etwas nicht klappt

| Meldung | Ursache |
| --- | --- |
| „Falsche Adresse“ | Die Adresse im Browser ist nicht genau die aus `APP_URL`. |
| „502 Bad Gateway“ | IP oder Port im Proxy Host stimmen nicht, oder der Container läuft nicht. |
| „413 Request Entity Too Large“ | `client_max_body_size` fehlt im Reiter Advanced. |

## Admin ausgesperrt

Im Unraid-Terminal (statt `jan` dein Benutzername):

```sh
docker exec -it pdf-wiki python -m app.cli reset-admin jan
```

Der Befehl gibt einen Link aus, der eine Stunde gilt. Dort vergibst du ein neues Passwort und
legst einen neuen Passkey an.
