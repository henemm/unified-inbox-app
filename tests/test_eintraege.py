"""Einträge von Claude lesen und verwerfen, eigene Notiz, Zusagen abhaken (Issue #82, Teil von #80). Alle Daten erfunden."""
import pytest

from inbox.regeln import Fehler
from test_konnektor import _einordnungen, _person, _sichtbar, aufruf, dienst, zugang  # noqa: F401
from test_dienst import MIT


async def web(dienst, methode, pfad, status=200, **kw):
    antwort = await getattr(dienst, methode)(pfad, headers=MIT, **kw)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


@pytest.fixture
def stoff(zugang):
    """Zugang plus eine Unterhaltung, eine Person und zwei Belege."""
    speicher, _, schluessel = zugang
    u, n = _sichtbar(speicher)
    return speicher, schluessel, u, n[:2], _person(speicher, "Ida Sommer")


def test_person_und_unterhaltung_liefern_eintraege_mit_herkunft_und_belegen(stoff):
    speicher, _, u, n, ida = stoff
    z = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Angebot schicken", n, angaben={"bis": "2026-12-31"})
    speicher.einordnung_setzen("notiz", {"person": ida}, "", "Mag kurze Mails.", n[:1])
    speicher.einordnung_setzen("merkmal", {"person": ida}, "Familie", "", n[:1])
    eintrag, = speicher.eintraege(unterhaltung=u)
    assert (eintrag["id"], eintrag["art"], eintrag["herkunft"], eintrag["bis"], eintrag["erledigt"]) == (z["id"], "zusage", "claude", "2026-12-31", False)
    assert [b["id"] for b in eintrag["belege"]] == sorted(n) and all(b["zeit"] for b in eintrag["belege"])
    arten = {e["art"]: e for e in speicher.person(ida)["eintraege"]}
    assert set(arten) == {"notiz", "merkmal"} and arten["merkmal"]["wert"] == "Familie" and arten["notiz"]["herkunft"] == "claude"
    assert "eintraege" not in speicher.person(ida, fuer_claude=True)
    assert speicher.eintraege(unterhaltung=u, fuer_claude=True) == []


async def test_verwerfen_wirkt_in_web_und_konnektor(dienst, stoff):
    speicher, schluessel, u, n, ida = stoff
    zusage = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Angebot schicken", n)
    notiz = speicher.einordnung_setzen("notiz", {"person": ida}, "", "Mag kurze Mails.", n[:1])
    merkmal = speicher.einordnung_setzen("merkmal", {"person": ida}, "Familie", "", n[:1])
    for e in (zusage, notiz, merkmal):
        await web(dienst, "post", f"/api/einordnungen/{e['id']}/verwerfen")
    assert not (await web(dienst, "get", f"/api/unterhaltungen/{u}"))["unterhaltung"]["eintraege"]
    assert not (await web(dienst, "get", f"/api/personen/{ida}"))["person"]["eintraege"]
    gelesen, _ = await aufruf(dienst, schluessel, "person_lesen", {"person": ida})
    assert "Mag kurze Mails." not in gelesen and "Familie" not in gelesen
    gelesen, _ = await aufruf(dienst, schluessel, "unterhaltung_lesen", {"unterhaltung": u})
    assert "Angebot schicken" not in gelesen
    text, fehler = await aufruf(dienst, schluessel, "zusage_erledigen", {"zusage": zusage["id"], "belege": n[:1]})
    assert fehler  # Verworfenes ist für Claude unbekannt
    await web(dienst, "post", f"/api/einordnungen/{zusage['id']}/verwerfen", status=404)


def test_verworfenes_legt_claude_aus_derselben_nachricht_nicht_erneut_an(stoff):
    speicher, _, u, n, ida = stoff
    zusage = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Angebot schicken", n[:1])
    notiz = speicher.einordnung_setzen("notiz", {"person": ida}, "", "Mag kurze Mails.", n[:1])
    merkmal = speicher.einordnung_setzen("merkmal", {"person": ida}, "Familie", "", n[:1])
    for e in (zusage, notiz, merkmal):
        speicher.einordnung_verwerfen(e["id"])
    with pytest.raises(Fehler) as f:
        speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "angebot SCHICKEN", n)
    assert f.value.code == "verworfen_bekannt"
    with pytest.raises(Fehler):
        speicher.einordnung_setzen("notiz", {"person": ida}, "", "Anders formuliert.", n)
    with pytest.raises(Fehler):
        speicher.einordnung_setzen("merkmal", {"person": ida}, "familie", "", n[:1])
    # andere Zusage, anderer Wert oder andere Nachricht sind erlaubt
    speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Rechnung schicken", n[:1])
    speicher.einordnung_setzen("merkmal", {"person": ida}, "Kollege", "", n[:1])
    speicher.einordnung_setzen("notiz", {"person": ida}, "", "Neue Nachricht.", n[1:])


async def test_zusage_abhaken_und_wieder_oeffnen(dienst, stoff):
    speicher, schluessel, u, n, _ = stoff
    z = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "an_mich", "Rückruf", n)
    assert await web(dienst, "post", f"/api/zusagen/{z['id']}/erledigt", json={"erledigt": True}) == {"id": z["id"], "erledigt": True}
    eintrag, = (await web(dienst, "get", f"/api/unterhaltungen/{u}"))["unterhaltung"]["eintraege"]
    assert eintrag["erledigt"] is True
    assert not speicher.zusagen(unterhaltung=u)
    await web(dienst, "post", f"/api/zusagen/{z['id']}/erledigt", json={"erledigt": False})
    assert [x["id"] for x in speicher.zusagen(unterhaltung=u)] == [z["id"]]
    text, fehler = await aufruf(dienst, schluessel, "zusage_erledigen", {"zusage": z["id"], "belege": n[:1]})
    assert not fehler, text  # Claude kann sie wieder abhaken
    await web(dienst, "post", "/api/zusagen/999999/erledigt", status=404, json={"erledigt": True})
    await web(dienst, "post", f"/api/zusagen/{z['id']}/erledigt", status=400, json={"erledigt": "vielleicht"})
    with pytest.raises(Fehler) as f:
        speicher.zusage_abhaken(z["id"], True, wer="claude")
    assert f.value.code == "nur_ich"


async def test_eigene_notiz_schreiben_aendern_und_loeschen(dienst, stoff):
    speicher, _, _, _, ida = stoff
    for text in ("Mag Tee.", "Mag Kaffee.", ""):
        antwort = await web(dienst, "post", f"/api/personen/{ida}/notiz", json={"notiz": text})
        assert antwort["person"]["notiz"] == text
    await web(dienst, "post", f"/api/personen/{ida}/notiz", status=400, json={})
    await web(dienst, "post", f"/api/personen/{ida}/notiz", status=400, json={"notiz": "x", "name": "Y"})


async def test_eigene_angaben_bleiben_bei_jedem_weg_ueber_den_konnektor_unveraendert(dienst, stoff):
    speicher, schluessel, u, n, ida = stoff
    await web(dienst, "post", f"/api/personen/{ida}/notiz", json={"notiz": "Meine eigene Notiz."})
    speicher.person_aendern(ida, {"merkmale": ["Nachbarin"]})
    vorher = tuple(speicher.db.execute("SELECT name, notiz, nicht_fuer_claude FROM personen WHERE id = ?", (ida,)).fetchone())
    merkmale = sorted(m[0] for m in speicher.db.execute("SELECT merkmal FROM merkmale WHERE person_id = ?", (ida,)))
    for werkzeug, eingaben in (("notiz_schreiben", {"person": ida, "text": "Claudes Sicht.", "belege": n}),
                               ("notiz_schreiben", {"person": ida, "text": "Noch einmal.", "belege": n}),
                               ("merkmal_setzen", {"person": ida, "merkmal": "nachbarin", "belege": n}),
                               ("merkmal_setzen", {"person": ida, "merkmal": "Neu", "belege": n}),
                               ("zusage_merken", {"person": ida, "richtung": "an_mich", "text": "Rückruf", "belege": n})):
        text, fehler = await aufruf(dienst, schluessel, werkzeug, eingaben)
        assert not fehler, text
    assert tuple(speicher.db.execute("SELECT name, notiz, nicht_fuer_claude FROM personen WHERE id = ?", (ida,)).fetchone()) == vorher
    assert sorted(m[0] for m in speicher.db.execute("SELECT merkmal FROM merkmale WHERE person_id = ?", (ida,))) == merkmale
    assert not _einordnungen(speicher, wer="ich")
    # Verwerfen und Abhaken gibt es über den Konnektor nicht
    from inbox import konnektor
    assert not [w for w in konnektor.WERKZEUGE if "verwerf" in w or "abhaken" in w]


async def test_ohne_sitzung_geht_nichts(dienst, stoff):
    speicher, _, u, n, ida = stoff
    z = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "an_mich", "Rückruf", n)
    for pfad, body in ((f"/api/einordnungen/{z['id']}/verwerfen", None), (f"/api/zusagen/{z['id']}/erledigt", {"erledigt": True}),
                       (f"/api/personen/{ida}/notiz", {"notiz": "x"})):
        assert (await dienst.post(pfad, json=body)).status == 401
        assert (await dienst.get(pfad, headers=MIT)).status >= 400
    assert speicher.zusagen(unterhaltung=u) and speicher.person(ida)["notiz"] == ""


def _andere_sichtbare_nachricht(speicher, u):
    """Eine Nachricht, die Claude sehen darf, aus einer anderen Unterhaltung als `u` (für Belege über Unterhaltungen hinweg)."""
    for v in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        if v["id"] != u:
            n = speicher.nachrichten(v["id"], anzahl=1, fuer_claude=True)["nachrichten"]
            if n:
                return v["id"], n[0]["id"]
    raise AssertionError("keine zweite Unterhaltung")


def test_jeder_beleg_nennt_seine_unterhaltung_nur_fuer_den_betreiber(stoff):  # Issue #90, AC-6
    speicher, _, u, n, ida = stoff
    v, fremd = _andere_sichtbare_nachricht(speicher, u)
    belege = [n[0], fremd]
    speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Angebot schicken", belege)
    speicher.einordnung_setzen("zusage", {"person": ida}, "an_mich", "Rückruf", belege)
    speicher.einordnung_setzen("notiz", {"person": ida}, "", "Mag kurze Mails.", belege)
    speicher.einordnung_setzen("merkmal", {"person": ida}, "Familie", "", belege)
    speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Plant das Hoffest mit.", belege)
    speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": u}, "", "Es geht um das Angebot.", belege)
    speicher.einordnung_setzen("einschaetzung", {"unterhaltung": u}, "wichtig", "", belege)
    erwartet = {n[0]: u, fremd: v}
    person = speicher.person(ida)
    gruppen = {"eintraege an der Unterhaltung": speicher.eintraege(unterhaltung=u),
               "eintraege an der Person": person["eintraege"],
               "zusammenfassungen": person["zusammenfassungen"],
               "einordnungen_zur_seite": speicher.einordnungen_zur_seite(u)}
    for name, eintraege in gruppen.items():
        assert eintraege, name
        for e in eintraege:
            assert {b["id"]: b.get("unterhaltung") for b in e["belege"]} == erwartet, (name, e)
            assert all(set(b) == {"id", "zeit", "unterhaltung"} for b in e["belege"]), (name, e)
    # Für Claude ändert sich nichts: keine dieser Sichten, die eigenen Einordnungen nennen nur Nummern.
    claude = speicher.person(ida, fuer_claude=True)
    assert "eintraege" not in claude and "zusammenfassungen" not in claude
    assert speicher.eintraege(unterhaltung=u, fuer_claude=True) == [] and speicher.eintraege(person=ida, fuer_claude=True) == []
    for e in speicher.einordnungen(unterhaltung=u, fuer_claude=True) + speicher.einordnungen(person=ida, fuer_claude=True):
        assert all(isinstance(b, int) for b in e["belege"]), e


async def test_belege_mit_unterhaltung_kommen_ueber_die_web_schnittstelle(dienst, stoff):  # Issue #90, AC-6
    speicher, _, u, n, ida = stoff
    speicher.einordnung_setzen("notiz", {"person": ida}, "", "Mag kurze Mails.", n[:1])
    speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Angebot schicken", n[:1])
    person = (await web(dienst, "get", f"/api/personen/{ida}"))["person"]
    assert [b["unterhaltung"] for e in person["eintraege"] for b in e["belege"]] == [u]
    unterhaltung = (await web(dienst, "get", f"/api/unterhaltungen/{u}"))["unterhaltung"]
    assert [b["unterhaltung"] for e in unterhaltung["eintraege"] for b in e["belege"]] == [u]
