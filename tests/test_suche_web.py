"""Suche für die Web-App (Paket 4d-2, Issue #39): POST, Herkunftsschutz, Hervorhebung, keine Suchwörter im Protokoll. Alle Daten erfunden."""
import logging

from inbox.dienst import ANMELDUNG
from passkey import Passkey
from test_personen_web import ADRESSE, dienst, schreiben  # noqa: F401 – dienst ist eine Fixture


async def test_post_findet_wie_get_und_markiert(dienst):
    client, speicher, _, _ = dienst
    erwartet = speicher.suche("angebot", anzahl=200)
    antwort = await schreiben(client, "/api/suche", {"q": "angebot", "anzahl": 200})
    assert [t["nachricht"] for t in antwort["treffer"]] == [t["nachricht"] for t in erwartet["treffer"]] and antwort["treffer"]
    assert all("\x02" in t["auszug"] and "\x03" in t["auszug"] for t in antwort["treffer"])
    # Ohne den Wunsch bleibt der Auszug unverändert (Konnektor, GET).
    assert not any("\x02" in t["auszug"] for t in erwartet["treffer"])


async def test_post_abschnitte(dienst):
    client, _, _, _ = dienst
    erste = await schreiben(client, "/api/suche", {"q": "lindenhof", "anzahl": 4})
    assert len(erste["treffer"]) == 4 and erste["weiter"]
    zweite = await schreiben(client, "/api/suche", {"q": "lindenhof", "anzahl": 200, "vor": erste["weiter"]})
    assert {t["nachricht"] for t in erste["treffer"]}.isdisjoint(t["nachricht"] for t in zweite["treffer"])


async def test_post_prueft_eingaben_und_herkunft(dienst):
    client, _, _, _ = dienst
    await schreiben(client, "/api/suche", {"q": ""}, 400)
    await schreiben(client, "/api/suche", {"q": "a", "x": 1}, 400)
    await schreiben(client, "/api/suche", [], 400)

async def test_post_mit_sitzung_nur_von_der_eigenen_seite(dienst):
    client, _, _, app = dienst
    anmeldung = app[ANMELDUNG]
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Telefon Dachs")["aufgabe"]
    sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=ADRESSE, rp_id=anmeldung.rp_id))
    for koepfe in ({}, {"Origin": "https://boese.example"}, {"Origin": "null"}):
        antwort = await client.post("/api/suche", json={"q": "angebot"}, headers=koepfe, cookies={"__Host-sitzung": sitzung})
        assert antwort.status == 401
    antwort = await client.post("/api/suche", json={"q": "angebot"}, headers={"Origin": ADRESSE}, cookies={"__Host-sitzung": sitzung})
    assert antwort.status == 200 and (await antwort.json())["treffer"]


async def test_suchwort_nicht_im_protokoll(dienst, caplog):
    client, _, _, _ = dienst
    caplog.set_level(logging.DEBUG)
    await schreiben(client, "/api/suche", {"q": "geheimwort-4711"})
    await schreiben(client, "/api/suche", {"q": "geheimwort-4711", "x": 1}, 400)
    assert "geheimwort" not in caplog.text


async def test_markierzeichen_im_text_werden_entfernt(dienst):
    """Stehen U+0002 oder U+0003 schon im Nachrichtentext, dürfen sie keine Fundstelle vortäuschen."""
    client, speicher, nummern, _ = dienst
    konto = nummern["konten"]["whatsapp"]
    speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "falle:1", "unterhaltung": {"kennung": "falle", "titel": "", "art": "direkt",
                                              "beteiligte": [{"art": "telefon", "wert": "+491713920017", "name": "Ida Sommer"}]},
        "zeit": "2026-12-01T10:00:00+00:00", "richtung": "eingehend", "von": {"art": "telefon", "wert": "+491713920017", "name": "Ida Sommer"},
        "an": [], "text": "Falle \x02vorgetäuscht\x03 und \x03 verirrt, echtes Zielwort hier"})
    antwort = await schreiben(client, "/api/suche", {"q": "zielwort"})
    auszug = antwort["treffer"][0]["auszug"]
    assert auszug.count("\x02") == 1 and auszug.count("\x03") == 1
    assert auszug[auszug.index("\x02") + 1:auszug.index("\x03")].lower() == "zielwort"
