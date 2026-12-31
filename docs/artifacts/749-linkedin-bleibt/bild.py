"""Helles Bild der Inbox nach #749 (Filter LinkedIn) aus dem erfundenen Beispielmonat: Datei als `test_bild_749.py` nach `tests/`
kopieren und mit `BILD_ORDNER=<Ziel> python -m pytest tests/test_bild_749.py` aufrufen."""
import os
from datetime import datetime, timedelta, timezone

from test_oberflaeche import HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture


async def test_bild(dienst, monat):
    speicher, _ = monat
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'linkedin'").fetchone()[0]
    person = {"art": "linkedin", "wert": "mira-tannhof-erfunden", "name": "Mira Tannhof"}
    u = speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "li-749", "unterhaltung": {"kennung": "li-749", "titel": "Mira Tannhof", "art": "direkt", "beteiligte": [person]},
        "zeit": (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), "richtung": "eingehend",
        "von": person, "text": "Darf ich dir unser Programm vorstellen?"})["unterhaltung"]
    beleg = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (u,)).fetchone()[0]
    speicher.bewertung_setzen(u, {"kurzfassung": "Stellt ihr Weiterbildungsprogramm vor.", "einschaetzung": "rundschreiben",
                                  "wichtig": False, "grund": "erfunden"}, [beleg])
    async with seite(dienst, "webkit", HANDY, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        await eingang(s)
        await s.locator(f'.bereiche a[href="#/unterhaltung/{u}"]').first.wait_for()
        await s.wait_for_timeout(800)
        await s.screenshot(path=os.path.join(os.environ.get("BILD_ORDNER", "."), "inbox-handy.png"))
