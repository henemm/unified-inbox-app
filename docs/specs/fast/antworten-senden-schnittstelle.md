---
entity_id: antworten-senden-schnittstelle
type: feature
created: 2026-12-24
updated: 2026-12-24
status: draft
workflow: antworten-senden-schnittstelle
version: "1.0"
tags: [antworten, senden, sitzung, gesendet, imap-append, konnektor]
---

# Antworten 2: Senden-Schnittstelle nur mit Sitzung, Ablage in „Gesendet“ (Issue #124)

## Approval

- [ ] Approved

## Purpose

Die Senden-Methode aus #117 bekommt ihre einzige Tür: `POST /api/nachrichten/{id}/antwort`. Sie öffnet nur mit angemeldeter Sitzung der Web-App (Cookie, `Origin` geprüft); der Schlüssel der Instanz und der Konnektor werden abgelehnt. Das Gerät im Protokoll ist der Name des Passkeys der Sitzung. Nach erfolgreichem Senden legt der Dienst eine Kopie im Ordner „Gesendet“ des Postfachs ab (IMAP APPEND); scheitert die Ablage, bleibt das Senden erfolgt und der Fehler steht getrennt im Protokoll. Der Konnektor bekommt kein Senden.

## Source

- **Geändert:** `inbox/dienst.py` (Route, Sitzungspflicht, Gerät), `inbox/senden.py` (nicht blockierende Form, Ablage), `inbox/speicher.py` (Schema-Stufe 17: Spalten `ablage`, `ablage_text`, Trigger), `inbox/einstellungen.py` (`_SMTP_ABLEGEN`), `inbox/texte_de.py`, `inbox/texte_en.py`, `betrieb/einstellungen.beispiel`, `tests/postfach.py` (IMAP APPEND), Doku (`architektur.md`, `datenmodell.md`, `sicherheit.md`, `umsetzung.md`).
- **Neu:** `tests/test_senden_schnittstelle.py`.
- **Unverändert:** `inbox/konnektor.py` und `inbox/abruf_mail.py` (bleibt „nur lesen“, kein APPEND dort).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Route | `POST /api/nachrichten/{id}/antwort`, Körper `{text, einmal_schluessel, herkunft, geaendert}`; Antwort `{"ausgang": <Eintrag>}`. |
| Nur Sitzung | Der Handler verlangt eine Sitzung (`SITZUNG_WERT`). Schlüssel der Instanz → `nur_sitzung` (403). Der Konnektor-Zugang erreicht die Route nicht (`/mcp` ist sein einziger Pfad). Schreiben mit Sitzung verlangt `Origin` (bestehende Prüfung). |
| Gerät | Name des Passkeys der Sitzung (`Anmeldung.geraete(sitzung)`, Eintrag mit `aktuell`). |
| Postfach | aus dem Konto der Nachricht; ohne SMTP-Zugang `nur_lesen`. |
| Nicht blockierend | Netzzugriffe (SMTP, IMAP) laufen im Nebenfaden, die Datenbank bleibt im Hauptfaden. |
| Ablage | `INBOX_POSTFACH_<NAME>_SMTP_ABLEGEN` = `auto` (Vorgabe), `ja`, `nein`. `auto`: ablegen, außer der SMTP-Server legt selbst ab (Gmail, Microsoft 365/Outlook). Ordner „Gesendet“ wie im Abruf gefunden (Einstellung `_GESENDET`, `\Sent`, übliche Namen). |
| Ablage-Ergebnis | Spalte `ablage`: `offen` → `abgelegt`, `fehler` (Text in `ablage_text`) oder `keine` (eingestellt `nein`, selbst abgelegt, oder nicht gesendet). Getrennt vom Ergebnis des Sendens, das bleibt `gesendet`. |
| Schutz | Trigger: Ergebnisfelder ändern sich nur bei `ergebnis = 'offen'`, Ablagefelder nur bei `ablage = 'offen'`; Löschen nie. |
| Konnektor | kein Werkzeug zum Senden; `konnektor.py` importiert (auch mittelbar) `senden` nicht. |
| Texte | neue Fehler `nur_sitzung`, `nur_lesen` in Deutsch und Englisch im Textkatalog. |

## Acceptance Criteria

- **AC-1:** Given der Schlüssel der Instanz / When `POST /api/nachrichten/{id}/antwort` / Then Antwort `nur_sitzung`, der Test-SMTP-Server empfängt nichts, kein Protokoll-Eintrag. Ohne jeden Zugang: `anmeldung`.
  - Test: `test_schluessel_der_instanz_und_ohne_zugang_abgelehnt`
- **AC-2:** Given ein Konnektor-Zugang (Bearer) / When dieselbe Route / Then abgelehnt, nichts gesendet; die Werkzeugliste des Konnektors enthält kein Senden und `konnektor.py` importiert `senden` auch mittelbar nicht.
  - Test: `test_konnektor_kann_nicht_senden`
- **AC-3:** Given eine Sitzung mit falschem oder fehlendem `Origin` / When die Route / Then abgelehnt, nichts gesendet.
  - Test: `test_fremder_origin_abgelehnt`
- **AC-4:** Given eine Sitzung mit Origin / When gesendet wird / Then empfängt der Test-SMTP-Server die Mail, das Ergebnis ist `gesendet`, und das Gerät im Protokoll ist der Name des Passkeys der Sitzung.
  - Test: `test_senden_mit_sitzung_geraet_aus_passkey`
- **AC-5:** Given Ablage `auto` bei einem eigenen Server / When erfolgreich gesendet / Then liegt die Kopie (gleiche Message-ID, Text) im Test-IMAP-Ordner „Gesendet“, `ablage` ist `abgelegt`; ein späterer Abruf legt keine zweite Nachricht an.
  - Test: `test_kopie_in_gesendet`
- **AC-6:** Given der Test-IMAP-Server lehnt das Ablegen ab, oder es gibt keinen Ordner „Gesendet“ / When gesendet wird / Then bleibt `ergebnis = gesendet`, `ablage = fehler` mit Text; die Antwort ist erfolgreich.
  - Test: `test_ablage_scheitert_senden_bleibt_erfolgt`
- **AC-7:** Given `_SMTP_ABLEGEN=nein`, oder `auto` bei `smtp.gmail.com` / When gesendet wird / Then kein APPEND, `ablage = keine`; bei `ja` immer APPEND. Ein ungültiger Wert lehnt die Einstellungen mit `postfach` ab.
  - Test: `test_ablegen_einstellung`
- **AC-8:** Given Senden scheitert (Server lehnt ab) / When die Route antwortet / Then `ablage = keine`, kein APPEND.
  - Test: `test_ohne_senden_keine_ablage`
- **AC-9:** Given Konto ohne SMTP, unbekannte Nachricht, fehlender Text / When die Route / Then Fehler `nur_lesen`, `unbekannt`, `eingabe` mit Text in Deutsch und Englisch; Kataloge decken beide Sprachen.
  - Test: `test_fehlertexte`
- **AC-10:** Given ein Protokoll-Eintrag / When Ablagefelder geändert werden, nachdem `ablage` nicht mehr `offen` ist, oder Ergebnisfelder nach dem Ergebnis / Then bricht der Speicher ab (Eintrag unverändert); Löschen bleibt unmöglich.
  - Test: `test_protokoll_ablage_unveraenderlich`
- **AC-11:** Given zweimal derselbe Einmal-Schlüssel über die Route / When gesendet / Then genau eine Mail, ein Eintrag.
  - Test: `test_einmal_schluessel_ueber_route`

## Test Plan

`pytest tests/test_senden_schnittstelle.py tests/test_senden.py tests/test_speicher.py tests/test_texte.py tests/test_konnektor.py`, danach der gesamte Lauf `pytest` ohne die Browser-Tests der Oberfläche, falls nicht belastbar.

## Known Limitations

- Eine Oberfläche zum Senden gibt es nicht (nächster Schritt in Epic #9).
- Ein Absturz nach dem Senden und vor der Ablage lässt `ablage = offen` stehen.
- Löschen der Datenbankdatei oder `DROP TABLE` fängt kein Trigger ab; `docs/sicherheit.md` benennt das.
