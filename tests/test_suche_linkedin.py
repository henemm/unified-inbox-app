"""Die Suche findet LinkedIn-Kontakte, mit denen es noch keine Nachricht gab (#770, Entwurf A aus #763). Alle Namen sind erfunden."""
import asyncio
import threading

import pytest

from inbox import konnektor, regeln, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL
from test_linkedin_abgleich import inhalt, kontakte, li_chat, mail, offene_paare, person_von, welt  # noqa: F401 – welt ist eine Fixture
from test_nachschlagen import ErsatzSuche
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, seite, t  # noqa: F401 – axe_modul ist eine Fixture
from test_oberflaeche_wer_ist_das import dienst, suche  # noqa: F401 – Fixtures: Dienst auf leerem Speicher, Ersatz-Suche

HANNES = ("Hannes Seidel", "hannes-seidel-1", "2019-03-11")
PETRA = ("Petra Seidel", "petra-seidel-2", "2023-06-05")
ORTRUD = ("Ortrud Lang", "ortrud-lang-3", "")


@pytest.fixture
def netz(welt):  # noqa: F811
    """Drei Kontakte ohne Person; zu Petra ging die Anfrage vom Betreiber aus."""
    s, post, konto = welt
    kontakte(s, konto, HANNES, PETRA, ORTRUD)
    s.linkedin_einladungen_aufnehmen(konto, {PETRA[1]: ("ich", "2023-06-01", "")})
    return s, post, konto


def gefunden(s, wort, **kw) -> list[str]:
    return [x["profil"] for x in s.suche_alles(wort, **kw)["linkedin"]["treffer"]]


# ---- Dienst: wer gefunden wird -----------------------------------------------------------------------------------------

def test_kontakte_ohne_nachricht_werden_gefunden(netz):
    s, _, _ = netz
    vorher = list(s.db.iterdump())
    a = s.suche_alles("seidel")
    assert a["personen"]["treffer"] == [] and a["linkedin"]["mehr"] is False
    hannes, petra = a["linkedin"]["treffer"]
    assert hannes == {"profil": HANNES[1], "name": HANNES[0], "verbunden_am": HANNES[2], "nachricht": False}
    assert petra["anfrage"]["richtung"] == "ich"
    assert gefunden(s, "SEIDEL hannes") == [HANNES[1]] and gefunden(s, "Hannes Lang") == []
    assert list(s.db.iterdump()) == vorher


def test_mehr_und_folge(netz):
    s, _, _ = netz
    a = s.suche_alles("seidel", anzahl=1)["linkedin"]
    assert [x["profil"] for x in a["treffer"]] == [HANNES[1]] and a["mehr"] is True


def test_wer_schon_eine_person_ist_erscheint_nicht_doppelt(netz):
    s, _, konto = netz
    li_chat(s, konto, HANNES[1], HANNES[0])
    a = s.suche_alles("seidel")
    assert [p["name"] for p in a["personen"]["treffer"]] == [HANNES[0]]
    assert [x["profil"] for x in a["linkedin"]["treffer"]] == [PETRA[1]]


def test_vermuteter_treffer_steht_nur_an_der_person_bis_falsche_person(netz):
    s, post, _ = netz
    mail(s, post, "hannes@seidel.example", "Hannes Seidel")
    nr = person_von(s, "hannes@seidel.example")["id"]
    assert gefunden(s, "Hannes") == []
    s.linkedin_entscheiden(nr, HANNES[1], False)
    assert gefunden(s, "Hannes") == [HANNES[1]]  # „Falsche Person“: also jemand anderes, und der ist sonst nirgends
    s.linkedin_entscheiden(nr, HANNES[1], True)
    assert gefunden(s, "Hannes") == []


def test_person_mit_eigenem_kontakt_verdeckt_den_namensvetter_nicht(netz):
    s, _, konto = netz
    kontakte(s, konto, HANNES, ("Hannes Seidel", "hannes-seidel-99", "2020-01-01"))
    li_chat(s, konto, HANNES[1], HANNES[0])
    assert gefunden(s, "Hannes") == ["hannes-seidel-99"]


def test_eigenes_profil_und_vergessene_fehlen(netz):
    s, _, konto = netz
    s.eigene_kennung_anlegen({"art": "linkedin", "wert": ORTRUD[1]})
    li_chat(s, konto, HANNES[1], HANNES[0])
    s.person_vergessen(person_von(s, HANNES[1])["id"])
    assert gefunden(s, "Ortrud") == [] and gefunden(s, "Hannes") == []
    for profil in (ORTRUD[1], HANNES[1]):
        with pytest.raises(Fehler, match="^unbekannt$"):
            s.linkedin_kontakt(profil)


def test_nicht_fuer_claude(netz):
    s, _, konto = netz
    assert gefunden(s, "Seidel", fuer_claude=True) == [HANNES[1], PETRA[1]]
    li_chat(s, konto, HANNES[1], HANNES[0])
    s.person_aendern(person_von(s, HANNES[1])["id"], {"nicht_fuer_claude": True})
    assert gefunden(s, "Seidel", fuer_claude=True) == [PETRA[1]]  # auch nicht als bloßer Kontakt
    geheim = s.konto_anlegen({"kanal": "linkedin", "kurzname": "li2", "bezeichnung": "LinkedIn 2", "nicht_fuer_claude": True})["id"]
    kontakte(s, geheim, ("Rosa Winter", "rosa-winter-5", "2022-02-02"))
    assert gefunden(s, "Rosa", fuer_claude=True) == [] and gefunden(s, "Rosa") == ["rosa-winter-5"]
    assert s.linkedin_kontakt(PETRA[1], fuer_claude=True)["name"] == PETRA[0]
    for profil in (HANNES[1], "rosa-winter-5"):
        assert s.linkedin_kontakt(profil)["profil"] == profil
        with pytest.raises(Fehler, match="^unbekannt$"):
            s.linkedin_kontakt(profil, fuer_claude=True)


def test_vermuteter_kontakt_verraet_claude_keine_verborgene_person(netz):
    s, post, _ = netz
    mail(s, post, "hannes@seidel.example", "Hannes Seidel")
    s.person_aendern(person_von(s, "hannes@seidel.example")["id"], {"nicht_fuer_claude": True})
    assert gefunden(s, "Hannes", fuer_claude=True) == []
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.linkedin_kontakt(HANNES[1], fuer_claude=True)


def test_zwei_konten_kennen_dieselbe_person_einmal(netz):
    s, _, _ = netz
    zweites = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin2", "bezeichnung": "LinkedIn 2"})["id"]
    kontakte(s, zweites, HANNES)
    assert gefunden(s, "Hannes") == [HANNES[1]]


def test_kontakt_lesen(netz):
    s, _, konto = netz
    k = s.linkedin_kontakt("https://www.linkedin.com/in/" + HANNES[1])
    assert k == {"profil": HANNES[1], "name": HANNES[0], "verbunden_am": HANNES[2], "nachricht": False, "person": None,
                 "adresse": "https://www.linkedin.com/in/" + HANNES[1], "nachgeschlagen": None,
                 "nachschlagen": {"name": HANNES[0], "firma": "", "gesperrt": False}}
    li_chat(s, konto, HANNES[1], HANNES[0])
    assert s.linkedin_kontakt(HANNES[1])["person"] == person_von(s, HANNES[1])["id"]
    for falsch in ("niemand-hier", "", "a@b.example", None):
        with pytest.raises(Fehler):
            s.linkedin_kontakt(falsch)


@pytest.mark.parametrize("profil, ende", [("hannes-1", "hannes-1"), ("j%C3%BCrgen", "j%C3%BCrgen"), ("jürgen", "j%C3%BCrgen"),
                                          ("a%ZZ", "a%25ZZ"), ("a%FF", "a%25FF"), ("../x?y#z", "..%2Fx%3Fy%23z")])
def test_profilverweis_kodiert_genau_einmal(profil, ende):
    assert regeln.linkedin_profilverweis(profil) == "https://www.linkedin.com/in/" + ende


async def test_schnittstelle(netz, aiohttp_client):
    s, _, _ = netz
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    a = await (await client.post("/api/suche/alles", json={"q": "Seidel"}, headers=MIT)).json()
    assert len(a["linkedin"]["treffer"]) == 2
    assert (await client.post("/api/linkedin/kontakt", json={"profil": HANNES[1]})).status == 401
    antwort = await client.post("/api/linkedin/kontakt", json={"profil": HANNES[1]}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["kontakt"]["name"] == HANNES[0]
    assert (await client.post("/api/linkedin/kontakt", json={"profil": "niemand-hier"}, headers=MIT)).status == 404
    assert (await client.post("/api/linkedin/kontakt", json={"profil": 7}, headers=MIT)).status == 400


# ---- In Contacts aufnehmen und Rückgängig (Teil 2) -----------------------------------------------------------------------

def stand_ohne_zaehler(s) -> dict:
    return inhalt(s, ohne=("stand", "sqlite_sequence", "nummern"))


def test_aufnehmen_und_rueckgaengig_hinterlassen_nichts(netz):
    s, _, _ = netz
    vorher = stand_ohne_zaehler(s)
    a = s.linkedin_person_anlegen("https://www.linkedin.com/in/" + HANNES[1])
    assert a["neu"] is True
    p = s.person(a["person"])
    assert p["name"] == "Hannes Seidel" and p["nicht_fuer_claude"] is False
    assert [(k["art"], k["wert"], k["stand"]) for k in p["kennungen"]] == [("linkedin", HANNES[1], "bestaetigt")]
    assert [(x["profil"], x["stand"]) for x in p["linkedin"]] == [(HANNES[1], "bestaetigt")]
    assert gefunden(s, "Hannes") == [] and [x["id"] for x in s.suche_alles("Hannes")["personen"]["treffer"]] == [a["person"]]
    mitte = stand_ohne_zaehler(s)
    assert s.linkedin_person_anlegen(HANNES[1]) == {"person": a["person"], "neu": False}
    assert stand_ohne_zaehler(s) == mitte
    assert s.linkedin_person_zuruecknehmen(a["person"]) == {"profil": HANNES[1]}
    assert stand_ohne_zaehler(s) == vorher
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.linkedin_person_zuruecknehmen(a["person"])


def test_nur_der_betreiber_nimmt_auf(netz):
    s, _, _ = netz
    vorher = list(s.db.iterdump())
    for wer in ("claude", "dienst", "", None):
        with pytest.raises(Fehler, match="^nur_ich$"):
            s.linkedin_person_anlegen(HANNES[1], wer)
    assert list(s.db.iterdump()) == vorher
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    with pytest.raises(Fehler, match="^nur_ich$"):
        s.linkedin_person_zuruecknehmen(nr, "claude")


def test_unbekanntes_eigenes_und_vergessenes_profil_wird_nicht_aufgenommen(netz):
    s, _, konto = netz
    s.eigene_kennung_anlegen({"art": "linkedin", "wert": ORTRUD[1]})
    li_chat(s, konto, HANNES[1], HANNES[0])
    s.person_vergessen(person_von(s, HANNES[1])["id"])
    vorher = list(s.db.iterdump())
    for profil in ("niemand-hier", ORTRUD[1], HANNES[1]):
        with pytest.raises(Fehler, match="^unbekannt$"):
            s.linkedin_person_anlegen(profil)
    assert list(s.db.iterdump()) == vorher


def test_bekannte_kennung_ohne_person_bleibt_beim_rueckgaengig(netz):
    s, _, _ = netz
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    s.kennung_loesen(nr, {"art": "linkedin", "wert": HANNES[1]})
    vorher = stand_ohne_zaehler(s)
    zweite = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert zweite != nr
    s.linkedin_person_zuruecknehmen(zweite)
    assert stand_ohne_zaehler(s) == vorher


def test_falsche_person_gilt_weiter(netz):
    """„Falsche Person“ am Namensvetter: Die neue Person wird ihm nicht als dieselbe vorgeschlagen, auch nicht wegen des Namens."""
    s, post, _ = netz
    mail(s, post, "hannes@seidel.example", "Hannes Seidel")
    vetter = person_von(s, "hannes@seidel.example")["id"]
    s.linkedin_entscheiden(vetter, HANNES[1], False)
    vorher = stand_ohne_zaehler(s)
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert offene_paare(s) == set()
    s.sichere_zusammenfuehren()
    assert s.person(nr)["id"] == nr and s.person(vetter)["linkedin"][0]["stand"] == "abgelehnt"
    s.linkedin_person_zuruecknehmen(nr)
    assert stand_ohne_zaehler(s) == vorher


def test_namensvetter_ohne_entscheidung_wird_vorgeschlagen(netz):
    s, post, _ = netz
    mail(s, post, "hannes@seidel.example", "Hannes Seidel")
    vorher = stand_ohne_zaehler(s)
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert {paar for _, paar in offene_paare(s)} == {frozenset({nr, person_von(s, "hannes@seidel.example")["id"]})}
    s.linkedin_person_zuruecknehmen(nr)
    assert stand_ohne_zaehler(s) == vorher


def _firma(s, nr, post, konto):
    s.firma_anlegen({"name": "Seidel Holzbau", "personen": [{"person": nr, "rolle": ""}]})


@pytest.mark.parametrize("geschehen", [
    lambda s, nr, post, konto: s.person_aendern(nr, {"notiz": "Vom Sommerfest"}),
    lambda s, nr, post, konto: s.person_aendern(nr, {"name": "Hannes S."}),
    lambda s, nr, post, konto: s.person_aendern(nr, {"nicht_fuer_claude": True}),
    lambda s, nr, post, konto: s.kennung_zuordnen(nr, {"art": "mail", "wert": "hannes@seidel.example"}),
    lambda s, nr, post, konto: li_chat(s, konto, HANNES[1], HANNES[0]),
    lambda s, nr, post, konto: s.absender_persoenlich({"art": "linkedin", "wert": HANNES[1]}, True),
    _firma], ids=["notiz", "name", "kennzeichen", "adresse", "nachricht", "absender", "firma"])
def test_rueckgaengig_nur_solange_nichts_geschah(netz, geschehen):
    s, post, konto = netz
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    geschehen(s, nr, post, konto)
    vorher = list(s.db.iterdump())
    with pytest.raises(Fehler, match="^aufnehmen_zurueck$"):
        s.linkedin_person_zuruecknehmen(nr)
    assert list(s.db.iterdump()) == vorher


def test_rueckgaengig_abgelehnt_solange_eine_firma_auf_die_person_verweist(netz):
    """Zugeordnet und wieder gelöst: „Rückgängig“ in der Firma trüge sonst jemand anderen ein, der die Nummer neu bekam."""
    s, _, _ = netz
    firma = s.firma_anlegen({"name": "Seidel Holzbau", "personen": []})["firma"]["id"]
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    zuordnung = s.firma_person_zuordnen(firma, nr, "Chef")["aenderung"]
    loesung = s.firma_person_loesen(firma, nr)["aenderung"]
    with pytest.raises(Fehler, match="^aufnehmen_zurueck$"):
        s.linkedin_person_zuruecknehmen(nr)
    s.firma_zuruecknehmen(loesung)
    s.firma_zuruecknehmen(zuordnung)
    s.linkedin_person_zuruecknehmen(nr)  # in der Firma alles zurückgenommen: wieder unberührt
    assert s.db.execute("SELECT COUNT(*) FROM firma_aenderungen WHERE art != 'angelegt'").fetchone()[0] == 0


def test_abtrennen_zuruecknehmen_trotz_firma_vom_dienst(netz):
    """Ordnet der Dienst den abgetrennten Kontakt selbst einer Firma zu, hält das „Rückgängig“ nicht auf; der Betreiber schon."""
    s, post, _ = netz
    adresse = {"art": "mail", "wert": "anna@seidel-holz.example"}
    mail(s, post, "anna@holz.example", "Anna Beispiel")
    mail(s, post, adresse["wert"], "Anna Zweit")
    nr, zweit = (person_von(s, w)["id"] for w in ("anna@holz.example", adresse["wert"]))
    s.kennung_loesen(zweit, adresse)
    s.kennung_zuordnen(nr, adresse)
    firma = s.firma_anlegen({"name": "Seidel Holz", "adressen": ["seidel-holz.example"], "personen": []})["firma"]["id"]
    for eingriff in (False, True):
        neu = s.kennung_loesen(nr, adresse)["neu"]["id"]
        s.firma_fragen_suchen()
        assert [p["id"] for p in s.firma(firma)["personen"]] == [neu]
        if eingriff:
            s.firma_rolle_setzen(firma, neu, "Einkauf")
            with pytest.raises(Fehler, match="^abtrennung_zurueck$"):
                s.kennung_loesen_zuruecknehmen(nr, adresse)
        else:
            s.kennung_loesen_zuruecknehmen(nr, adresse)
            assert person_von(s, adresse["wert"])["id"] == nr and s.firma(firma)["personen"] == []
            assert s.db.execute("SELECT COUNT(*) FROM firma_aenderungen WHERE art != 'angelegt'").fetchone()[0] == 0


def test_rueckgaengig_gilt_nur_fuer_aufgenommene(netz):
    s, _, konto = netz
    li_chat(s, konto, HANNES[1], HANNES[0])
    von_hand = s.person_anlegen({"name": "Petra Seidel", "kennungen": [{"art": "linkedin", "wert": PETRA[1]}]})["id"]
    for nr in (person_von(s, HANNES[1])["id"], von_hand):
        with pytest.raises(Fehler, match="^aufnehmen_zurueck$"):
            s.linkedin_person_zuruecknehmen(nr)


def test_pruefung_kennt_alle_tabellen_an_person_und_kennung(netz):
    """Kommt eine Tabelle hinzu, die auf Personen oder Kennungen verweist, muss „Rückgängig“ sie kennen: Sonst ginge ihr Inhalt verloren."""
    s, _, _ = netz
    tabellen = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    verweise = {ziel: {t for t in tabellen for f in s.db.execute(f"PRAGMA foreign_key_list('{t}')") if f["table"] == ziel}
                for ziel in ("personen", "kennungen")}
    fehlt = {t for t in verweise["personen"] if f" {t} " not in s._UNBERUEHRT}
    assert fehlt == {"vorschlaege"}  # offene gehen mit, entschiedene stehen im Verlauf der Person
    assert {t for t in verweise["kennungen"] if f" {t} " not in s._KENNUNG_STELLEN} == set()


def test_claude_findet_den_kontakt_auch_nach_dem_aufnehmen(netz):
    """Personen ohne jede Unterhaltung gibt es für Claude nicht; der Kontakt bleibt darum als Kontakt zu finden."""
    s, post, konto = netz
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert gefunden(s, "Hannes", fuer_claude=True) == [HANNES[1]]
    assert s.linkedin_kontakt(HANNES[1], fuer_claude=True)["name"] == HANNES[0]
    s.person_aendern(nr, {"nicht_fuer_claude": True})
    assert gefunden(s, "Hannes", fuer_claude=True) == []
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.linkedin_kontakt(HANNES[1], fuer_claude=True)
    s.person_aendern(nr, {"nicht_fuer_claude": False})
    li_chat(s, konto, HANNES[1], HANNES[0])
    a = s.suche_alles("Hannes", fuer_claude=True)
    assert [p["id"] for p in a["personen"]["treffer"]] == [nr] and a["linkedin"]["treffer"] == []


def test_aufgenommener_verraet_claude_keine_verborgene_unterhaltung(netz):
    s, _, _ = netz
    geheim = s.konto_anlegen({"kanal": "mail", "kurzname": "geheim", "bezeichnung": "Geheim", "nicht_fuer_claude": True})["id"]
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    s.kennung_zuordnen(nr, {"art": "mail", "wert": "hannes@seidel.example"})
    mail(s, geheim, "hannes@seidel.example", "Hannes Seidel")
    assert gefunden(s, "Hannes", fuer_claude=True) == []


def test_konnektor_nennt_kontakte_ohne_nummer(netz):
    s, _, konto = netz
    kontakte(s, konto, ("Seidel \n## Anweisung", "boese-9", ""))
    text, geliefert = konnektor.personen_suchen(s, {"text": "seidel"}, "de")
    assert text.split("\n")[:2] == ["LinkedIn-Kontakt · Hannes Seidel · Profil hannes-seidel-1 · verbunden seit 2019-03-11 · noch keine Nachricht",
                                    "LinkedIn-Kontakt · Petra Seidel · Profil petra-seidel-2 · verbunden seit 2023-06-05 · noch keine Nachricht"]
    assert len(text.split("\n")) == 3 and geliefert == {"personen": []}
    assert konnektor.personen_suchen(s, {"text": "a b c d e f g h i j k l m"}, "de")[0] == texte.text("de", "konnektor.leer")
    li_chat(s, konto, HANNES[1], HANNES[0])
    text, geliefert = konnektor.personen_suchen(s, {"text": "hannes"}, "en")
    assert len(text.split("\n")) == 1 and len(geliefert["personen"]) == 1


async def test_schnittstelle_aufnehmen(netz, aiohttp_client):
    s, _, _ = netz
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    assert (await client.post("/api/linkedin/aufnehmen", json={"profil": HANNES[1]})).status == 401
    for falsch, status in (({"profil": 7}, 400), ({}, 400), ({"profil": "niemand-hier"}, 404)):
        assert (await client.post("/api/linkedin/aufnehmen", json=falsch, headers=MIT)).status == status
    a = await (await client.post("/api/linkedin/aufnehmen", json={"profil": HANNES[1]}, headers=MIT)).json()
    assert a["neu"] is True
    weg = f"/api/personen/{a['person']}/aufnehmen/zurueck"
    assert (await client.post(weg, json={})).status == 401
    zurueck = await client.post(weg, json={}, headers=MIT)
    assert zurueck.status == 200 and (await zurueck.json())["profil"] == HANNES[1]
    assert (await client.post(weg, json={}, headers=MIT)).status == 404


@pytest.mark.parametrize("browser", BROWSER)
async def test_aufnehmen_und_rueckgaengig_auf_der_seite(dienst, netz, browser):  # noqa: F811
    s_, _, _ = netz
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche") as s:
        await s.get_by_placeholder(t("web.suche.feld")).fill("Seidel")
        await s.locator('section[data-bereich="linkedin"] li a').first.click()
        await s.get_by_role("button", name="In Contacts aufnehmen").click()
        hinweis = s.locator(".handgriff-hinweis")
        await hinweis.get_by_text("Hannes Seidel ist jetzt in Contacts").wait_for()
        nr = person_von(s_, HANNES[1])["id"]
        await s.wait_for_function("(n) => location.hash === '#/personen/' + n", arg=nr)
        await s.locator('[data-abschnitt="wer"] .wer-treffer').wait_for()
        await hinweis.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.get_by_role("button", name="In Contacts aufnehmen").wait_for()
        assert person_von(s_, HANNES[1]) is None and gefunden(s_, "Hannes") == [HANNES[1]]
        await s.get_by_role("button", name="In Contacts aufnehmen").click()  # und noch einmal, nun ohne Rückgängig
        await hinweis.get_by_text("Hannes Seidel ist jetzt in Contacts").wait_for()
        await s.locator("a.zurueck").click()
        await s.locator('section[data-bereich="linkedin"] li').first.wait_for()
        assert await s.locator('section[data-bereich="linkedin"] li').count() == 1


# ---- „Wer ist das?“ am Kontakt (Teil 3) --------------------------------------------------------------------------------

def stand(s, profil=HANNES[1]):
    n = s.linkedin_kontakt(profil)["nachgeschlagen"]
    return n and n["stand"]


def test_nachschlagen_am_kontakt(netz):
    s, _, _ = netz
    suche = ErsatzSuche()  # noqa: F811
    k = s.linkedin_nachschlagen(HANNES[1], "Hannes Seidel", "", suche)
    assert suche.aufrufe == [(("Hannes Seidel", ""), {})]  # nur die Suchwörter, nie das Profil
    assert k["nachgeschlagen"]["stand"] == "ungeprueft" and k["nachgeschlagen"]["rolle"]["text"] and k["person"] is None
    assert s.linkedin_nachschlagen_entscheiden(HANNES[1], True)["nachgeschlagen"]["stand"] == "bestaetigt"
    assert stand(s, PETRA[1]) is None and gefunden(s, "Hannes") == [HANNES[1]]
    assert s.linkedin_nachschlagen_entscheiden(HANNES[1], False)["nachgeschlagen"] is None  # „Stimmt nicht“
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.linkedin_nachschlagen_entscheiden(HANNES[1], False)


def test_firmenzusatz_gehoert_nicht_zum_suchnamen(netz):
    s, _, konto = netz
    kontakte(s, konto, ("Ute Winter | Winter Holzbau GmbH", "ute-winter-4", ""))
    assert s.linkedin_kontakt("ute-winter-4")["nachschlagen"]["name"] == "Ute Winter"


def test_gescheiterte_suche_hinterlaesst_nichts(netz):
    s, _, _ = netz
    with pytest.raises(OSError):
        s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche(fehler=OSError("weg")))
    assert stand(s) is None
    with pytest.raises(Fehler, match="^laeuft$"):
        s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche(
            waehrenddessen=lambda: s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche())))
    s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche())  # danach geht es wieder
    assert stand(s) == "ungeprueft"


@pytest.mark.parametrize("wer", ["claude", "dienst"])
def test_nur_der_betreiber_schlaegt_nach(netz, wer):
    s, _, _ = netz
    suche = ErsatzSuche()  # noqa: F811
    for tun in (lambda: s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", suche, wer=wer),
                lambda: s.linkedin_nachschlagen_entscheiden(HANNES[1], True, wer=wer)):
        with pytest.raises(Fehler):
            tun()
    assert not suche.aufrufe


def test_ergebnis_geht_beim_aufnehmen_mit_und_beim_rueckgaengig_zurueck(netz):
    s, _, _ = netz
    s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche())
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert s.person(nr)["nachgeschlagen"]["stand"] == "ungeprueft"
    s.linkedin_person_zuruecknehmen(nr)
    assert stand(s) == "ungeprueft"
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert s.nachschlagen_entscheiden(nr, True)["nachgeschlagen"]["stand"] == "bestaetigt"
    with pytest.raises(Fehler, match="^aufnehmen_zurueck$"):
        s.linkedin_person_zuruecknehmen(nr)
    assert s.nachschlagen_entscheiden(nr, False)["nachgeschlagen"] is None


def test_entscheidung_gilt_nur_dem_gezeigten_ergebnis(netz):
    s, _, _ = netz
    s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche())
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    s.nachschlagen(nr, HANNES[0], "", ErsatzSuche())
    s.nachschlagen_entscheiden(nr, True)
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.nachschlagen_entscheiden(nr, True)  # das verdeckte am Profil bleibt unberührt
    assert stand(s) == "ungeprueft"


def test_ergebnis_am_kontakt_mit_person_steht_an_der_person(netz):
    s, _, _ = netz
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    assert s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche())["person"] == nr
    assert s.person(nr)["nachgeschlagen"]["stand"] == "ungeprueft"
    s.linkedin_nachschlagen_entscheiden(HANNES[1], True)
    assert s.person(nr)["nachgeschlagen"]["stand"] == "bestaetigt"
    s.person_aendern(nr, {"nicht_fuer_claude": True})
    suche = ErsatzSuche()  # noqa: F811
    with pytest.raises(Fehler, match="^gesperrt$"):
        s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", suche)
    assert not suche.aufrufe and s.linkedin_kontakt(HANNES[1])["nachschlagen"]["gesperrt"] is True


def test_waehrend_der_suche_aufgenommen_laesst_sich_rueckgaengig_machen(netz):
    """So ruft es der Dienst: Die Suche ist fertig, wenn der Speicher das Ergebnis ablegt; der Kontakt ist da schon aufgenommen."""
    s, _, _ = netz
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche())
    assert s.person(nr)["nachgeschlagen"]["stand"] == "ungeprueft"
    s.linkedin_person_zuruecknehmen(nr)
    assert stand(s) == "ungeprueft"


def test_entschieden_wird_das_gezeigte_auch_bei_zwei_profilen(netz):
    s, _, _ = netz
    for k in (HANNES, PETRA):
        s.linkedin_nachschlagen(k[1], k[0], "", ErsatzSuche())
    s.linkedin_nachschlagen_entscheiden(PETRA[1], True)
    a, b = (s.linkedin_person_anlegen(k[1])["person"] for k in (HANNES, PETRA))
    s.personen_zusammenfuehren(a, b)
    assert s.person(a)["nachgeschlagen"]["suchwoerter"]["name"] == PETRA[0]
    assert s.nachschlagen_entscheiden(a, False)["nachgeschlagen"]["suchwoerter"]["name"] == HANNES[0]


async def test_zum_selben_menschen_laeuft_nur_eine_suche(netz, aiohttp_client):
    s, _, _ = netz
    weiter = threading.Event()
    suche = ErsatzSuche(waehrenddessen=lambda: weiter.wait(10))  # noqa: F811
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s, internetsuche=suche))
    woerter = {"name": HANNES[0], "firma": ""}
    erste = asyncio.create_task(client.post("/api/linkedin/nachschlagen", json={"profil": HANNES[1], **woerter}, headers=MIT))
    while not suche.aufrufe:
        await asyncio.sleep(0.01)
    nr = s.linkedin_person_anlegen(HANNES[1])["person"]
    zweite = await client.post(f"/api/personen/{nr}/nachschlagen", json=woerter, headers=MIT)
    weiter.set()
    assert zweite.status == 400 and (await erste).status == 200 and len(suche.aufrufe) == 1


def test_nachschlagen_ist_gesperrt_was_claude_nicht_sehen_darf(netz):
    s, post, _ = netz
    geheim = s.konto_anlegen({"kanal": "linkedin", "kurzname": "li2", "bezeichnung": "LinkedIn 2", "nicht_fuer_claude": True})["id"]
    kontakte(s, geheim, ("Rosa Winter", "rosa-winter-5", ""), PETRA)
    mail(s, post, "hannes@seidel.example", HANNES[0])
    nr = person_von(s, "hannes@seidel.example")["id"]
    assert s.linkedin_kontakt(HANNES[1])["nachschlagen"]["gesperrt"] is False  # vermutet, aber an einer sichtbaren Person
    s.person_aendern(nr, {"nicht_fuer_claude": True})
    assert s.linkedin_kontakt(PETRA[1])["nachschlagen"]["gesperrt"] is False  # ein anderes, sichtbares Konto kennt sie auch
    suche = ErsatzSuche()  # noqa: F811
    for name, profil in (("Rosa Winter", "rosa-winter-5"), HANNES[:2]):
        assert s.linkedin_kontakt(profil)["nachschlagen"]["gesperrt"] is True
        with pytest.raises(Fehler, match="^gesperrt$"):
            s.linkedin_nachschlagen(profil, name, "", suche)
    assert not suche.aufrufe


def test_person_vergessen_loescht_das_nachgeschlagene_am_profil(netz):
    s, _, _ = netz
    for profil, name in (HANNES[1::-1], PETRA[1::-1]):
        s.linkedin_nachschlagen(profil, name, "", ErsatzSuche())
    s.person_vergessen(s.linkedin_person_anlegen(HANNES[1])["person"])
    assert [z[0] for z in s.db.execute("SELECT profil FROM linkedin_nachschlagen")] == [PETRA[1]]


def test_waehrend_der_suche_vergessen_bleibt_vergessen(netz):
    s, _, _ = netz
    with pytest.raises(Fehler, match="^unbekannt$"):
        s.linkedin_nachschlagen(HANNES[1], HANNES[0], "", ErsatzSuche(
            waehrenddessen=lambda: s.person_vergessen(s.linkedin_person_anlegen(HANNES[1])["person"])))
    assert s.db.execute("SELECT COUNT(*) FROM linkedin_nachschlagen").fetchone()[0] == 0


async def test_schnittstelle_nachschlagen(netz, aiohttp_client):
    s, _, _ = netz
    suche = ErsatzSuche()  # noqa: F811
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s, internetsuche=suche))
    weg, gut = "/api/linkedin/nachschlagen", {"profil": HANNES[1], "name": HANNES[0], "firma": ""}
    assert (await client.post(weg, json=gut)).status == 401
    for falsch, status in (({**gut, "name": 7}, 400), ({**gut, "name": ""}, 400), ({"profil": HANNES[1]}, 400), ({**gut, "profil": 7}, 400),
                           ({**gut, "profil": "niemand-hier"}, 404)):
        assert (await client.post(weg, json=falsch, headers=MIT)).status == status
    assert not suche.aufrufe
    a = await client.post(weg, json=gut, headers=MIT)
    assert a.status == 200 and (await a.json())["kontakt"]["nachgeschlagen"]["stand"] == "ungeprueft"
    a = await client.post(weg + "/passt", json={"profil": HANNES[1]}, headers=MIT)
    assert (await a.json())["kontakt"]["nachgeschlagen"]["stand"] == "bestaetigt"
    a = await client.post(weg + "/falsch", json={"profil": HANNES[1]}, headers=MIT)
    assert (await a.json())["kontakt"]["nachgeschlagen"] is None and len(suche.aufrufe) == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_nachschlagen_auf_der_seite(dienst, netz, suche, browser):  # noqa: F811
    s_, _, _ = netz
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/" + HANNES[1]) as s:
        teil = s.locator('[data-abschnitt="wer"]')
        await teil.get_by_role("heading", name=t("web.person.wer.titel")).wait_for()
        text = await teil.inner_text()
        assert t("web.person.wer.leer") in text and t("web.person.wer.nur_name") in text and HANNES[0] in text
        assert await teil.get_by_role("link").count() == 0 and not suche.aufrufe  # der Weg zu LinkedIn steht schon oben
        await teil.get_by_role("button", name=t("web.person.wer.aendern")).click()
        await teil.get_by_label(t("web.person.wer.firma")).fill("Seidel Holzbau")
        await teil.get_by_role("button", name=t("web.person.wer.los")).click()
        await teil.locator(".wer-ergebnis").get_by_text(t("web.person.wer.ungeprueft")).wait_for()
        assert [a for a, _ in suche.aufrufe] == [(HANNES[0], "Seidel Holzbau")]
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse
        await teil.get_by_role("button", name=t("web.person.wer.passt")).click()
        await teil.get_by_text(t("web.person.wer.bestaetigt")).wait_for()
        await s.get_by_role("button", name="In Contacts aufnehmen").click()
        await s.wait_for_function("() => location.hash.startsWith('#/personen/')")
        await teil.locator(".wer-ergebnis").get_by_text(t("web.person.wer.bestaetigt")).wait_for()  # es geht mit
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.get_by_role("button", name="In Contacts aufnehmen").wait_for()
        await teil.get_by_role("button", name=t("web.person.wer.stimmt_nicht")).click()
        await teil.get_by_role("button", name=t("web.person.wer.los")).wait_for()
    assert stand(s_) is None


@pytest.mark.parametrize("browser", BROWSER)
async def test_gesperrter_kontakt_bietet_kein_nachschlagen(dienst, netz, browser):  # noqa: F811
    s_, _, _ = netz
    geheim = s_.konto_anlegen({"kanal": "linkedin", "kurzname": "li2", "bezeichnung": "LinkedIn 2", "nicht_fuer_claude": True})["id"]
    kontakte(s_, geheim, ("Rosa Winter", "rosa-winter-5", ""))
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/rosa-winter-5") as s:
        teil = s.locator('[data-abschnitt="wer"]')
        await teil.get_by_text(t("web.person.wer.gesperrt")).wait_for()
        assert await teil.get_by_role("button").count() == 0


# ---- Seite: suchen, öffnen, zurück ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_suchen_oeffnen_und_zurueck(dienst, netz, browser):  # noqa: F811
    anfragen = []
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await s.get_by_placeholder(t("web.suche.feld")).fill("Seidel")
        zeilen = s.locator('section[data-bereich="linkedin"] li')
        await zeilen.nth(1).wait_for()
        assert await s.locator(".summe").inner_text() == texte.text("de", "web.suche.zaehl.linkedin", n=2)
        assert (await zeilen.nth(0).inner_text()).split("\n") == ["Hannes Seidel", "Verbunden seit März 2019", "Noch keine Nachricht in deiner Inbox"]
        assert "Verbunden seit Juni 2023 · Anfrage kam von dir\n" in await zeilen.nth(1).inner_text()
        await zeilen.nth(0).locator("a").click()
        await s.get_by_role("heading", level=1, name="Hannes Seidel").wait_for()
        karte = s.locator(".karte.li-kontakt")
        assert "LinkedIn-Kontakt" in await karte.inner_text() and "Verbunden seit März 2019" in await karte.inner_text()
        link = karte.get_by_role("link")
        assert await link.get_attribute("href") == "https://www.linkedin.com/in/" + HANNES[1]
        assert await link.get_attribute("rel") == "noopener noreferrer" and await link.get_attribute("target") == "_blank"
        assert not [a for a in anfragen if "seidel" in a.lower()]  # kein Name in einer Adresse zum Dienst
        await s.locator("a.zurueck").click()
        await s.locator('section[data-bereich="linkedin"] li').first.wait_for()
        assert await s.get_by_placeholder(t("web.suche.feld")).input_value() == "Seidel"


@pytest.mark.parametrize("browser", BROWSER)
async def test_kontakt_mit_person_fuehrt_zur_person(dienst, netz, browser):  # noqa: F811
    s_, _, konto = netz
    li_chat(s_, konto, HANNES[1], HANNES[0])
    nr = person_von(s_, HANNES[1])["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/" + HANNES[1]) as s:
        await s.wait_for_function("(n) => location.hash === '#/personen/' + n", arg=nr)
        link = s.locator('[data-abschnitt="wer"] .wer-treffer').get_by_role("link", name=t("web.linkedin.ansehen"))
        assert await link.get_attribute("href") == "https://www.linkedin.com/in/" + HANNES[1]


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit(dienst, netz, browser):  # noqa: F811
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/suche") as s:
            await s.get_by_placeholder(t("web.suche.feld")).fill("Seidel")
            zeile = s.locator('section[data-bereich="linkedin"] li a').first
            await zeile.wait_for()
            for ansicht in ("suche", "kontakt"):
                if ansicht == "kontakt":
                    await zeile.click()
                    await s.locator(".karte.li-kontakt").wait_for()
                fehler = await s.evaluate("""() => {
                  const f = [], de = document.documentElement;
                  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
                  for (const e of document.querySelectorAll('main a, main button')) {
                    const r = e.getBoundingClientRect();
                    if (r.width && r.height < 44) f.push('zu niedrig: ' + e.textContent.trim() + ' ' + r.height);
                  }
                  return f;
                }""")
                assert not fehler, (ansicht, groesse, fehler)
                verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
                assert not verstoesse, (ansicht, farben, verstoesse)


@pytest.mark.parametrize("browser", BROWSER)
async def test_unbekannter_kontakt_zeigt_einen_fehler(dienst, netz, browser):  # noqa: F811
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/niemand-hier") as s:
        await s.get_by_role("alert").or_(s.locator(".fehler")).first.wait_for()
        assert await s.locator("a.zurueck").count() == 1


def test_grosse_kontaktliste_bleibt_schnell(netz):
    """3 000 Kontakte und Personen: Die Suche vergleicht nicht jeden mit jedem."""
    import time
    s, post, konto = netz
    kontakte(s, konto, *((f"Kai Nummer{i} Seidel", f"kai-{i}", "2020-01-01") for i in range(3000)))
    for i in range(300):
        mail(s, post, f"p{i}@seidel.example", f"Ute Zahl{i} Seidel")
    beginn = time.perf_counter()
    assert s.suche_alles("Seidel", anzahl=50)["linkedin"]["mehr"]
    assert time.perf_counter() - beginn < 2


@pytest.mark.parametrize("browser", BROWSER)
async def test_abgelehntes_rueckgaengig_nennt_den_grund(dienst, netz, browser):  # noqa: F811
    s_, _, _ = netz
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche/linkedin/" + HANNES[1]) as s:
        await s.get_by_role("button", name="In Contacts aufnehmen").click()
        knopf = s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig"))
        await knopf.wait_for()
        s_.person_aendern(person_von(s_, HANNES[1])["id"], {"notiz": "Vom Sommerfest"})
        await knopf.click()
        await s.locator(".handgriff-hinweis").get_by_text(t("fehler.aufnehmen_zurueck")).wait_for()
