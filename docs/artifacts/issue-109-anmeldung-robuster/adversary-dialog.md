# Adversary Dialog — issue-109-anmeldung-robuster
Spec: docs/specs/fast/anmeldung-robuster.md
Datum: 2026-12-24 15:38

## Checkliste
- [x] **AC-1:** Given eine Anmeldung auf der Web-App hat ihre Aufgabe bekommen / When danach über die Claude-App-Seite und die Web-App zusammen mehr Aufgaben angefordert werden, als die Obergrenze zulässt / Then gelingt die Anmeldung mit der ersten Aufgabe weiterhin, und überzählige neue Aufgaben werden abgelehnt.
- [x] **AC-2:** Given eine Aufgabe, die über einen Weg entstand / When sie über den anderen Weg eingelöst wird / Then lehnt der Dienst ab, und die Aufgabe ist verbraucht.
- [x] **AC-3:** Given ein gültiger Kopplungs-Code des Betreibers / When eine fremde Herkunft fünfmal und mehr einen falschen Code eingibt / Then ist nur diese Herkunft zehn Minuten gesperrt, und der Code des Betreibers gelingt von seiner Herkunft weiter.
- [x] **AC-4:** Given offene Kopplungs-Codes / When insgesamt 500 falsche Eingaben aus beliebigen Herkünften eingehen / Then verfallen alle offenen Codes, und der Zähler beginnt neu.
- [x] **AC-5:** Given ein neu ausgestellter Kopplungs-Code / When er auf Kommandozeile, Einstellungen oder per Schnittstelle erscheint / Then hat er genau acht Ziffern, und Codes mit sechs Ziffern werden nicht mehr angenommen.
- [x] **AC-6:** Given eine Herkunft / When sie die offenen Anmeldeschritte schneller als die enge Bremse aufruft / Then bekommt sie Status 429 mit Fehler `zu_viele` und Text in ihrer Sprache, während eine andere Herkunft zugleich normal durchkommt.
- [x] **AC-7:** Given die Claude-App ruft Konnektor und Anmeldung in üblicher Menge auf (bis 100 Aufrufe am Stück) / When der Dienst bremst / Then wird sie nicht ausgesperrt.
- [x] **AC-8:** Given eine Anfrage über den eigenen Web-Server / When sie einen eigenen `X-Forwarded-For` oder (ohne Loopback-Gegenstelle) einen eigenen `X-Real-IP` mitschickt / Then zählt die Bremse die echte Gegenstelle, nicht den mitgeschickten Wert.
- [x] **AC-9:** Given IPv6-Herkünfte aus demselben /64-Netz / When sie abwechselnd Anmeldeschritte aufrufen / Then teilen sie sich einen Eimer und einen Fehlversuchs-Zähler.
- [x] **AC-10:** Given mehr als 10 000 verschiedene Herkünfte / When sie nacheinander ankommen / Then bleibt die Zähltabelle bei höchstens 10 000 Einträgen und der Dienst bremst weiter.
- [x] **AC-11:** Given die Vorlage des Web-Servers / When sie geprüft wird / Then stehen `/oauth/aufgabe` und `/oauth/bestaetigen` unter der engen Zone, die übrigen Claude-App-Pfade unter der großzügigen.

## Dialog

### Runde 1
**Adversary:** Suite gelaufen (alles gruen ausser den bekannten flock-Fehlern in tests/test_betrieb.py unter macOS). Probelauf mit erfundenen Daten (Scratchpad probe.py / probe2.py): Herkunft direkt mit gefaelschtem X-Real-IP zaehlt die Gegenstelle; XFF wird ignoriert (8 Aufrufe mit wechselndem XFF: 5x200, dann 429); Pfadvarianten (Schraegstrich am Ende, Gross/Klein, %2F, ;x, ./) treffen keine offene Route (401), also kein Umweg an der Bremse vorbei; HEAD/OPTIONS/GET auf gebremsten Pfaden werden mitgezaehlt (429 nach 5); /api/gesundheit und / ungebremst (300x 200); 429 englisch mit Text. Tabellen: 10000 gesperrte Herkuenfte werden nie verdraengt, Tabelle bleibt bei 10000.
**Implementierer:** Fehlversuche je Herkunft und Weg-Pruefung belegt durch Tests in tests/test_anmeldung.py.

### Runde 2
**Adversary:** Auslegungen (a) bis (c) gegen die Spec: (a) Zaehlung nur bei offenem Code ist vertretbar und sogar sicherer (Vorab-Fuellen des Zaehlers ohne Code ist so unmoeglich); der Zaehler wird aber bei natuerlichem Ablauf der Codes nicht zurueckgesetzt (LOW, F002). (b) Gesperrte Herkunft ungeprueft und nicht gezaehlt: deckt AC-3. (c) Spec Punkt 5 sagt "danach die aeltesten"; die Umsetzung verdraengt nie aktive Eintraege und nutzt sonst einen gemeinsamen Eintrag. Das ist strenger und verhindert Aufheben von Sperren (bewiesen), kostet aber: bei 10000 gesperrten Herkuenften sind alle neuen Herkuenfte (auch der Betreiber) gemeinsam gesperrt (probe.py: operator gesperrt True). Abweichung vom Wortlaut, Spec-Klarstellung nötig (F001, LOW). Zusatz: bei voller Tabelle kostet jede neue Herkunft einen Durchlauf ueber bis 10000 Eintraege (300 Neue = 0,65 s, F003 LOW). Teilzaehler (1-4 Fehler) gelten als ruhend und werden von 10000 fremden Herkuenften verdraengt, was nur dem Angreifer mit 10000 Herkuenften hilft (F004 LOW, ohne praktische Wirkung).
**Implementierer:** Keine Gegenrede noetig; keine Aenderung.

## Befunde und Bestaetigungen

Finding:
  ID: F001
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/bremse.py:60
  Description: Ist die Tabelle voll und ruht kein Eintrag, wird ein gemeinsamer Eintrag genutzt; die aeltesten aktiven Eintraege werden nie verdraengt.
  Spec requirement: AC-10 / Was gebaut wird 5 — "danach die aeltesten"
  Conflict: Wortlaut nennt Verdraengung der aeltesten; Umsetzung weicht bewusst ab (sicherer gegen Aufheben von Sperren). Spec-Klarstellung nötig.
  Remediation: Spec-Satz an die Umsetzung anpassen.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/anmeldung.py:34
  Description: Der Gesamtzaehler (500) wird nur bei Verfall durch das Limit zurueckgesetzt, nicht wenn die Codes ablaufen oder verbraucht werden; Altfehler zaehlen fuer den naechsten Code.
  Spec requirement: AC-4 — "Zaehler beginnt neu" (nach Verfall)
  Conflict: Mit sehr vielen Herkuenften koennte ein Angreifer Reste ansammeln. Wirkung gering, da 500 Fehler aus ueber 100 Herkuenften noetig.
  Remediation: Zaehler bei Code-Ausstellung ohne offene Codes zuruecksetzen oder Spec bestaetigen.

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/bremse.py:72
  Description: _platz sucht linear ab dem aeltesten Eintrag; bei 10000 gesperrten Eintraegen kostet jede neue Herkunft einen vollen Durchlauf.
  Spec requirement: AC-10 — Dienst bremst weiter
  Conflict: Nur Rechenzeit (0,65 s je 300 Neue), kein Bruch.
  Remediation: Optional Suche begrenzen.

Finding:
  ID: F004
  Severity: LOW
  Category: edge_case
  Code reference: inbox/bremse.py:106
  Description: Fehlversuche mit 1 bis 4 Fehlern gelten als ruhend und fallen weg; 10000 fremde Herkuenfte setzen so den Teilzaehler einer Herkunft zurueck.
  Spec requirement: AC-3
  Conflict: Nur mit 10000 Herkuenften moeglich, die einzeln bereits je 5 Versuche haetten; ohne praktische Wirkung.
  Remediation: Keine noetig.

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:2656
  Evidence: Obergrenze je Weg und Zweck, Ablehnung statt Verdraengung (test_anmeldung gruen).
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/anmeldung.py:202
  Evidence: Weg wird beim Einloesen geprueft, Aufgabe vorher verbraucht; oauth.py:235 gibt weg=oauth mit, dienst.py:546/625 setzen web/oauth.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/anmeldung.py:180
  Evidence: Sperre je Herkunft vor der Pruefung, Code bleibt gueltig; Test gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/anmeldung.py:34
  Evidence: 500 Fehler bei offenem Code verwerfen alle Codes, Zaehler 0 (Test gruen).
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:109
  Evidence: Code mit 8 Ziffern erzeugt, 6 stellig abgelehnt (len == CODE_ZIFFERN), maxlength 8; keine verbliebene 6 im Code.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:135
  Evidence: Probelauf: nach 5 Aufrufen 429 mit zu_viele, englischer Text; andere Herkunft 200. Text in inbox/texte_de.py:54 und inbox/texte_en.py:54.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/dienst.py:53
  Evidence: Weite Bremse 600/min Vorrat 100 (dienst.py:676ff), Pfade /mcp und uebrige Claude-App-Pfade.
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/bremse.py:32
  Evidence: X-Real-IP nur bei Loopback-Gegenstelle gelesen; direkt mit gefaelschtem Kopf zaehlt die Gegenstelle; XFF nie gelesen; nginx setzt X-Real-IP serverweit (betrieb/nginx-inbox.conf:33, von allen Locations geerbt).
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/bremse.py:32
  Evidence: 2001:db8::1 und 2001:db8:0:0:ffff::2 ergeben 2001:db8::/64; IPv4-in-IPv6 wird als IPv4 gezaehlt.
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/bremse.py:60
  Evidence: Probelauf: nach 10000 Herkuenften bleibt len 10000, neue Herkuenfte bekommen gemeinsamen Eintrag, Sperren bleiben bestehen.
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: betrieb/nginx-inbox.conf:67
  Evidence: /oauth/aufgabe und /oauth/bestaetigen unter inbox_anmeldung, uebrige unter inbox_konnektor; Test gruen.
  Status: CONFIRMED

Confirmation:
  AC: Was darf sich nicht aendern
  Code reference: inbox/dienst.py:135
  Evidence: Gesperrt wirft _abgelehnt wie falscher Code (anmeldung.py:180); Aufgabe wird auch bei Misserfolg verbraucht (Probelauf: Weg falsch -> abgelehnt); Gesundheitspruefung/offene Seiten rufen _bremsen nicht auf (300x 200).
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/oauth.py:235
  Evidence: Bestaetigung der Claude-App loest nur Aufgaben mit weg=oauth ein.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_de.py:54
  Evidence: fehler.zu_viele deutsch, wortgleich zur Spec.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_en.py:54
  Evidence: fehler.zu_viele englisch, wortgleich zur Spec; im Probelauf mit Accept-Language en geliefert.
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)


## Klarstellungen

Vom Tech Lead nach der Gegenprüfung (2026-12-24):

- **Volle Tabellen (Spec Punkt 5, Befund F001):** „danach die ältesten“ heißt: unter den ruhenden Einträgen die am längsten unbenutzten
  zuerst. Aktive Einträge werden nie verdrängt, sonst könnte ein Angreifer mit vielen Herkünften eine laufende Sperre
  aufheben. Ruht keiner, teilen sich neue Herkünfte den gemeinsamen Eintrag (lieber zu streng als offen).
- **Gesamtgrenze 500:** Es zählen nur Fehler, solange ein Code offen ist; ohne offenen Code gibt es nichts zu erraten.
  Versuche einer gesperrten Herkunft werden nicht geprüft und zählen nicht mit.
- **Restzähler (Befund F002):** Verfallen Codes von selbst, beginnt der Gesamtzähler nicht neu; Restfehler zählen beim nächsten Code
  mit. Das macht die Grenze nur strenger und braucht viele Herkünfte, bleibt deshalb so.

## Verdict

VERDICT: VERIFIED
Nur LOW-Befunde (F001 Spec-Klarstellung, F002 bis F004 ohne praktische Wirkung). Tests: Suite gruen ausser bekannten flock-Fehlern.

## Geprüfte Dateien

- sha256:964de46db5ac7d26b1a18dc8a7e722167d054e6f7575c32f6469c6634bfc2800  betrieb/nginx-inbox.conf
- sha256:3aed02a6b1eefe0798eee515566dae321a13d0f01ac217531f83a101d994a5ed  inbox/anmeldung.py
- sha256:896280dd49b714c7717381e5c5bad07ff103c0f152e1f4a1b28a84211106a90f  inbox/bremse.py
- sha256:d8686fc3f7be9da42b20cbd96b4c544e58dfbc7d7c4a12f81d82fdd6f1785406  inbox/dienst.py
- sha256:1f6cf3df3701040786d41ef8566b2d0a8b2cde2c8e90412190484c18be362a02  inbox/oauth.py
- sha256:702a038670717fbdf8e72f62d67cce46e5c228285cb7ff0bbe137f9820ae7807  inbox/oberflaeche/app.js
- sha256:a1c51ce11687b3a29fdd4c569b5e93a4e2836a5baa0f74ebe8db8883944a6ac6  inbox/speicher.py
- sha256:fc43b762f2cc3e30472c5e5c1eaa689c1f7daba9a2d19973135f2f7ea8374452  inbox/texte_de.py
- sha256:bbdcd5381d8f9e63b1ef90d999dd796b4ec6bf2c9a080cc489646b7e46087ad9  inbox/texte_en.py

## Prüfbasis

- base: ed34aecdb607fd7a001104a85d3f5253f4429b71
- blob:ca7a8e22a80f53a21d1ec8f9bc741cb216617887  betrieb/nginx-inbox.conf
- blob:f2497ae837defb14ba8ffccdd412d05555840a02  inbox/anmeldung.py
- blob:d7cbc682c0085f846118260239e89ba6890be809  inbox/bremse.py
- blob:3480afb306e2e8130591599243b23021fe94305a  inbox/dienst.py
- blob:cbac6bc1b2c1a529642224bcb64407ebee0afbf7  inbox/oauth.py
- blob:8517786b005600d32db19eb79bdd84ea0818f5c1  inbox/oberflaeche/app.js
- blob:5186278c5db730d2028ba9626afcf4342c95495f  inbox/speicher.py
- blob:fe43aeff385308eae5ca6393313a399c99b06346  inbox/texte_de.py
- blob:60600e9a9650d3e367411f3c7f1d017ae4ff0ed0  inbox/texte_en.py
- fp:f033fd55487268cc929132bf200ed46094f2ecf289751d93fc04a18055a5e3a8  betrieb/nginx-inbox.conf
- fp:98721d6e119be95d01115c41b6c06cf3137f1558f272a8195cdca11d40015cc0  inbox/anmeldung.py
- fp:e11a0e7ad996fac4e3c583c5f64e5522227e5f6258e5799ce7a22e2e9f012e14  inbox/bremse.py
- fp:9f43ae33ec8e8fcbdccb03fbc02875b9b33e2407844ce07120af1fd612197812  inbox/dienst.py
- fp:9df97419d0b5f6ef9f0f9a71913e956978aca5d1617740cec958ec2ac408ae2a  inbox/oauth.py
- fp:7a9b6e685035ef1aadff37ef1d7245b8d9afc1619677a87f898bf56012e6063c  inbox/oberflaeche/app.js
- fp:7f957c9e382a06360c7e81cdd2269fb9a8af4f28787b44a5a845f9aefa1e1490  inbox/speicher.py
- fp:dd233e414e35ce899c96312aea7da616bda5d94312b3d97c3c1c41407d948f89  inbox/texte_de.py
- fp:6fbe0e1ce3337121fa467e25a8aa8f8fba6416cbc1edc7e40f3a4f652a25a52b  inbox/texte_en.py

## Geprüfte Dateien

- sha256:964de46db5ac7d26b1a18dc8a7e722167d054e6f7575c32f6469c6634bfc2800  betrieb/nginx-inbox.conf
- sha256:3aed02a6b1eefe0798eee515566dae321a13d0f01ac217531f83a101d994a5ed  inbox/anmeldung.py
- sha256:896280dd49b714c7717381e5c5bad07ff103c0f152e1f4a1b28a84211106a90f  inbox/bremse.py
- sha256:d8686fc3f7be9da42b20cbd96b4c544e58dfbc7d7c4a12f81d82fdd6f1785406  inbox/dienst.py
- sha256:1f6cf3df3701040786d41ef8566b2d0a8b2cde2c8e90412190484c18be362a02  inbox/oauth.py
- sha256:702a038670717fbdf8e72f62d67cce46e5c228285cb7ff0bbe137f9820ae7807  inbox/oberflaeche/app.js
- sha256:a1c51ce11687b3a29fdd4c569b5e93a4e2836a5baa0f74ebe8db8883944a6ac6  inbox/speicher.py
- sha256:fc43b762f2cc3e30472c5e5c1eaa689c1f7daba9a2d19973135f2f7ea8374452  inbox/texte_de.py
- sha256:bbdcd5381d8f9e63b1ef90d999dd796b4ec6bf2c9a080cc489646b7e46087ad9  inbox/texte_en.py

## Prüfbasis

- base: ed34aecdb607fd7a001104a85d3f5253f4429b71
- blob:ca7a8e22a80f53a21d1ec8f9bc741cb216617887  betrieb/nginx-inbox.conf
- blob:f2497ae837defb14ba8ffccdd412d05555840a02  inbox/anmeldung.py
- blob:d7cbc682c0085f846118260239e89ba6890be809  inbox/bremse.py
- blob:3480afb306e2e8130591599243b23021fe94305a  inbox/dienst.py
- blob:cbac6bc1b2c1a529642224bcb64407ebee0afbf7  inbox/oauth.py
- blob:8517786b005600d32db19eb79bdd84ea0818f5c1  inbox/oberflaeche/app.js
- blob:5186278c5db730d2028ba9626afcf4342c95495f  inbox/speicher.py
- blob:fe43aeff385308eae5ca6393313a399c99b06346  inbox/texte_de.py
- blob:60600e9a9650d3e367411f3c7f1d017ae4ff0ed0  inbox/texte_en.py
- fp:f033fd55487268cc929132bf200ed46094f2ecf289751d93fc04a18055a5e3a8  betrieb/nginx-inbox.conf
- fp:98721d6e119be95d01115c41b6c06cf3137f1558f272a8195cdca11d40015cc0  inbox/anmeldung.py
- fp:e11a0e7ad996fac4e3c583c5f64e5522227e5f6258e5799ce7a22e2e9f012e14  inbox/bremse.py
- fp:9f43ae33ec8e8fcbdccb03fbc02875b9b33e2407844ce07120af1fd612197812  inbox/dienst.py
- fp:9df97419d0b5f6ef9f0f9a71913e956978aca5d1617740cec958ec2ac408ae2a  inbox/oauth.py
- fp:7a9b6e685035ef1aadff37ef1d7245b8d9afc1619677a87f898bf56012e6063c  inbox/oberflaeche/app.js
- fp:7f957c9e382a06360c7e81cdd2269fb9a8af4f28787b44a5a845f9aefa1e1490  inbox/speicher.py
- fp:dd233e414e35ce899c96312aea7da616bda5d94312b3d97c3c1c41407d948f89  inbox/texte_de.py
- fp:6fbe0e1ce3337121fa467e25a8aa8f8fba6416cbc1edc7e40f3a4f652a25a52b  inbox/texte_en.py

## Geprüfte Dateien

- sha256:964de46db5ac7d26b1a18dc8a7e722167d054e6f7575c32f6469c6634bfc2800  betrieb/nginx-inbox.conf
- sha256:3aed02a6b1eefe0798eee515566dae321a13d0f01ac217531f83a101d994a5ed  inbox/anmeldung.py
- sha256:896280dd49b714c7717381e5c5bad07ff103c0f152e1f4a1b28a84211106a90f  inbox/bremse.py
- sha256:d2954e6468d6607bb28f9f18cc544c08f026a941663f637c7e314ad5896366f8  inbox/dienst.py
- sha256:1f6cf3df3701040786d41ef8566b2d0a8b2cde2c8e90412190484c18be362a02  inbox/oauth.py
- sha256:702a038670717fbdf8e72f62d67cce46e5c228285cb7ff0bbe137f9820ae7807  inbox/oberflaeche/app.js
- sha256:b10b42942fd4a6505875abdb9038a830c40328dc52c24b6af2568a1974bc9572  inbox/speicher.py
- sha256:87be705fa2b1249bd30fe45c58e191c447577400c40ac8ffb17cf033daf22e49  inbox/texte_de.py
- sha256:950603be335d9c453f73115b0b51de71fbe1b2443fc52cabf3bd2ada16b1f4e1  inbox/texte_en.py

## Prüfbasis

- base: 47c69f25404283848a076431e72a4694b60d5a21
- blob:ca7a8e22a80f53a21d1ec8f9bc741cb216617887  betrieb/nginx-inbox.conf
- blob:f2497ae837defb14ba8ffccdd412d05555840a02  inbox/anmeldung.py
- blob:d7cbc682c0085f846118260239e89ba6890be809  inbox/bremse.py
- blob:0e7c81867c852ea43c1d52a733cdec417ae06861  inbox/dienst.py
- blob:cbac6bc1b2c1a529642224bcb64407ebee0afbf7  inbox/oauth.py
- blob:8517786b005600d32db19eb79bdd84ea0818f5c1  inbox/oberflaeche/app.js
- blob:ba6e94b6a5565ae492bc3a22f9dfe32ecc81d39d  inbox/speicher.py
- blob:a91b51bfcf2735407c5f6aeaff564c3af741dab2  inbox/texte_de.py
- blob:dfd663bdeba1c408188380d13301e5df43db9db8  inbox/texte_en.py
- fp:f033fd55487268cc929132bf200ed46094f2ecf289751d93fc04a18055a5e3a8  betrieb/nginx-inbox.conf
- fp:98721d6e119be95d01115c41b6c06cf3137f1558f272a8195cdca11d40015cc0  inbox/anmeldung.py
- fp:e11a0e7ad996fac4e3c583c5f64e5522227e5f6258e5799ce7a22e2e9f012e14  inbox/bremse.py
- fp:9f43ae33ec8e8fcbdccb03fbc02875b9b33e2407844ce07120af1fd612197812  inbox/dienst.py
- fp:9df97419d0b5f6ef9f0f9a71913e956978aca5d1617740cec958ec2ac408ae2a  inbox/oauth.py
- fp:7a9b6e685035ef1aadff37ef1d7245b8d9afc1619677a87f898bf56012e6063c  inbox/oberflaeche/app.js
- fp:834d5042a312e3dedd1a9a1d367e8134b5ab07004f33123e2c71ba043f8a62b0  inbox/speicher.py
- fp:dd233e414e35ce899c96312aea7da616bda5d94312b3d97c3c1c41407d948f89  inbox/texte_de.py
- fp:6fbe0e1ce3337121fa467e25a8aa8f8fba6416cbc1edc7e40f3a4f652a25a52b  inbox/texte_en.py

## Geprüfte Dateien

- sha256:964de46db5ac7d26b1a18dc8a7e722167d054e6f7575c32f6469c6634bfc2800  betrieb/nginx-inbox.conf
- sha256:3aed02a6b1eefe0798eee515566dae321a13d0f01ac217531f83a101d994a5ed  inbox/anmeldung.py
- sha256:896280dd49b714c7717381e5c5bad07ff103c0f152e1f4a1b28a84211106a90f  inbox/bremse.py
- sha256:d2954e6468d6607bb28f9f18cc544c08f026a941663f637c7e314ad5896366f8  inbox/dienst.py
- sha256:1f6cf3df3701040786d41ef8566b2d0a8b2cde2c8e90412190484c18be362a02  inbox/oauth.py
- sha256:702a038670717fbdf8e72f62d67cce46e5c228285cb7ff0bbe137f9820ae7807  inbox/oberflaeche/app.js
- sha256:b10b42942fd4a6505875abdb9038a830c40328dc52c24b6af2568a1974bc9572  inbox/speicher.py
- sha256:87be705fa2b1249bd30fe45c58e191c447577400c40ac8ffb17cf033daf22e49  inbox/texte_de.py
- sha256:950603be335d9c453f73115b0b51de71fbe1b2443fc52cabf3bd2ada16b1f4e1  inbox/texte_en.py

## Prüfbasis

- base: 47c69f25404283848a076431e72a4694b60d5a21
- blob:ca7a8e22a80f53a21d1ec8f9bc741cb216617887  betrieb/nginx-inbox.conf
- blob:f2497ae837defb14ba8ffccdd412d05555840a02  inbox/anmeldung.py
- blob:d7cbc682c0085f846118260239e89ba6890be809  inbox/bremse.py
- blob:0e7c81867c852ea43c1d52a733cdec417ae06861  inbox/dienst.py
- blob:cbac6bc1b2c1a529642224bcb64407ebee0afbf7  inbox/oauth.py
- blob:8517786b005600d32db19eb79bdd84ea0818f5c1  inbox/oberflaeche/app.js
- blob:ba6e94b6a5565ae492bc3a22f9dfe32ecc81d39d  inbox/speicher.py
- blob:a91b51bfcf2735407c5f6aeaff564c3af741dab2  inbox/texte_de.py
- blob:dfd663bdeba1c408188380d13301e5df43db9db8  inbox/texte_en.py
- fp:f033fd55487268cc929132bf200ed46094f2ecf289751d93fc04a18055a5e3a8  betrieb/nginx-inbox.conf
- fp:98721d6e119be95d01115c41b6c06cf3137f1558f272a8195cdca11d40015cc0  inbox/anmeldung.py
- fp:e11a0e7ad996fac4e3c583c5f64e5522227e5f6258e5799ce7a22e2e9f012e14  inbox/bremse.py
- fp:9f43ae33ec8e8fcbdccb03fbc02875b9b33e2407844ce07120af1fd612197812  inbox/dienst.py
- fp:9df97419d0b5f6ef9f0f9a71913e956978aca5d1617740cec958ec2ac408ae2a  inbox/oauth.py
- fp:7a9b6e685035ef1aadff37ef1d7245b8d9afc1619677a87f898bf56012e6063c  inbox/oberflaeche/app.js
- fp:834d5042a312e3dedd1a9a1d367e8134b5ab07004f33123e2c71ba043f8a62b0  inbox/speicher.py
- fp:dd233e414e35ce899c96312aea7da616bda5d94312b3d97c3c1c41407d948f89  inbox/texte_de.py
- fp:6fbe0e1ce3337121fa467e25a8aa8f8fba6416cbc1edc7e40f3a4f652a25a52b  inbox/texte_en.py
