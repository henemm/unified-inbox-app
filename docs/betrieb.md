# Betrieb

Grundriss. Die Schritt-für-Schritt-Anleitung (Teil für den Betreiber in einfacher Sprache, Teil für eine Claude-Sitzung auf dem Server) entsteht im Betriebs-Paket in einfacher Sprache.

## Was wo läuft

| Ort | Was |
|---|---|
| Server | der Dienst (Abruf, Datenbank, Web-App, Konnektor), Beeper Server, tägliche Sicherung, die morgendliche Claude-Sitzung |
| Mac zu Hause | kleines Programm für iMessage, schiebt Neues über das private Netz an den Server |
| Handy, Tablet, Rechner | Web-App über das Internet, Anmeldung mit Passkey |
| Claude-App | Konnektor über das Internet |

## Server

- Ein Systemdienst für den Dienst, einer für Beeper Server, ein Zeitgeber für die Sicherung, einer für den Tagesüberblick.
- Einstellungen in einer Datei außerhalb des Repos; Vorlage mit allen Namen in `betrieb/`.
- **Öffentlich** über den vorhandenen Web-Server, unter eigener Unteradresse: nur Web-App mit Schnittstelle und Konnektor, mit Bremsen gegen zu viele Anfragen.
- **Nicht öffentlich:** Beeper Server, die Annahme für iMessage, Verwaltungsbefehle.
- Platzbedarf grob: Text von Zehntausenden Nachrichten liegt im Bereich weniger hundert Megabyte; Anhänge werden nicht dauerhaft gespeichert.

## iMac zu Hause

- Ein Hintergrunddienst, der beim Anmelden startet.
- Einmalige Freigabe „Festplattenvollzugriff“ für dieses Programm.
- Der Mac ist im selben privaten Netz wie der Server.
- Ruhezustand ist unkritisch: Es wird nachgetragen. Damit iMessage zeitnah ankommt, sollte der Mac tagsüber nicht schlafen.

**Anleitung (Einrichten, Prüfen, Entfernen):**

1. **Einrichten:** Im Ordner des Programms auf dem iMac `INBOX_ANNAHME_URL=<Adresse der Annahme> python3 -m imac.einrichten installieren` ausführen; der Schlüssel wird dabei verdeckt abgefragt. Das legt die kleine App „Unified Inbox iMessage“, die Einstellungsdatei (nur für den Besitzer lesbar) und den Startauftrag an und startet ihn.
2. **Festplattenvollzugriff einschalten:** Systemeinstellungen → Datenschutz & Sicherheit → Festplattenvollzugriff → „+“ → im Ordner „Programme“ des Benutzers die App „Unified Inbox iMessage“ hinzufügen und den Schalter einschalten. Das macht der Betreiber selbst; danach den Auftrag einmal neu einrichten (Schritt 1 wiederholen ist harmlos).
3. **Prüfen:** `python3 -m imac.einrichten status` zeigt, ob Hülle, Einstellungen und Auftrag da sind und wie alt die letzte Zeile im Protokoll ist. Auf dem Server steht das Konto „iMessage“ dann auf „läuft“.
4. **Entfernen:** `python3 -m imac.einrichten entfernen` löscht App und Startauftrag; mit `--alles` auch die Einstellungen.

## Einrichtung der Quellen (einmalig)

1. Postfächer (alle): Konten erfassen, app-spezifische Passwörter erzeugen und eintragen; Rückblick 24 Monate.
2. Kalender: ein privater (iCloud) und ein dienstlicher (Google).
3. Beeper: Konto anlegen, Server einrichten, je Netzwerk verbinden (WhatsApp und Signal per QR-Code mit dem Handy, LinkedIn zuletzt).
4. iMac: Programm einrichten (Anleitung im Abschnitt „iMac zu Hause“).
5. Erstes Gerät: Code vom Server holen, Passkey anlegen, Web-App zum Startbildschirm hinzufügen, Mitteilungen einschalten.
6. Gruppen auswählen, Ausnahmen für Claude setzen.
7. Konnektor in der Claude-App verbinden.

## Überwachung

Das größte Betriebsrisiko ist nicht der Absturz, sondern **stilles Fehlen**: Ein Kanal liefert nichts mehr, und niemand merkt es.

- Jeder Abruf meldet seinen Zustand und den Zeitpunkt des letzten Erfolgs.
- Bleibt ein Abruf länger aus als für den Kanal üblich, erscheint ein Hinweis auf „Heute“ und es geht eine Mitteilung.
- Die Sicherung meldet ihren Erfolg an eine Überwachungs-Adresse ; bleibt die Meldung aus, fällt das auf.
- Der Tagesüberblick nennt gestörte Quellen an erster Stelle.
- Gehäufte fehlgeschlagene Anmeldungen und neue Zugänge werden gemeldet.

## Sicherung und Wiederherstellung

- Täglich über die Backup-Schnittstelle von SQLite, geprüft, verschlüsselt, die letzten 14 Stände.
- Eine verschlüsselte Kopie außerhalb des Servers.
- Wiederherstellung wird einmal geübt und beschrieben.
- Im schlimmsten Fall lässt sich fast alles neu abholen. Nicht neu abholbar sind Notizen, Merkmale, bestätigte Zuordnungen, Einschätzungen, Auswahl der Gruppen und Ausnahmen. Sie sind der eigentliche Wert der Sicherung.

## Aktualisieren

- Der Dienst: neue Fassung aus dem Repo, Neustart; Schema-Stufen laufen von selbst.
- Die Web-App kündigt eine neue Version an und wartet auf den Tipp.
- Beeper Server: Aktualisierungen zuerst beobachten, weil sich dessen Schnittstelle ändern kann; der Beeper-Abrufer hat dafür eigene Tests gegen aufgezeichnete, erfundene Antworten.

## Laufende Kosten (grob)

- Server: vorhanden.
- Beeper: kostenlos, solange je Netzwerk ein Konto genügt (drei Netzwerke, fünf sind frei).
- Claude: der Tagesüberblick verbraucht täglich Nutzung aus dem vorhandenen Claude-Abo; die Menge wird im ersten Monat gemessen.
