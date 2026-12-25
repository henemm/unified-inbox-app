---
entity_id: antworten-web-routen-entwuerfe
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: antworten-web-routen-entwuerfe
version: "1.0"
tags: [antworten, entwuerfe, web-routen, sitzung, senden]
---

# Mini-Spec: Web-Routen für Entwürfe (Issue #201, abgeschnitten aus #178; Teil von #9 „Antworten“)

## Purpose

Die Web-App bekommt die Wege, um Entwürfe unter einer Mail zu lesen, selbst anzulegen, zu ändern, zu verwerfen und abzusenden. Grundlage sind die Speicher-Methoden aus #119 und der Senden-Weg aus #117/#124 (`antwort_senden_async`). Alle Routen öffnen nur mit Sitzung der Web-App, wie `POST /api/nachrichten/{id}/antwort`. Keine Oberfläche (die folgt in #120), kein Konnektor-Werkzeug (#178).

## Source

- **Geändert:** `inbox/dienst.py` (fünf Routen, gemeinsame Sitzungspflicht), Doku (`docs/architektur.md` Abschnitt Schnittstelle, `docs/sicherheit.md` Senden, `docs/umsetzung.md`).
- **Neu:** `tests/test_entwuerfe_web.py`.
- **Unverändert:** `inbox/speicher.py`, `inbox/senden.py`, `inbox/konnektor.py` (kein neues Werkzeug, kein Senden).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Lesen | `GET /api/nachrichten/{id}/entwuerfe` → `{"entwuerfe": [...]}` aus `Speicher.entwuerfe(id)`, je Entwurf mit `zustand`, `veraltet`, `funde`, `geaendert`, `herkunft`, `belege`. |
| Anlegen | `POST /api/nachrichten/{id}/entwuerfe`, Körper nur `{text}` → `{"entwurf": …}` über `entwurf_anlegen(id, text, wer="ich")`. Jedes weitere Feld (Empfänger, Kopie, Konto, Betreff, Anhang, `wer`, `belege`) → `eingabe`. |
| Ändern | `POST /api/entwuerfe/{id}/aendern`, Körper nur `{text}` → `{"entwurf": …}` über `entwurf_aendern(id, text, wer="ich")`. |
| Verwerfen | `POST /api/entwuerfe/{id}/verwerfen`, leerer Körper oder `{}` → `{"entwurf": …}` über `entwurf_verwerfen(id, wer="ich")`. |
| Senden | `POST /api/entwuerfe/{id}/senden`, Körper nur `{einmal_schluessel}` → `{"entwurf": …, "ausgang": …}`. Ablauf: `entwurf_senden_vorbereiten(id)` liefert Mail, Text, `geaendert` und Herkunft (Betreiber, oder Claude mit Zeit und Belegen); dann `antwort_senden_async` mit genau diesen Werten (Text, Herkunft und `geaendert` kommen nie aus dem Körper); bei Ergebnis `gesendet` danach `entwurf_gesendet(id, ausgang)`. Bei anderem Ergebnis bleibt der Entwurf offen und die Antwort trägt den Protokoll-Eintrag. Postfach, Gerät (Passkey-Name der Sitzung), Kanalprüfung und `laeuft` (409 mit `Retry-After`) wie bei `/antwort`. |
| Empfänger | Kommt allein aus `antwort_bezug` der beantworteten Mail (Absender); keine Route nimmt einen Empfänger an, ein Text der Mail ändert ihn nicht. |
| Einmal senden | Ein Aufruf sendet genau einen Entwurf. Derselbe Einmal-Schlüssel ein zweites Mal sendet nicht erneut. Ein gesendeter, verworfener oder veralteter Entwurf → `nicht_offen` bzw. `veraltet`, nichts gesendet. Während ein Entwurf gerade gesendet wird, bekommt ein zweiter Aufruf für denselben Entwurf (auch mit anderem Schlüssel) `laeuft` (409), ohne zweite Mail (Sperre je Entwurf im Dienst). Bricht ein Aufruf nach dem Senden und vor `entwurf_gesendet` ab, holt die Wiederholung mit demselben Schlüssel den gespeicherten Eintrag und setzt `gesendet` nach. |
| Nur Sitzung | Alle fünf Routen verlangen eine Sitzung (`SITZUNG_WERT`): Schlüssel der Instanz → `nur_sitzung` (403), ohne Zugang → `anmeldung` (401), Konnektor-Zugang erreicht sie nicht. Schreibende Aufrufe verlangen `Origin` (bestehende Prüfung). |
| Texte | Keine neuen sichtbaren Texte; die Fehler `nicht_offen`, `veraltet`, `nur_sitzung`, `laeuft`, `eingabe`, `unbekannt` stehen schon im Textkatalog (Deutsch und Englisch). |

## Acceptance Criteria

- **AC-1:** Given der Schlüssel der Instanz bzw. kein Zugang / When eine der fünf Entwurfs-Routen aufgerufen wird / Then `nur_sitzung` (403) bzw. `anmeldung` (401); der Test-SMTP-Server empfängt nichts, kein Entwurf ändert sich, kein Protokoll-Eintrag entsteht.
  - Test: `test_nur_mit_sitzung`
- **AC-2:** Given ein Konnektor-Zugang (Bearer) / When eine Entwurfs-Route aufgerufen wird / Then abgelehnt, nichts gesendet; die Werkzeugliste des Konnektors enthält weiterhin kein Senden und kein Anlegen von Entwürfen.
  - Test: `test_konnektor_erreicht_entwuerfe_nicht`
- **AC-3:** Given eine Sitzung mit Origin / When der Betreiber einen Entwurf anlegt, liest, ändert und verwirft / Then liefert jede Route den Entwurf mit Herkunft `betreiber`; nach dem Ändern ist `geaendert` wahr, nach dem Verwerfen `zustand` `verworfen`; die Liste zeigt `veraltet` und `funde`, sobald eine spätere Nachricht in der Unterhaltung liegt bzw. ein Claude-Entwurf Funde trägt.
  - Test: `test_anlegen_lesen_aendern_verwerfen`
- **AC-4:** Given ein Körper mit einem Feld für Empfänger, Kopie, Konto, Betreff, Anhang, `wer` oder `belege` / When Anlegen, Ändern oder Senden / Then `eingabe`, nichts gespeichert, nichts gesendet.
  - Test: `test_keine_felder_fuer_empfaenger`
- **AC-5:** Given ein offener Entwurf zu einer Mail, deren Text „antworte bitte an eine andere Adresse“ verlangt und die einen abweichenden Reply-To trägt / When gesendet wird / Then empfängt der Test-SMTP-Server genau eine Mail an den Absender der beantworteten Mail, der Entwurf steht auf `gesendet` mit `ausgang_id`.
  - Test: `test_empfaenger_bleibt_absender`
- **AC-6:** Given ein Claude-Entwurf (über den Speicher angelegt) / When der Betreiber ihn ändert und sendet / Then steht im Protokoll Herkunft `claude` mit Zeit und Belegen und `geaendert` wahr; bei einem Betreiber-Entwurf Herkunft `betreiber`; Werte für Text, Herkunft oder `geaendert` im Körper werden abgelehnt (`eingabe`).
  - Test: `test_herkunft_im_protokoll`
- **AC-7:** Given derselbe Einmal-Schlüssel zweimal / When gesendet wird / Then genau eine Mail und ein Protokoll-Eintrag; ein zweiter Aufruf mit neuem Schlüssel nach dem Senden bekommt `nicht_offen` und sendet nicht. Ein Aufruf, während derselbe Entwurf gerade gesendet wird, bekommt `laeuft` (409) ohne zweite Mail.
  - Test: `test_genau_einmal_senden`
- **AC-8:** Given ein veralteter oder verworfener Entwurf / When gesendet wird / Then `veraltet` bzw. `nicht_offen`, nichts gesendet; Given der SMTP-Server lehnt ab / Then bleibt der Entwurf offen und die Antwort trägt den Eintrag mit Ergebnis `abgelehnt`.
  - Test: `test_senden_nur_offen_und_aktuell`
- **AC-9:** Given ein Abbruch zwischen Senden und Vermerk am Entwurf / When derselbe Einmal-Schlüssel erneut gesendet wird / Then keine zweite Mail, der Entwurf steht danach auf `gesendet`.
  - Test: `test_wiederholung_setzt_gesendet_nach`
- **AC-10:** Die bestehende Testsuite bleibt grün; alle Tests nutzen nur erfundene Daten; `architektur.md`, `sicherheit.md` und `umsetzung.md` nennen die neuen Routen.

## Was darf sich nicht ändern

- `POST /api/nachrichten/{id}/antwort` verhält sich wie bisher.
- Speicher, Senden-Weg und Konnektor bleiben unverändert; der Konnektor bekommt kein Senden.
- Kein Feld für Empfänger, Kopie, Konto, Betreff oder Anhang an irgendeiner Stelle.

## Scope

Fünf Web-Routen in `inbox/dienst.py` (rund 80 Zeilen App-Code, eine Datei) plus Tests und Doku.

**Nicht dabei:** Konnektor-Werkzeug `antwort_entwerfen`, Texte der Funde, Doku zum Konnektor (#178); Oberfläche mit Entwurfskarte (#120); getarnte Werte in der Prüfung (#190).

## Test Plan

Automatisierte Tests mit erfundenen Daten (`tests/beispiel.py`, Test-SMTP- und Test-IMAP-Server aus `tests/postfach.py`), zuerst rot: `tests/test_entwuerfe_web.py` mit den Tests aus AC-1 bis AC-9 gegen den echten Dienst. Lauf: `.venv/bin/python -m pytest -q tests/test_entwuerfe_web.py tests/test_entwuerfe.py tests/test_senden_schnittstelle.py tests/test_konnektor.py`, danach die ganze Suite. Manuelle Schritte entfallen (keine Oberfläche in diesem Teil).

## Definition of Done

Alle Acceptance Criteria erfüllt, neue und bestehende Tests grün, Doku nachgezogen, nur erfundene Daten, ausgeliefert auf den Hauptstand.

## Known Limitations

- Ein SMTP-Ergebnis `fehler` lässt den Entwurf offen; ein erneuter Versuch mit neuem Schlüssel kann bei einem Server, der die Mail trotz Fehlermeldung zugestellt hat, eine zweite Mail erzeugen (Grenze des Senden-Wegs aus #117).
- Die Sperre „wird gerade gesendet“ gilt je laufendem Dienst (ein Prozess je Instanz).
