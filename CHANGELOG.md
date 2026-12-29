# Änderungen

## 1.1.0

### Neu

- Eine neue PDF-Ausgabe mit der alten vergleichen: Änderungen sind auf beiden Originalseiten rot und grün markiert, neue, entfallene und nur in der Zeichnung geänderte Seiten werden genannt.
- Erst nach der Prüfung die alte durch die neue ersetzen oder die neue verwerfen. Die alte bleibt unter „Ausgaben“ abrufbar, und frühere Ausgaben lassen sich jederzeit vergleichen.
- Beim Ersetzen Notizen übernehmen, deren Stelle noch vorhanden ist.

### Geändert

- Eine neue Ausgabe ersetzt nicht mehr sofort. Bis zur Prüfung sehen Leser und Suche die bisherige.
- Unraid-Vorlage und docker-compose.yml nutzen die neueste veröffentlichte Version (`:latest`) statt des Test-Stands.
- Pakete aktualisiert: FastAPI 0.170.2 im Server, setup-python v7 beim automatischen Bauen.
- Beim Bauen des Images werden die Sicherheitsupdates von Debian eingespielt.

## 1.0.0

Die erste vollständige Fassung.

### Neu

- Sicherung per Knopf und nach Zeitplan, Herunterladen und Wiederherstellen.
- Übersicht „Status und System“ für Admins.
- Als App auf dem Startbildschirm installierbar.
- Umschalter Hell/Dunkel oben auf jeder Seite und große Suche auf der Startseite.

### Behoben

- Gekaufte Normen mit senkrechtem Download-Vermerk am Rand zerfielen in der Leseansicht in einzelne Buchstaben. Der Vermerk wird jetzt weggelassen (im Original bleibt er).
- Inhaltsverzeichnisse erschienen als Bildstreifen statt als Text.
- Quer gesetzte Inhalte mitten auf der Seite erscheinen als Bildausschnitt.
- Abschnittsnummern landeten bei manchen PDFs im vorherigen Absatz, Bildausschnitte zeigten die Nachbarzeile und einzelne Wörter fehlten in der Leseansicht. Ursache waren falsche Schriftangaben im PDF.
- Bei beschnittenen Seiten saßen Bildausschnitte und Markierungen der Suche versetzt.
- Als Ausgabedatum wurde manchmal das der abgelösten Ausgabe vorgeschlagen.
- Bei manchen PDFs zerfielen Wörter durch falsche Leerzeichen („Be isp ie l“) und die Suche fand sie nicht. Solche Seiten werden jetzt per Texterkennung gelesen.
- Der Titel eines Dokuments wechselte bei jeder Neuverarbeitung. Er ist jetzt der Name der hochgeladenen Datei ohne „.pdf“; von Hand geänderte Titel bleiben.
- Per Texterkennung gelesene Seiten mit Tabellen erschienen ganz als Bild. Der Fließtext erscheint jetzt als Text.
- Eine leere Seite oder eine Seite nur mit Tabelle oder Zeichnung konnte die Verarbeitung des ganzen Dokuments abbrechen. Lässt sich eine Seite nicht auswerten, erscheint sie jetzt als Bild.
- Die Felder „Bearbeiten“, „Notizen“ und „Inhaltsverzeichnis“ brauchen viel weniger Platz.
- Vorhandene PDFs werden nach dem Update einmal von selbst neu verarbeitet.
- Die Bibliothek und der Editor ließen sich seitlich verschieben.

### Das musst du beachten

- Ab jetzt sichert die App einmal pro Woche von selbst. Die Sicherungen brauchen etwa so viel Platz
  wie deine Daten, mal drei. Ändern kannst du das unter **Einstellungen → Sicherung**.

## 0.5.0

### Neu

- Notizen zu einer Seite oder zu markiertem Text, auch mit dem Finger am Handy. Nur für dich oder für alle.
- Eigene Beiträge mit Überschriften, Listen, Tabellen, Bildern und Hinweiskästen.
- Verweise auf Dokumente (auch auf eine bestimmte Seite) und auf andere Beiträge. Am Ziel steht, wer dorthin verlinkt.
- Beiträge speichern sich beim Schreiben als Entwurf und lassen sich aus dem Verlauf zurückholen.
- Unterseiten und Tags für Beiträge.
- Die Suche findet auch Beiträge und Notizen und lässt sich nach PDF, Beitrag oder Notiz filtern.

## 0.4.0

### Neu

- Suche über PDF-Texte, Titel, Dokumentnummern, Beschreibungen und Tags, auf jeder Seite oben und mit Strg+K.
- Findet Wortteile, Umlaute in beiden Schreibweisen, am Zeilenende getrennte Wörter, kurze Begriffe wie FI oder PE, Nummern in verschiedenen Schreibweisen und genaue Wortgruppen.
- Treffer nach Dokument gruppiert mit Seitenzahl und Ausschnitt; Sprung zur Fundstelle mit Markierung in Lese- und Originalansicht, vor und zurück.
- Filter nach Tags und ersetzten Ausgaben.

### Geändert

- Bereits hochgeladene PDFs werden nach dem Update einmal neu verarbeitet.
- Bildausschnitte sind seitlich breiter, damit nichts abgeschnitten wird.

## 0.3.0

### Neu

- PDFs hochladen (auch mehrere), mit Fortschritt, Status, „Erneut versuchen“ und Erkennung doppelter Dateien.
- Verarbeitung im Hintergrund mit Texterkennung (Deutsch und Englisch) für Seiten ohne Text.
- Leseansicht mit Inhaltsverzeichnis und Originalansicht mit Zoom; beim Umschalten bleibt die Seite.
- Tabellen, Formeln, Zeichnungen und unsichere Zahlen erscheinen als Bildausschnitt aus dem Original.
- Bibliothek mit Liste und Kacheln, Sortierung, Tag-Filter, Papierkorb.
- Neue Ausgaben eines Dokuments; ältere bleiben lesbar und sind als „ersetzt“ markiert.
- Tags mit Farbe, umbenennen und zusammenführen.
- Startseite mit angehefteten, zuletzt geöffneten und neuen Dokumenten.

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
