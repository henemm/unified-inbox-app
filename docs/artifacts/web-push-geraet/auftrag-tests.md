# Auftrag: TDD-RED Dienst-Teile Web-Push (#26)

Arbeitsverzeichnis: /Users/hem/Developer/unified-inbox-app/.claude/worktrees/issue-26-web-push (Git-Worktree, dort bleiben). Python-venv: /Users/hem/Developer/unified-inbox-app/.venv (pytest dort).
Spec: docs/specs/fast/web-push.md. Nur Tests schreiben, Produktionscode nicht anfassen; keine Oberfläche, kein sw.js/app.js.

Datei tests/test_mitteilungen.py: Unit-Tests für AC-1 bis AC-8, AC-11 und die Katalog-Texte aus AC-12 (neuer Schlüssel web.hinweis.mitteilung.probe, Deutsch und Englisch). Vorbild: tests/test_installierbar.py, tests/conftest.py.

Vorgesehene API (so benennen):
- inbox/mitteilungen.py, Klasse Mitteilungen(speicher, adresse, sender=None, uhr=None)
- verfuegbar(), oeffentlicher_schluessel(), anmelden(passkey_id, endpoint, p256dh, auth) mit ValueError bei http, Loopback, privater oder roher IP, über 512 Zeichen, falschen Schlüsselgrößen
- abmelden(passkey_id), angemeldet(passkey_id), async senden(anlass, nur_passkey_id=None) mit austauschbarem async Sender (endpoint, header, body) -> Statuscode; 404/410 löscht das Abo
- verschluesseln nach RFC 8291 mit Testvektor aus Anhang A (Zufallswert, Salt, Server-Schlüssel einsetzbar), vapid_kopf(endpoint)
- Routen in inbox/dienst.py: GET /api/mitteilungen, POST /api/mitteilungen/anmelden, /abmelden, /probe, nur mit Sitzung

Danach die neuen Tests gezielt laufen lassen, Ausgabe in docs/artifacts/web-push-geraet/test-red-output.txt (müssen an fehlender Funktion scheitern). Nur erfundene Daten.
Bericht: Dateien, Tests je AC, Hinweise zur API.
