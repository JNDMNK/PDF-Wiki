# Änderungen

## 0.2.0

### Neu

- Anmeldung in zwei Schritten: Passwort und Passkey, mit einmaligen Wiederherstellungscodes.
- Einrichtung des Admin-Kontos mit einem Code aus dem Container-Log.
- Rollen Admin, Bearbeiter und Leser; Einladungslinks mit Ablaufzeit.
- Mein Konto: Passkeys, Passwort, Codes und angemeldete Geräte verwalten.
- Admin: Benutzer verwalten, Zugänge zurücksetzen, Protokoll ansehen.
- Anleitung für den Nginx Proxy Manager.

### Das musst du beachten

- Die Anmeldung funktioniert nur über HTTPS mit deiner Domain. Trage sie bei `APP_URL` ein und
  richte den Nginx Proxy Manager ein. Über die IP-Adresse zeigt die App nur noch einen Hinweis.

## 0.1.0

### Neu

- Grundgerüst der App als Docker-Container für amd64 und arm64.
- Oberfläche für Handy, Tablet und PC mit hellem und dunklem Modus.
- Datenbank mit automatischer Sicherung vor jedem Update.
- Unraid-Vorlage mit Container-Bild und docker-compose.yml, die App läuft auf Port 3003.
