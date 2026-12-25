# Adversary Dialog — suche-personen-termine
Spec: docs/specs/fast/suche-personen-termine.md
Datum: 2026-12-25 00:19

## Checkliste
- [x] **AC-1:** Ein Name findet in einer Anfrage die Person, die Nachrichten mit diesem Namen und die Termine, in denen die Person Teilnehmer ist; die Antwort ist nach `nachrichten`, `personen` und `termine` gegliedert.
- [x] **AC-2:** Personen werden über Namen, Kennungen und Merkmale gefunden; Groß- und Kleinschreibung und Akzente spielen keine Rolle; mehrere Wörter müssen alle vorkommen; Namenstreffer stehen vor Treffern in Kennungen und Merkmalen.
- [x] **AC-3:** Termine werden über Titel, Ort, Veranstalter und Teilnehmer gefunden; abgesagte Termine fehlen; kommende stehen vor vergangenen.
- [x] **AC-4:** Eine vergessene Person und ihre Kennungen werden weder als Person noch über einen Termin gefunden.
- [x] **AC-5:** Für Claude fehlen Personen „Nicht für Claude“ sowie Termine und Nachrichten, die einen verborgenen Teilnehmer oder ein ausgenommenes Konto haben; für den Betreiber bleiben sie sichtbar.
- [x] **AC-6:** `anzahl` begrenzt jede Art einzeln; gibt es mehr Treffer, steht `mehr` auf wahr. Leeres oder zu langes Suchwort liefert dieselben Fehler wie `/api/suche`.
- [x] **AC-7:** `GET` und `POST /api/suche/alles` sind erreichbar wie `/api/suche` (Anmeldung nötig, bei POST das Suchwort im Inhalt); eine Änderung an Daten geschieht nicht (Test: Stand der Datenbank unverändert).
- [x] **AC-8:** Es entsteht keine neue Datenbank-Stufe; die Schnittstelle steht in der Doku.

## Dialog

### Runde 1
**Adversary:** Prüft AC-1 bis AC-8 gegen die Spec und versucht zu brechen. Belege: AC-1 Code reference: inbox/speicher.py:2602 (suche_alles, Gliederung nachrichten/personen/termine); AC-2 Code reference: inbox/speicher.py:2614 und inbox/regeln.py:255 (vergleichstext, casefold ohne Akzente, alle Wörter); AC-3 Code reference: inbox/speicher.py:2625 (abgesagte fehlen, kommende vor vergangenen); AC-4 Code reference: inbox/speicher.py:2626 (Kennungen vergessener Personen entfernt); AC-5 Code reference: inbox/speicher.py:2602 (fuer_claude durchgereicht, test_ac5); AC-6 Code reference: inbox/speicher.py:504 (_begrenzt, mehr) und inbox/regeln.py:244 (gleiche Fehler wie /api/suche); AC-7 Code reference: inbox/dienst.py:296 und inbox/dienst.py:303 (GET/POST, Datenbank unverändert, test_ac7); AC-8 Schema unverändert (test_ac8). Tests: 14 grün, Komplettlauf 1873 bestanden, 0 fehlgeschlagen. Befund F001 (LOW, spec_violation): Doku steht in docs/umsetzung.md und docs/web-app.md, die Spec nannte konnektor.md oder architektur.md.
**Implementierer:** Kein Bruch. F001: die Schnittstellentabelle des Dienstes liegt in docs/umsetzung.md (dort stehen alle /api/-Routen, auch /api/suche), nicht in konnektor.md/architektur.md; Ort ist sinnvoll, Inhalt vollständig.

### Runde 2
**Adversary:** Zweite Runde, Randfälle: Leck über Route für Claude? Code reference: inbox/dienst.py:296 reicht fuer_claude nicht weiter, wie /api/suche (Route nur für Betreiber, Claude-Pfad ist die Speicher-Methode). Vergessene Person im Termintitel: Titeltext, nicht Kennung, spec-konform. Namenstreffer-Sortierung stabil (inbox/speicher.py:2624). Ungültige anzahl (0, -1, x) wird abgelehnt.
**Implementierer:** Bestätigt, keine Änderung nötig; kein offener Befund. Der Konnektor-Anschluss (Claude-Pfad) gehört nicht zu #92.

## Herkunft der Vorbedingungen

Keine Vorbedingungen aus Voreinstellungen; Tests legen ihre erfundenen Daten selbst an.

## Verdict
**VERIFIED**

## Belege
Code reference: inbox/speicher.py:2602
Code reference: inbox/dienst.py:296
Code reference: inbox/regeln.py:255

## Geprüfte Dateien

- sha256:5d018e5ef21cd3e911a8b27a79a311a460a3263585035422e91c36df4d572aa1  inbox/dienst.py
- sha256:8753cef0ea7ecf853a19cfe361dcadafbe9e412ee198e059f8694b0f2e78cc33  inbox/regeln.py
- sha256:b0f51b6780c233edd02267a7ea41d3544186757afda7b34a538be706bfa719e6  inbox/speicher.py

## Prüfbasis

- base: c4d3749061e76d4a90fe03aa47c4b6db3f8cb1b4
- blob:2985b6a33965cea018d79684e180745abf5bda8d  inbox/dienst.py
- blob:f9d815f99c589fbb61a17eb414ed17bc0f365cd3  inbox/regeln.py
- blob:89826c8cc081ab9c6db5e9d625a4cb89eb8eeb7b  inbox/speicher.py
- fp:9d7c87a702efc7d84aaef15029e95497e0ba8b0ef777bd33ca5c6a000d9ed5ce  inbox/dienst.py
- fp:49fd2fe8183f16f7f43df710629868ca2c611457ecba841dc60be5d9308d2842  inbox/regeln.py
- fp:ae8b8907c884182b9773e83a490c4ae99794266ba2eabebbcfa79b150ac51f06  inbox/speicher.py

## Geprüfte Dateien

- sha256:5d018e5ef21cd3e911a8b27a79a311a460a3263585035422e91c36df4d572aa1  inbox/dienst.py
- sha256:8753cef0ea7ecf853a19cfe361dcadafbe9e412ee198e059f8694b0f2e78cc33  inbox/regeln.py
- sha256:b0f51b6780c233edd02267a7ea41d3544186757afda7b34a538be706bfa719e6  inbox/speicher.py

## Prüfbasis

- base: c4d3749061e76d4a90fe03aa47c4b6db3f8cb1b4
- blob:2985b6a33965cea018d79684e180745abf5bda8d  inbox/dienst.py
- blob:f9d815f99c589fbb61a17eb414ed17bc0f365cd3  inbox/regeln.py
- blob:89826c8cc081ab9c6db5e9d625a4cb89eb8eeb7b  inbox/speicher.py
- fp:9d7c87a702efc7d84aaef15029e95497e0ba8b0ef777bd33ca5c6a000d9ed5ce  inbox/dienst.py
- fp:49fd2fe8183f16f7f43df710629868ca2c611457ecba841dc60be5d9308d2842  inbox/regeln.py
- fp:ae8b8907c884182b9773e83a490c4ae99794266ba2eabebbcfa79b150ac51f06  inbox/speicher.py
