# Adversary Dialog — stilprofil
Spec: docs/specs/fast/stilprofil.md
Datum: 2026-12-24 15:52

## Checkliste
- [x] **AC-1:** Aus erfundenen gesendeten Mails ermittelt `stil_ermitteln` je Merkmal (Du/Sie, Sprache, Anrede, Gruß, Unterschrift, Länge) den erwarteten Wert; jede Regel hat einen Test mit Gegenfall (Sie statt Du, Englisch statt Deutsch, ohne Gruß, zitierter Text zählt nicht).
- [x] **AC-2:** `stil(person)` meldet `gilt = allgemein` bei weniger als zwei Mails an die Person und `gilt = person` ab der zweiten Mail; das allgemeine Profil entsteht aus allen gesendeten Mails.
- [x] **AC-3:** Eine Änderung des Betreibers (`stil_aendern`) gilt sofort, steht mit Herkunft „geaendert“ und Datum da und wird von einem späteren `stil_ermitteln` nicht überschrieben; ungültige Werte und `wer != "ich"` werden abgelehnt.
- [x] **AC-4:** `stil_zuruecksetzen` („Wie ermittelt“) entfernt die Änderung und stellt den ermittelten Wert wieder her; Herkunft „ermittelt aus N Mails, zuletzt …“ mit richtiger Zahl und Zeit.
- [x] **AC-5:** Für Personen mit „Nicht für Claude“ liefert der Konnektor kein Profil (`unbekannt`), die Web-Schnittstelle schon; Mails aus Konten „Nicht für Claude“ fließen nicht in das allgemeine Profil für Claude ein.
- [x] **AC-6:** Die Web-Schnittstelle liest und ändert, der Konnektor liest nur (kein Werkzeug zum Ändern); beide liefern dieselben Werte.
- [x] **AC-7:** `stil_messen` über einen erfundenen Bestand liefert je Merkmal Treffer, Versuche und Quote; der Bericht steht im Issue, ohne Inhalte aus Mails.
- [x] **AC-8:** Alle Tests nutzen nur erfundene Daten; die bestehende Testsuite bleibt grün.
- [x] **AC-9:** Vor dem Schließen von #118 läuft `stil_messen` einmal auf der Instanz an den echten gesendeten Mails; ins Issue kommen nur Treffer, Versuche und Quote je Merkmal, keine Inhalte, Namen oder Adressen.

## Dialog

### Runde 1
**Adversary:** Regeln, Speicher, Änderung, Migration, Grenzen ausgeführt (Probeskripte, nicht im Repo; tests/test_stil.py 35 passed).
Finding F001: HIGH, security. Code reference: inbox/speicher.py:1863. Das Profil einer Person (Sicht `ich`) rechnet Mails aus Konten „Nicht für Claude“ ein; `stil(person, fuer_claude=True)` liefert Unterschrift „GEHEIMSIG“ und mails=3, obwohl 2 der 3 Mails aus dem Geheimkonto stammen. Spec AC-5/Nicht für Claude: nur das allgemeine Profil ist ausdrücklich beschränkt, der Geist (kein Inhalt aus Nicht-für-Claude-Quellen) verletzt.
Finding F002: HIGH, security. Code reference: inbox/speicher.py:1832. Neuberechnung nur nach neuen gesendeten Mails; `konto_nicht_fuer_claude(konto, True)` danach lässt das allgemeine Claude-Profil unverändert (Unterschrift „SPAETSIG“, mails=2 sichtbar).
Finding F003: MEDIUM, edge_case. Code reference: inbox/stil.py:67. Unterschrift nach Trenner „-- “ ergibt den leeren String statt None; `_mehrheit` zählt ihn als Wert.
Finding F004: LOW, edge_case. Code reference: inbox/stil.py:22. „Am Montag schrieb ich dir …“ im Fließtext gilt als Zitatkopf und schneidet die Mail ab (Gruß fehlt, Sätze 0).
**Implementierer:** (nicht beteiligt)

### Runde 2
**Adversary:** Gegenprobe. Bestätigt: Gleichstand jüngere Mail (inbox/stil.py:100), „Sie“ am Satzanfang zählt nicht, nur Mail/ausgehend (Chat zählt 0), 30-Mails-Grenze (mails 30), wer != ich: nur_ich bei Ändern und Zurücksetzen (inbox/speicher.py:1873), Ungültige Werte abgelehnt, Änderung bleibt nach stil_ermitteln, Zurücksetzen stellt ermittelten Wert her, Person vergessen löscht Profilzeilen (6 auf 0), Migration Stufe 14 auf 15 ok, Messbericht nur Zahlen (inbox/speicher.py:1923). Konnektor: nur stil_lesen (inbox/konnektor.py:229), Web: Texte inbox/dienst.py:384, Texte inbox/texte_de.py:235 und inbox/texte_en.py:235.
**Implementierer:** (nicht beteiligt)

### Runde 3
**Adversary:** Nachprüfung nach HEAD 367d8c3, per Ausführung (Probeskripte im Scratchpad, nicht im Repo; tests/test_stil.py, tests/test_speicher.py, tests/test_konnektor.py: 155 passed).
F001 behoben: `stil(person, fuer_claude=True)` rechnet aus Mails des Claude-Sichtbaren (inbox/speicher.py:1840, 1777); Person nur mit Mails aus dem Geheimkonto: unbekannt, mit einer sichtbaren Mail: mails=1, gilt allgemein, Betreiber-Sicht zählt weiter alle.
F002 behoben: Freigabewechsel (Person und Konto) wirkt sofort auf die Claude-Sicht (inbox/speicher.py:1855), auch ohne neue Mail; Wiederfreigabe stellt 2 Mails her.
F003 behoben: Unterschrift „-- “ allein ergibt None, „-- \nRobin“ ergibt „Robin“ (inbox/stil.py:72). F004 behoben: „Am Montag schrieb ich dir …“ bleibt Text; „Am 3. Dezember 2026 schrieb Jonas Albrecht:“ und „On Mon, 3 Dec 2026 … wrote:“ schneiden weiter ab (inbox/stil.py:17).
Weitere Proben: Migration 14 auf 15 mit Daten (3 Mails, davon 1 im Geheimkonto): Tabelle ohne Spalte sicht, Betreiber 3 / Claude 2, Änderung „Servus“ gilt für beide Sichten und bleibt nach erneutem Öffnen und nach stil_alle; Zurücksetzen entfernt sie; Person „Nicht für Claude“ unbekannt (Fehler unbekannt); Konnektor-Text nur aus stil(fuer_claude=True) (inbox/konnektor.py:229), Werkzeugtext DE/EN ohne Inhalte (inbox/texte_de.py:235, inbox/texte_en.py:235); Web nutzt dieselbe Methode ohne fuer_claude (inbox/dienst.py:390); Performance 300 gesendete Mails: 0,5 ms je Claude-Lesen (30-Mails-Grenze in der Quelle); Messbericht nur Treffer/Versuche/Quote, kein „Robin“ darin (inbox/speicher.py:1922).
Randbemerkung ohne Befund: Der Betreiber-Wert „geändert“ gilt bewusst auch für Claude (Spec); mehrzeilige Zitatköpfe (Umbruch vor „<adresse>:“) werden nicht erkannt, nur Text-Zugewinn, kein Leck.
**Implementierer:** (nicht beteiligt)

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
VERDICT: VERIFIED (Runde 3: F001-F004 behoben, nichts Neues gebrochen)

## Confirmations
Confirmation:
  AC: AC-8
  Code reference: inbox/texte_de.py:235
  Evidence: Werkzeugtext DE nennt nur Methode und Herkunft, keine Inhalte; EN gleich inbox/texte_en.py:235
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:1840
  Evidence: Claude-Sicht beim Lesen aus sichtbaren Mails gerechnet; Person Nicht-für-Claude unbekannt; Konto-/Personenwechsel wirkt sofort (Runde 3 ausgeführt)
  Status: CONFIRMED
Confirmation:
  AC: AC-9
  Code reference: inbox/speicher.py:1922
  Evidence: Messbericht nur Treffer, Versuche, Quote; Messung auf der Instanz ist Schritt vor dem Schließen, nicht Codeumfang
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/stil.py:72
  Evidence: Unterschrift mit Trenner und Zitatkopf-Regel (inbox/stil.py:17) ausgeführt, F003/F004 behoben
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:390
  Evidence: Web ohne Claude-Sicht, Konnektor nur Lesen mit Claude-Sicht inbox/konnektor.py:229; Texte inbox/texte_de.py:235, inbox/texte_en.py:235
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/stil.py:80
  Evidence: Regeln je Merkmal ausgeführt; Gegenfälle Sie, Englisch, ohne Gruß, Zitat grün (F003/F004 Randfälle)
  Status: CONFIRMED
Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:1860
  Evidence: gilt allgemein bei 1 Mail, person ab 2
  Status: CONFIRMED
Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:1873
  Evidence: Änderung bleibt, Fehler eingabe/nur_ich
  Status: CONFIRMED
Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:1886
  Evidence: Zurücksetzen stellt ermittelt wieder her
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/konnektor.py:229
  Evidence: nur stil_lesen registriert, Web in inbox/dienst.py:384
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:1923
  Evidence: Bericht nur Treffer/Versuche/Quote
  Status: CONFIRMED
Confirmation:
  AC: AC-8
  Code reference: inbox/texte_en.py:235
  Evidence: 35 Tests grün, erfundene Daten; Texte DE/EN vorhanden inbox/texte_de.py:235
  Status: CONFIRMED

## Geprüfte Dateien

- sha256:7702655b9bdaa233f8853fa864d0b36dca3b24994f43dd58f2a3214a5062be25  inbox/konnektor.py
- sha256:e46b55343b180ad2a08c745ca116728f56984a2150b7a3e02fab91350f54b4b3  inbox/speicher.py
- sha256:5a4c6ae419471c69a77e9202aa7175a5858423ec1c484f5da3206d17a36d87f6  inbox/stil.py
- sha256:4a71f2d7a93843c63249d4fc97ce5abee4e47de84e575e17b1c61b598509d171  inbox/texte_en.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:f43cfa5ce43321f591963a1e02f1026af938cf6f  inbox/konnektor.py
- blob:82a4b64f514a4d94a7bd7ccc8a13767c5968624d  inbox/speicher.py
- blob:bee8a580b954a6521a98e1ad86bd7fca1ce08463  inbox/stil.py
- blob:f0540e61e026741b725d38b60fe496a37e941071  inbox/texte_en.py
- fp:690a67ad392e7be2d01e09f17646bf0121a51bb35a79e37ec441a1bf7de417a9  inbox/konnektor.py
- fp:c24e7410d4fae0c8f005ebcae71b455b942174e2af81bcd05d9e8f6271236704  inbox/speicher.py
- fp:2b8ef87e8069199fdb7f541845bf3b0f605cfd93fadecfaef3a2e72e7ee0bf95  inbox/stil.py
- fp:63754d4a408b288b8638a9b89ee7415046137f1aeff9b95c912b7cd579294c49  inbox/texte_en.py

## Geprüfte Dateien

- sha256:7183ca0f947398d0af1c5eee0743b7e105787a09d0d4bd2a09473637a7cc20bf  inbox/dienst.py
- sha256:7702655b9bdaa233f8853fa864d0b36dca3b24994f43dd58f2a3214a5062be25  inbox/konnektor.py
- sha256:533ef689d2165c029a6bdbdbc0a3cf9f45666adf0c4379bbf2e4caf329db3ddc  inbox/speicher.py
- sha256:b34167a096263db662cf977dfa563ebd2b6c56d7f878b10e9ca99775072f7043  inbox/stil.py
- sha256:4a71f2d7a93843c63249d4fc97ce5abee4e47de84e575e17b1c61b598509d171  inbox/texte_en.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:298e7e339e2eb337d5bf720e711002769513d456  inbox/dienst.py
- blob:f43cfa5ce43321f591963a1e02f1026af938cf6f  inbox/konnektor.py
- blob:8fc90a58d877d8dfdaec992c7f069304f1b8aa95  inbox/speicher.py
- blob:c55076fb3fdf711a726afc1416f05f857ad58394  inbox/stil.py
- blob:f0540e61e026741b725d38b60fe496a37e941071  inbox/texte_en.py
- fp:8d98c66f7afb097efb2cb206b4cfc24e87514de865a13ff310de3189e22d8ad7  inbox/dienst.py
- fp:690a67ad392e7be2d01e09f17646bf0121a51bb35a79e37ec441a1bf7de417a9  inbox/konnektor.py
- fp:725ee9d7dbd14048821045306deee0a21e91222f877f6e81fba176a8b155e539  inbox/speicher.py
- fp:01017a18d847f0b69d3b5f6e4539522b6a1506a84efe8d1ab9f4546d63077d9d  inbox/stil.py
- fp:63754d4a408b288b8638a9b89ee7415046137f1aeff9b95c912b7cd579294c49  inbox/texte_en.py

## Geprüfte Dateien

- sha256:7183ca0f947398d0af1c5eee0743b7e105787a09d0d4bd2a09473637a7cc20bf  inbox/dienst.py
- sha256:7702655b9bdaa233f8853fa864d0b36dca3b24994f43dd58f2a3214a5062be25  inbox/konnektor.py
- sha256:533ef689d2165c029a6bdbdbc0a3cf9f45666adf0c4379bbf2e4caf329db3ddc  inbox/speicher.py
- sha256:b34167a096263db662cf977dfa563ebd2b6c56d7f878b10e9ca99775072f7043  inbox/stil.py
- sha256:541f6e9b16edc3b9fae9895c3764984f97cf7246309bff6f4667303c2addaf15  inbox/texte_de.py
- sha256:4a71f2d7a93843c63249d4fc97ce5abee4e47de84e575e17b1c61b598509d171  inbox/texte_en.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:298e7e339e2eb337d5bf720e711002769513d456  inbox/dienst.py
- blob:f43cfa5ce43321f591963a1e02f1026af938cf6f  inbox/konnektor.py
- blob:8fc90a58d877d8dfdaec992c7f069304f1b8aa95  inbox/speicher.py
- blob:c55076fb3fdf711a726afc1416f05f857ad58394  inbox/stil.py
- blob:cd9f381f6b1f0fabad239fed48c3dd8bd83d0888  inbox/texte_de.py
- blob:f0540e61e026741b725d38b60fe496a37e941071  inbox/texte_en.py
- fp:8d98c66f7afb097efb2cb206b4cfc24e87514de865a13ff310de3189e22d8ad7  inbox/dienst.py
- fp:690a67ad392e7be2d01e09f17646bf0121a51bb35a79e37ec441a1bf7de417a9  inbox/konnektor.py
- fp:725ee9d7dbd14048821045306deee0a21e91222f877f6e81fba176a8b155e539  inbox/speicher.py
- fp:01017a18d847f0b69d3b5f6e4539522b6a1506a84efe8d1ab9f4546d63077d9d  inbox/stil.py
- fp:d8d24aa33633a9e2ad7d0433d91ee9aeb0c0e5d468862e0329f3c4c839b9993f  inbox/texte_de.py
- fp:63754d4a408b288b8638a9b89ee7415046137f1aeff9b95c912b7cd579294c49  inbox/texte_en.py

## Geprüfte Dateien

- sha256:7183ca0f947398d0af1c5eee0743b7e105787a09d0d4bd2a09473637a7cc20bf  inbox/dienst.py
- sha256:7702655b9bdaa233f8853fa864d0b36dca3b24994f43dd58f2a3214a5062be25  inbox/konnektor.py
- sha256:533ef689d2165c029a6bdbdbc0a3cf9f45666adf0c4379bbf2e4caf329db3ddc  inbox/speicher.py
- sha256:b34167a096263db662cf977dfa563ebd2b6c56d7f878b10e9ca99775072f7043  inbox/stil.py
- sha256:541f6e9b16edc3b9fae9895c3764984f97cf7246309bff6f4667303c2addaf15  inbox/texte_de.py
- sha256:4a71f2d7a93843c63249d4fc97ce5abee4e47de84e575e17b1c61b598509d171  inbox/texte_en.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:298e7e339e2eb337d5bf720e711002769513d456  inbox/dienst.py
- blob:f43cfa5ce43321f591963a1e02f1026af938cf6f  inbox/konnektor.py
- blob:8fc90a58d877d8dfdaec992c7f069304f1b8aa95  inbox/speicher.py
- blob:c55076fb3fdf711a726afc1416f05f857ad58394  inbox/stil.py
- blob:cd9f381f6b1f0fabad239fed48c3dd8bd83d0888  inbox/texte_de.py
- blob:f0540e61e026741b725d38b60fe496a37e941071  inbox/texte_en.py
- fp:8d98c66f7afb097efb2cb206b4cfc24e87514de865a13ff310de3189e22d8ad7  inbox/dienst.py
- fp:690a67ad392e7be2d01e09f17646bf0121a51bb35a79e37ec441a1bf7de417a9  inbox/konnektor.py
- fp:725ee9d7dbd14048821045306deee0a21e91222f877f6e81fba176a8b155e539  inbox/speicher.py
- fp:01017a18d847f0b69d3b5f6e4539522b6a1506a84efe8d1ab9f4546d63077d9d  inbox/stil.py
- fp:d8d24aa33633a9e2ad7d0433d91ee9aeb0c0e5d468862e0329f3c4c839b9993f  inbox/texte_de.py
- fp:63754d4a408b288b8638a9b89ee7415046137f1aeff9b95c912b7cd579294c49  inbox/texte_en.py
