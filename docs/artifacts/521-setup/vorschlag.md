# #521 Setup aufräumen: Bestand, Möglichkeiten, Verbesserungen

Stand 28.12.2026. Alle Daten in den Bildern sind erfunden. Quelltext: `schirm.js`, `entwurf.css`; Bilder: `aufnehmen.py`.

## Bestand heute (echte App, 9 Quellen, 16 Gruppen, Handy 390 × 844)

Länge 7.102 px, gut 8 Bildschirme. Reihenfolge und Höhe der Abschnitte:

- Quellen 1.386 px, Gruppen 2.231 px (zusammen 51 %)
- Antworten mit Stil und Ausgang 1.063 px, Gelernt 221 px
- Angemeldete Geräte 526 px, Zugänge von Claude 384 px
- Dieses Gerät (Vorrat, Mitteilungen ein/aus, Abmelden) 523 px, Mitteilungen (Anlässe) 459 px, Version 227 px

Dazu kommen „Was ist neu“ (#441), „Als App installieren“ (#481) und das Leseprotokoll (#518).

## Vorbilder

- Paula (`paula/web/app.js#einstellungen`): Menü aus Zeilen mit Symbol, Titel und Stand, jede öffnet ihre eigene Seite. Vorbild für A.
- Frieda (`engine/anmeldung.py#einstellung`): Zeilen mit Wert, die darunter aufklappen. Verworfen: Der PO will Unterseiten, und lange Listen blieben auf derselben Seite.
- Kotoba-line (`client/src/screens/settings.js#draw`): eine lange Seite mit Gruppen. Entspricht heute und B.

Reihenfolge nach BED-09, davor die Abschnitte, die es nur hier gibt (Quellen, Gruppen, Antworten, Gelernt). Rechner nach BED-14: Übersicht links, Seite daneben.

## Möglichkeiten

- **A (Empfehlung): Übersicht, alles in Unterseiten.** Rund 1,2 Bildschirme. Folge: alles auf einen Blick mit Stand, dafür ein Tipp mehr zu Antworten, Geräten und Zugängen.
- **B: nur Quellen und Gruppen als Unterseiten.** Gut 4 Bildschirme. Folge: weniger Umbau, aber die Seite bleibt lang und wächst mit #441, #481 und #518 weiter.

Frühere Entscheidungen: „Was ist neu“ (#441, a und c) bleibt im Inhalt gleich, steht bei A aber auf einer eigenen Seite statt im Abschnitt Version. #518 passt mit beiden dort vorgelegten Möglichkeiten zu A. Keine ADR kippt.

## Verbesserungen

| Nr. | Was | Nutzen | Aufwand |
|---|---|---|---|
| V1 | Gestörte Quelle steht oben, rot statt gelb, mit Grund. Der Dienst kennt den Grund schon, die Seite zeigt ihn nicht; „läuft“ und „gestört“ haben heute dieselbe Farbe. Texte, die auf Server-Einstellungen verweisen, werden umformuliert. | hoch | klein |
| V2 | Entschiedene Gruppen als schmale Zeilen mit Schalter; die Rückfrage beim Abwählen bleibt. Ändert die Karte aus #404 nur für entschiedene Gruppen. | hoch | klein |
| V3 | Fehler: Am Rechner steht der runde Setup-Knopf zusätzlich zur Seitenleiste (`body > header` in `app.css` trifft nicht, die Kopfzeile liegt in `#app`). | mittel | sehr klein |
| V4 | Störungsmitteilung führt direkt zu „Quellen“. | mittel | sehr klein |
| V5 | „Senden einrichten“ führt heute auf eine technische Anleitung; stattdessen ein Satz, was zu tun ist. | mittel | klein |
| V6 | Suchfeld über den Gruppen. | gering, bis die Liste sehr lang wird | klein |

Schon in A enthalten: Mitteilungen stehen an einer Stelle statt an zwei. Fällt eine Abfrage aus, fehlt nur diese Seite; heute bleibt dann die ganze Seite Setup ohne ihre Daten. Beim eigenen Gerät entfällt „Entziehen“ neben „Abmelden“; entzogen wird es von einem anderen Gerät aus.

Empfehlung: A mit V1 bis V5, V6 vorerst nicht.

## Neue sichtbare Texte (Deutsch)

- Überschriften: „Nachrichten“, „Zugang und Geräte“, „Diese App“, „Geräte“, „Andere Geräte“, „Wann“, „Senden“, „Noch nicht entschieden · {n}“, „Entschieden · {n}“
- Zeilen: „{Quelle} ohne Verbindung“, „{n} gestört“, „{n} neu“, „{n} von {m} eingelesen“, „Auf diesem Gerät an“, „{n} verbunden · zuletzt {wann}“, „{n} angemeldet“, „Mit Symbol auf dem Startbildschirm“, „Zuletzt am {Datum}“, „Nur dieses Gerät“
- Mitteilungen, letzter Satz: „… neue Gruppen siehst du unter „Gruppen“.“
