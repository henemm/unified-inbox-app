"""Helles Bild der Inbox nach #716 aus dem erfundenen Beispielmonat: Datei nach `tests/` kopieren und mit
`BILD_ORDNER=<Ziel> python -m pytest tests/<Datei>` aufrufen."""
import os

from test_oberflaeche import HANDY, dienst, seite  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, meldung_mit_fehler, monat  # noqa: F401 – monat ist eine Fixture


async def test_bild(dienst, monat):
    speicher, nummern = monat
    meldung_mit_fehler(speicher)
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'mail' LIMIT 1").fetchone()[0]
    for absender, name, betreff, text, einschaetzung in (
            ("hinweis@kontoschutz.example", "Kontoschutz", "Neues vertrautes Gerät in deinem Konto",
             "Nur prüfen, falls du das nicht warst.", "meldung_braucht_dich"),
            ("info@hoerbuch-lindenau.example", "Hörbuch Lindenau", "Neuer Katalog", "Jetzt stöbern.", "rundschreiben")):
        u = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"<{name}@erfunden.example>", "unterhaltung": {"kennung": name, "titel": betreff, "art": "direkt"},
            "zeit": "2026-12-26T09:00:00Z", "von": {"art": "mail", "wert": absender, "name": name},
            "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": betreff, "text": text})["unterhaltung"]
        beleg = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (u,)).fetchone()[0]
        speicher.bewertung_setzen(u, {"kurzfassung": text, "einschaetzung": einschaetzung, "wichtig": False, "grund": "erfunden"}, [beleg])
    async with seite(dienst, "webkit", HANDY, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        await eingang(s)
        await s.wait_for_timeout(800)
        await s.screenshot(path=os.path.join(os.environ.get("BILD_ORDNER", "."), "inbox-handy.png"))
