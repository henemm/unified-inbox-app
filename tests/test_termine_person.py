"""Seite der Person (Issue #88, Teil von #80): Termine je Person und Zusammenfassungen von Claude. Alle Daten sind erfunden."""
import pytest

from test_dienst import MIT
from test_konnektor import _person, _sichtbar, dienst, zugang  # noqa: F401

ICH = {"art": "mail", "wert": "robin@keller.example"}
IDA = {"art": "mail", "wert": "ida.sommer@lindenhof.example", "name": "Ida Sommer"}
BEN = {"art": "mail", "wert": "ben.wolf@lindenhof.example", "name": "Ben Wolf"}


@pytest.fixture
def welt(speicher):
    """Fünf Termine: drei mit Ida (davon einer zusätzlich mit Ben), einer nur mit Ben, einer ohne Teilnehmer."""
    s = speicher
    kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": ICH["wert"]})
    person_ida = s.person_anlegen({"name": "Ida Sommer"})["id"]
    person_ben = s.person_anlegen({"name": "Ben Wolf"})["id"]
    for nr, tag, leute in ((1, "05", [ICH, IDA]), (2, "12", [ICH, IDA, BEN]), (3, "19", [ICH, IDA]), (4, "20", [ICH, BEN]), (5, "21", [ICH])):
        s.termin_aufnehmen(kalender, {"kennung": f"t{nr}", "titel": f"Termin {nr}", "beginn": f"2026-12-{tag}T15:00:00+01:00",
                                      "ende": f"2026-12-{tag}T16:00:00+01:00", "teilnehmer": leute})
    for person, kennung in ((person_ida, IDA), (person_ben, BEN)):
        s.db.execute("UPDATE kennungen SET person_id = ?, stand = 'bestaetigt' WHERE art = 'mail' AND wert = ?", (person, kennung["wert"]))
    return s, person_ida, person_ben


def titel(termine):
    return [t["titel"] for t in termine]


def test_termine_je_person_nach_beginn_mit_anzahl_und_richtung(welt):
    s, ida, ben = welt
    assert titel(s.termine(person=ida)) == ["Termin 1", "Termin 2", "Termin 3"]
    assert titel(s.termine(person=ben)) == ["Termin 2", "Termin 4"]
    assert titel(s.termine(person=ida, absteigend=True, anzahl=2)) == ["Termin 3", "Termin 2"]
    assert titel(s.termine(person=ida, von="2026-12-10", anzahl=1)) == ["Termin 2"]


def test_termine_je_person_fuer_claude_wie_termine(welt):
    s, ida, _ = welt
    assert titel(s.termine(person=ida, fuer_claude=True)) == titel(s.termine(fuer_claude=True, person=ida))


async def test_termine_web_je_person_und_fehler(dienst, welt):
    s, ida, ben = welt
    antwort = await dienst.get(f"/api/termine?person={ida}&anzahl=2&absteigend=1", headers=MIT)
    assert antwort.status == 200
    assert titel((await antwort.json())["termine"]) == ["Termin 3", "Termin 2"]
    assert (await dienst.get("/api/termine?person=999999", headers=MIT)).status == 404
    assert (await dienst.get(f"/api/termine?person={ida}&anzahl=0", headers=MIT)).status == 400
    assert (await dienst.get(f"/api/termine?person={ida}&anzahl=101", headers=MIT)).status == 400
    assert (await dienst.get(f"/api/termine?person={ida}&absteigend=2", headers=MIT)).status == 400
    assert (await dienst.get(f"/api/termine?person={ida}&unfug=1", headers=MIT)).status == 400
    assert (await dienst.get("/api/termine?person=abc", headers=MIT)).status == 400


def test_person_liefert_zusammenfassungen_nur_dem_betreiber(zugang):
    speicher, _, _ = zugang
    u, n = _sichtbar(speicher)
    ida = _person(speicher, "Ida Sommer")
    z = speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Plant das Hoffest mit.", n[:2])
    speicher.einordnung_setzen("notiz", {"person": ida}, "", "Mag kurze Mails.", n[:1])
    eintrag, = speicher.person(ida)["zusammenfassungen"]
    assert (eintrag["id"], eintrag["text"], eintrag["herkunft"]) == (z["id"], "Plant das Hoffest mit.", "claude")
    assert [b["id"] for b in eintrag["belege"]] == sorted(n[:2]) and all(b["zeit"] for b in eintrag["belege"])
    assert "zusammenfassungen" not in speicher.person(ida, fuer_claude=True)
