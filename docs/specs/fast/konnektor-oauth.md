---
entity_id: konnektor-oauth
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: konnektor-passkey
version: "1.0"
tags: [konnektor, oauth, passkey, sicherheit]
---

# Konnektor: Anmeldung der Claude-App mit Passkey (Issue #54, Paket 5d, Teil von #6)

## Approval

- [ ] Approved

## Purpose

Die Claude-App (Web, Desktop, Handy) kann den Konnektor unter `/mcp` ohne eigenen Schlüssel verbinden: Sie meldet sich nach dem Verfahren OAuth selbst an, der Besitzer bestätigt auf einer Seite des Dienstes mit seinem Passkey, danach liest Claude mit einem befristeten Zugang, den der Dienst jederzeit widerrufen kann. Ohne Passkey-Bestätigung entsteht kein Zugang.

## Source

- Issue #54, #6; Probe `docs/context/proben/konnektor_oauth_probe.py` (19/19).
- Passkey-Prüfung aus #56: `Anmeldung.aufgabe_anmelden()` und `Anmeldung.bestaetigen(antwort)` (prüft, ohne Sitzung anzulegen; gibt die Passkey-Nummer zurück).
- Abstimmung mit der Web-App: `docs/specs/feature/anmeldung.md` (Funktionen „auch für die Bestätigungsseite des Konnektors“).
- **Geändert:** `inbox/oauth.py` (neu), `inbox/speicher.py`, `inbox/dienst.py`, `inbox/texte_de.py`, `inbox/texte_en.py`, `tests/test_oauth.py` (neu), `changes/54-konnektor-passkey.md`.
- **Gelesen:** `inbox/anmeldung.py`, `inbox/konnektor.py`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Verfahren | OAuth 2.1 ohne Bibliothek (wie die Probe): Beschreibungen nach RFC 9728 und 8414, Programm-Anmeldung (DCR) nach RFC 7591, Code mit PKCE `S256`, `resource` nach RFC 8707, öffentliches Programm (`token_endpoint_auth_method: none`). Kein CIMD angeboten. Scope `lesen`. |
| Adressen | Alle aus `INBOX_ADRESSE`: `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, `POST /oauth/register`, `GET /oauth/authorize`, `POST /oauth/aufgabe`, `POST /oauth/bestaetigen`, `POST /oauth/token`. `resource` ist `<Adresse>/mcp`. Ohne `INBOX_ADRESSE` lehnt jede dieser Adressen ab wie jede andere ohne Zugang. |
| 401 an `/mcp` | Trägt `WWW-Authenticate: Bearer resource_metadata="<Adresse>/.well-known/oauth-protected-resource"` (nur mit eingestellter Adresse). |
| Rückweg | Genau einer: `https://claude.ai/api/mcp/auth_callback` (fest im Code, eine Konstante) oder, für Claude Code, ein Rückweg über den eigenen Rechner: `http://` mit `localhost`, `127.0.0.1` oder `[::1]`, Anschluss frei, Pfad ohne Abfrage und Anker (RFC 8252; #513, Vorbild Frieda `redirect_erlaubt`). Bei der Bestätigung darf sich dort nur der Anschluss ändern, Host und Pfad nicht. Jeder andere Rückweg: Programm-Anmeldung und Bestätigung werden abgelehnt, nie umgeleitet. Bei einem Rückweg über den eigenen Rechner nennt die Bestätigungsseite „ein Programm auf diesem Rechner“ und warnt eigens. |
| Programm-Anmeldung | Offen (so verlangt es das Verfahren), deshalb begrenzt: höchstens 100 Programme; vor jedem Anlegen fallen Programme ohne Zugang, die älter als 1 Tag sind, weg; sind es danach noch 100, wird abgelehnt. Name höchstens 80 Zeichen. |
| Bestätigungsseite | `GET /oauth/authorize` prüft die Anfrage vollständig (`response_type=code`, bekanntes `client_id`, `redirect_uri` genau wie angemeldet, `code_challenge_method=S256`, `code_challenge` 43 bis 128 Zeichen aus dem Satz von RFC 7636, `resource` genau der Konnektor, `state` höchstens 512 Zeichen). Fehlt oder stimmt etwas nicht: Fehlerseite, keine Umleitung. Sonst die Seite mit Rückweg-Host, Knopf und Abbrechen. Antwort mit `Content-Security-Policy` (nur eigene Schrift mit Einmalwert, `frame-ancestors 'none'`, `base-uri 'none'`, `form-action 'none'`). Nicht einbettbar. |
| Bestätigung | Die Seite holt mit `POST /oauth/aufgabe` eine Aufgabe (`Anmeldung.aufgabe_anmelden`), lässt den Browser mit dem Passkey signieren und schickt Anfrage-Angaben plus Antwort an `POST /oauth/bestaetigen`. Der Dienst prüft die Anfrage **erneut vollständig**, verlangt Kopf `Origin` gleich der Adresse und ruft `Anmeldung.bestaetigen`. Erst dann entsteht ein Code (nur als Prüfwert gespeichert, einmal, 60 Sekunden, an Programm, Rückweg, `code_challenge`, Passkey gebunden). Antwort: `{"weiter": "<Rückweg>?code=…&state=…"}`. Die Aufgabe ist einmal gültig (aus #56). |
| Code gegen Zugang | `POST /oauth/token` (`application/x-www-form-urlencoded`), `grant_type=authorization_code`: Code wird in jedem Fall sofort verbraucht; verlangt gleiches `client_id`, gleichen `redirect_uri`, `code_verifier` passend zur `code_challenge` (Vergleich in konstanter Zeit), `resource` gleich dem Konnektor, Code nicht abgelaufen. Danach: neuer Zugang der Art `claude_app` (Bezeichnung „Claude-App“ plus Programmname), Antwort `access_token`, `token_type: Bearer`, `expires_in: 3600`, `refresh_token`, `scope: lesen`. |
| Erneuern | `grant_type=refresh_token`: gilt je Zugang genau einmal. Gebrauch ersetzt Zugangs- und Erneuerungsschlüssel desselben Zugangs (derselbe Eintrag in `konnektor_zugaenge`, derselbe Eintrag im Leseprotokoll). Der Erneuerungsschlüssel gilt 90 Tage ab Ausstellung. Ein schon verbrauchter, falscher, fremder (anderes `client_id`), abgelaufener oder widerrufener Schlüssel ergibt `invalid_grant`. |
| Alter Erneuerungsschlüssel (#110) | Der Zugang merkt sich den zuletzt ersetzten Erneuerungsschlüssel (Spalte `vorher_hash`, nur SHA-256) und den Zeitpunkt der Erneuerung (`erneuert`, Schema-Stufe 20; der erste Gebrauch des neuen Zugangsschlüssels leert ihn). Vorlage desselben Programms höchstens `WIEDERVORLAGE` = 30 Sekunden nach der ersten Erneuerung und vor Gebrauch des neuen Zugangsschlüssels: neue Schlüssel, die zuerst ausgestellten gelten nicht mehr, die Frist verlängert sich nicht. Sonst: Widerruf des Zugangs und `invalid_grant`. Fremdes Programm, ältere oder unbekannte Schlüssel: nur `invalid_grant`. |
| Ablauf des Zugangs | Zugangsschlüssel der Art `claude_app` gilt 1 Stunde (neue Spalte `gilt_bis`; leer = unbefristet, so bleibt der Schlüssel für Claude Code unverändert). Abgelaufen ergibt 401 wie ein falscher Schlüssel. |
| Widerruf | Die bestehende `zugang_widerrufen` tötet Zugangs- und Erneuerungsschlüssel zugleich; beides gehört zum selben Eintrag. |
| Speicher | Neue Schema-Stufe 9: Tabellen `oauth_programme` (client_id, name, redirect_uri, angelegt) und `oauth_codes` (Prüfwert, client_id, redirect_uri, code_challenge, passkey_id, bis); Spalten `gilt_bis`, `erneuerung_hash`, `erneuerung_bis` an `konnektor_zugaenge`. Alle Geheimnisse nur als SHA-256. Abgelaufene Codes fallen beim Anlegen eines neuen weg. |
| Fehlerform | OAuth-Adressen antworten nach dem Verfahren: Fehler als JSON `{"error": "<invalid_request|invalid_grant|invalid_client_metadata|invalid_redirect_uri|unsupported_grant_type>"}`, Status 400; nie ein Grund im Klartext, nie ein interner Fehler. Kein Geheimnis im Protokoll. |
| Bremsen | Keine Begrenzung je Herkunft (kommt mit Paket 9); sie darf später die Adressen von Anthropic nicht aussperren. Bis dahin schützen: Passkey-Pflicht, Einmal-Aufgaben aus #56 (höchstens 100 offen), Code 60 Sekunden einmal. |

### Neue sichtbare Texte (Bestätigungsseite; Entwurf, Freigabe des Betreibers steht aus)

Texte: Freigabe des Betreibers ausstehend.

| Schlüssel | de | en |
|---|---|---|
| `oauth.titel` | Claude verbinden | Connect Claude |
| `oauth.frage` | Claude möchte sich mit deinem Eingang verbinden. | Claude wants to connect to your inbox. |
| `oauth.darf` | Claude darf deine Nachrichten lesen und einordnen. Es kann nichts senden, verschieben oder löschen. Was du als „Nicht für Claude“ markiert hast, bleibt unsichtbar. | Claude may read and classify your messages. It cannot send, move or delete anything. Whatever you marked “Not for Claude” stays invisible. |
| `oauth.rueckweg` | Danach geht es zurück zu {host}. | Afterwards you return to {host}. |
| `oauth.knopf` | Mit Passkey bestätigen | Confirm with passkey |
| `oauth.abbrechen` | Abbrechen | Cancel |
| `oauth.misslungen` | Das hat nicht geklappt. Bitte versuche es in Claude noch einmal. | That did not work. Please try again in Claude. |
| `oauth.ungueltig` | Diese Anfrage ist nicht gültig. Bitte starte die Verbindung noch einmal in Claude. | This request is not valid. Please start the connection again in Claude. |

Zurückziehen später: Die Bezeichnung des Zugangs erscheint in der Zugangsliste der Web-App (#57 ff.), dort widerrufbar; hier nur die Methode.

## Scope

### Estimated Changes

- Dateien: 5 App-Dateien (`oauth.py`, `speicher.py`, `dienst.py`, `texte_de.py`, `texte_en.py`), etwa +270 Zeilen App-Code (oauth.py ~130, Speicher ~60, Dienst ~60, Texte ~20); dazu Test und Änderungsnotiz.

### Nicht in diesem Paket

Seiten der Web-App und Zugangsliste dort (#57 ff.), Bremse je Herkunft (Paket 9), Probe am Server mit der echten Claude-App (#55), unabhängige Sicherheitsprüfung vor Paket 7, CIMD, Scopes über `lesen` hinaus, Zustimmungsseite je Werkzeug.

## Acceptance Criteria

- **AC-1:** GIVEN kein oder ein falscher Bearer / WHEN `/mcp` gerufen wird / THEN 401 mit `WWW-Authenticate … resource_metadata` auf die Beschreibung; ohne `INBOX_ADRESSE` ohne diesen Kopf.
- **AC-2:** GIVEN eingestellte Adresse / WHEN die beiden Beschreibungen ohne Anmeldung gerufen werden / THEN stimmen `resource`, Endpunkte und `S256` als einzige Methode; kein CIMD; ohne Adresse lehnen sie ab.
- **AC-3:** GIVEN die Programm-Anmeldung / WHEN der Rückweg `https://claude.ai/api/mcp/auth_callback` oder einer über den eigenen Rechner ist (#513) / THEN `201` mit `client_id`; bei jedem anderen, fehlenden, leeren oder zusätzlichen fremden Rückweg `400 invalid_redirect_uri`; die Grenze von 100 Programmen gilt, alte ungenutzte fallen weg.
- **AC-4:** GIVEN `/oauth/authorize` / WHEN `client_id` unbekannt, Rückweg abweichend, PKCE fehlt oder `plain`, `resource` falsch, `response_type` anders oder `state` zu lang ist / THEN Fehlerseite ohne Umleitung und ohne Knopf; sonst die Bestätigungsseite mit Host des Rückwegs, Knopf, Text in der Sprache der Anfrage und Kopf `Content-Security-Policy` mit `frame-ancestors 'none'`.
- **AC-5:** GIVEN eine gültige Anfrage und eine gültige Passkey-Antwort auf eine frische Aufgabe / WHEN `/oauth/bestaetigen` gerufen wird / THEN kommt `weiter` mit Rückweg, `code` und dem unveränderten `state`.
- **AC-6:** GIVEN `/oauth/bestaetigen` / WHEN Antwort verfälscht, Aufgabe abgelaufen oder schon verbraucht (Wiederholung einer mitgeschnittenen Bestätigung), Passkey ohne Prüfung, Anfrage mit anderen Angaben als bei `authorize` ungültig oder `Origin` fremd oder fehlt / THEN `400`, kein Code, keine Umleitung.
- **AC-7:** GIVEN ein gültiger Code / WHEN er mit richtigem `code_verifier` getauscht wird / THEN `access_token`, `refresh_token`, `expires_in` 3600; mit dem Zugang antwortet `/mcp`; das Leseprotokoll nennt den Zugang mit Art `claude_app`.
- **AC-8:** GIVEN der Tausch / WHEN `code_verifier`, `client_id`, `redirect_uri` oder `resource` falsch sind, der Code abgelaufen, unbekannt oder schon benutzt ist / THEN `invalid_grant`; ein Code mit falschem `code_verifier` ist danach verbraucht.
- **AC-9:** GIVEN ein Erneuerungsschlüssel / WHEN er gebraucht wird / THEN neue Schlüssel für denselben Zugang; der alte Zugangs- und der alte Erneuerungsschlüssel gelten nicht mehr (`invalid_grant`, 401); es entsteht kein zweiter Zugang.
- **AC-10:** GIVEN Erneuern / WHEN `client_id` fremd, Schlüssel falsch, abgelaufen (nach 90 Tagen) oder der Zugang widerrufen ist / THEN `invalid_grant`.
- **AC-11:** GIVEN ein Zugang der Art `claude_app` / WHEN er älter als 1 Stunde ist / THEN 401; ein Schlüsselzugang (Claude Code) bleibt unbefristet gültig; der Schlüssel der Instanz und eine Sitzung öffnen `/mcp` weiterhin nicht.
- **AC-12:** GIVEN `zugang_widerrufen` / WHEN der Zugang widerrufen wird / THEN `/mcp` antwortet 401 und Erneuern ergibt `invalid_grant`.
- **AC-13:** GIVEN die OAuth-Adressen / WHEN Eingaben kaputt sind (kein JSON, falsche Typen, tiefe Verschachtelung, Bytes statt Text, doppelte Felder) / THEN eine Abweisung nach dem Verfahren, nie ein interner Fehler; in keiner Antwort und keinem Protokoll stehen Code, Schlüssel oder Aufgabe.
- **AC-14:** GIVEN beide Textkataloge / THEN haben sie alle neuen Schlüssel; ein Gesamtlauf mit Passkey-Prüfung aus #56 spielt Anmeldung, Bestätigung, Tausch, Erneuern und Widerruf durch.

## Test Plan

- `tests/test_oauth.py` (neu), Pytest, nur erfundene Daten, Passkey-Prüfung aus #56 mit dem vorhandenen Test-Authenticator.
- Einheit je Adresse: Beschreibungen (AC-1, AC-2), Programm-Anmeldung samt Grenze (AC-3), `authorize` mit allen Fehlfällen (AC-4), Bestätigung gültig und verfälscht, Wiederholung, fremder `Origin` (AC-5, AC-6), Tausch und Fehlfälle (AC-7, AC-8), Erneuern (AC-9, AC-10), Ablauf nach 1 Stunde mit gesetzter Uhr (AC-11), Widerruf (AC-12), kaputte Eingaben und Protokoll ohne Geheimnisse (AC-13).
- Gesamtlauf (AC-14): Anmeldung, Bestätigung, Tausch, `/mcp` lesen, Erneuern, Widerruf; Textkataloge de/en haben dieselben Schlüssel.
- Zuerst rot (TDD), dann grün; danach Lauf der gesamten bestehenden Tests, damit Claude Code mit Schlüssel unverändert bleibt.

## Definition of Done

- Alle AC-1 bis AC-14 durch Tests belegt, Gesamtlauf grün, Build/Start des Dienstes ohne Fehler.
- Schema-Stufe 9 migriert bestehende Daten ohne Verlust; Schlüsselzugänge bleiben unbefristet.
- Keine Geheimnisse in Antworten oder Protokoll; Textkataloge vollständig; Änderungsnotiz `changes/54-konnektor-passkey.md` angelegt; Doku (`docs/umsetzung.md`) und Issue #54 aktualisiert.
