"""Seiten Vorgänge und Akten, Schritt 7a (Issue #332, Teil von #296, Epic #287): lesende Zusammenstellung im Speicher und Web-Schnittstelle
für den Betreiber. Alle Daten sind erfunden (tests/beispiel.py).

Der Betreiber sieht alles, auch was „Nicht für Claude“ ist; Claude erreicht diese Zusammenstellung nie (kein Konnektor-Werkzeug,
dieselben Speicher-Methoden für Claude bleiben gefiltert). Nichts Schreibendes.
"""
import pytest

from inbox import konnektor
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import MIT, SCHLUESSEL
from test_wissen_extrakte import _sichtbar

JETZT = "2027-01-10T12:00:00Z"


def _faden(speicher):
    """Eine für Claude sichtbare Unterhaltung mit mindestens zwei Nachrichten: (Unterhaltung, Nachrichten)."""
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        n = [m["id"] for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]]
        if len(n) >= 2:
            return u["id"], n
    raise AssertionError("keine passende Unterhaltung")


def _bewerten(speicher, u, n, einschaetzung="wartet_auf_dich", frist=None, am_zug=None):
    kern = [{"art": "frist", "text": "Bis zum Stichtag", "datum": frist}] if frist else []
    angaben = {"kurzfassung": "Kurz.", "einschaetzung": einschaetzung, "wichtig": False, "grund": "Grund", "kernpunkte": kern}
    if am_zug:
        angaben["antwort"] = {"beantwortet": "teilweise", "reaktion": "rueckfrage", "am_zug": am_zug, "naechster_schritt": "Weiter."}
    return speicher.bewertung_setzen(u, angaben, n[:1])


def _aufbau(speicher):
    """Ein Vorgang mit zwei Extrakten in einer Unterhaltung, eine Person darin."""
    u, n = _faden(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    p = speicher.personen(fuer_claude=True)[0]["id"]
    speicher.extrakt_setzen(n[0], "Der Umzug ist für März geplant.", person=p, vorgang=v["id"])
    speicher.extrakt_setzen(n[1], "Angebot fehlt noch.", vorgang=v["id"])
    return u, n, v["id"], p


# ---- Liste ----------------------------------------------------------------------------------------------------------

def test_ohne_vorgaenge_ist_die_liste_leer(monat):
    speicher, _ = monat
    assert speicher.vorgaenge_seite(jetzt=JETZT) == []


def test_liste_nennt_am_zug_frist_neu_und_letzte_aenderung(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    _bewerten(speicher, u, n, frist="2027-01-19")
    zeile = speicher.vorgaenge_seite(jetzt=JETZT)[0]
    assert (zeile["id"], zeile["name"], zeile["stand"]) == (v, "Büroumzug", "offen")
    assert zeile["am_zug"] == {"du": 1, "andere": 0}
    assert zeile["naechste_frist"] == {"datum": "2027-01-19", "text": "Bis zum Stichtag", "unterhaltung": u}
    assert zeile["nachrichten"] == 2 and zeile["unterhaltungen"] == 1 and zeile["angelegt"] and zeile["fuer_claude"] is True
    zeiten = [m["zeit"] for m in speicher.nachrichten(u, anzahl=200)["nachrichten"] if m["id"] in n[:2]]
    assert zeile["letzte_aenderung"] >= max(zeiten)


def test_abgelaufene_frist_zaehlt_nicht_und_die_naechste_gewinnt(monat):
    speicher, _ = monat
    u, n, _, _ = _aufbau(speicher)
    speicher.bewertung_setzen(u, {"kurzfassung": "Kurz.", "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "g", "kernpunkte": [
        {"art": "frist", "text": "alt", "datum": "2027-01-02"}, {"art": "frist", "text": "spaet", "datum": "2027-02-01"},
        {"art": "frist", "text": "bald", "datum": "2027-01-12"}]}, n[:1])
    assert speicher.vorgaenge_seite(jetzt=JETZT)[0]["naechste_frist"]["text"] == "bald"


def test_am_zug_folgt_der_antwortbewertung_sonst_der_einschaetzung(monat):
    speicher, _ = monat
    u, n, _, _ = _aufbau(speicher)
    _bewerten(speicher, u, n, einschaetzung="wartet_auf_dich", am_zug="andere")
    assert speicher.vorgaenge_seite(jetzt=JETZT)[0]["am_zug"] == {"du": 0, "andere": 1}
    _bewerten(speicher, u, n, einschaetzung="zur_kenntnis")
    assert speicher.vorgaenge_seite(jetzt=JETZT)[0]["am_zug"] == {"du": 0, "andere": 0}


def test_am_zug_nach_derselben_regel_wie_die_marke(monat):
    """#754: „Antwort auf deine Nachricht“ ohne „du bist am Zug“ braucht dich nicht, in der Liste wie in der Inbox."""
    speicher, _ = monat
    u, n, _, _ = _aufbau(speicher)
    _bewerten(speicher, u, n, einschaetzung="antwort_auf_dich")
    assert speicher.vorgaenge_seite(jetzt=JETZT)[0]["am_zug"] == {"du": 0, "andere": 0}


def test_neu_zaehlt_eingehende_nachrichten_der_letzten_sieben_tage(monat):
    speicher, _ = monat
    u, n, _, _ = _aufbau(speicher)
    eingehend = sum(1 for m in speicher.nachrichten(u, anzahl=200)["nachrichten"] if m["id"] in n[:2] and m["richtung"] == "eingehend")
    zeit = max(m["zeit"] for m in speicher.nachrichten(u, anzahl=200)["nachrichten"] if m["id"] in n[:2])
    assert speicher.vorgaenge_seite(jetzt=zeit)[0]["neu"] == eingehend
    assert speicher.vorgaenge_seite(jetzt="2099-01-01T00:00:00Z")[0]["neu"] == 0


def test_erledigter_vorgang_hat_keinen_am_zug_und_keine_frist(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    _bewerten(speicher, u, n, frist="2027-01-19")
    speicher.db.execute("UPDATE vorgaenge SET stand = 'erledigt' WHERE id = ?", (v,))
    zeile = speicher.vorgaenge_seite(jetzt=JETZT)[0]
    assert zeile["stand"] == "erledigt" and zeile["am_zug"] == {"du": 0, "andere": 0} and zeile["naechste_frist"] is None


def test_liste_ordnet_nach_am_zug_dann_frist_dann_aenderung():
    from inbox.speicher import Speicher

    def zeile(nr, du, frist, aenderung):
        return {"id": nr, "am_zug": {"du": du, "andere": 0}, "naechste_frist": frist and {"datum": frist}, "letzte_aenderung": aenderung}
    liste = [zeile(1, 0, "2027-01-11", "2027-01-09"), zeile(2, 1, None, "2027-01-01"), zeile(3, 1, "2027-01-20", "2027-01-02"),
             zeile(4, 1, "2027-01-15", "2027-01-03"), zeile(5, 0, None, "2027-01-08"), zeile(6, 1, None, "2027-01-05")]
    assert [z["id"] for z in Speicher._liste_ordnen(liste)] == [4, 3, 6, 2, 1, 5]


def test_veraltete_bewertung_zaehlt_nicht(monat):
    speicher, _ = monat
    u, n, _, _ = _aufbau(speicher)
    _bewerten(speicher, u, n, frist="2027-01-19")
    assert speicher.vorgaenge_seite(jetzt=JETZT)[0]["am_zug"]["du"] == 1
    speicher.db.execute("UPDATE bewertungen SET bis_nachricht = 0")  # danach kam eine Nachricht
    zeile = speicher.vorgaenge_seite(jetzt=JETZT)[0]
    # Ohne geltende Bewertung entscheidet die feste Regel (#754): Der Faden wartet auf dich; die Frist zählt nicht mehr.
    assert zeile["am_zug"] == {"du": 1, "andere": 0} and zeile["naechste_frist"] is None


def test_am_zug_und_frist_ueber_mehrere_unterhaltungen_und_ueber_belege(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    _bewerten(speicher, u, n, frist="2027-01-19")
    zweite = next(x["id"] for x in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"] if x["id"] != u)
    n2 = [m["id"] for m in speicher.nachrichten(zweite, anzahl=200, fuer_claude=True)["nachrichten"]]
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v, n2[0]))  # nur als Beleg, ohne Extrakt
    _bewerten(speicher, zweite, n2, frist="2027-01-14")
    _bewerten(speicher, u, n, frist="2027-01-19")  # die Nachrichten der zweiten Unterhaltung im Vorgang haben die erste Bewertung überholt (#417)
    zeile = speicher.vorgaenge_seite(jetzt=JETZT)[0]
    assert zeile["am_zug"]["du"] == 2 and zeile["naechste_frist"]["datum"] == "2027-01-14"


# ---- Ein Vorgang ----------------------------------------------------------------------------------------------------

def test_vorgang_mit_akte_fassungen_und_zeitleiste(monat):
    speicher, _ = monat
    u, n, v, p = _aufbau(speicher)
    speicher.akte_schreiben("vorgang", v, "Erste Fassung.", n[:1])
    speicher.akte_schreiben("vorgang", v, "Zweite Fassung.", n[:2])
    s = speicher.vorgang_seite(v, jetzt=JETZT)
    assert (s["id"], s["name"], s["stand"], s["fuer_claude"]) == (v, "Büroumzug", "offen", True)
    assert s["akte"]["text"] == "Zweite Fassung." and s["akte"]["fassung"] == 2
    assert [(f["fassung"], f["text"]) for f in s["akte"]["fassungen"]] == [(1, "Erste Fassung.")]
    texte = [z["text"] for z in s["zeitleiste"]]
    assert sorted(texte) == ["Angebot fehlt noch.", "Der Umzug ist für März geplant."]
    assert [z["zeit"] for z in s["zeitleiste"]] == sorted((z["zeit"] for z in s["zeitleiste"]), reverse=True)  # neueste zuerst
    erste = s["zeitleiste"][0]
    assert {"nachricht", "unterhaltung", "zeit", "richtung", "automatisch", "kanal", "konto", "von"} <= set(erste)
    assert [b["id"] for b in s["beteiligte"]] == [p]


def test_vorgang_ohne_akte_und_ohne_extrakte(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    v = speicher.vorgang_anlegen("Leer", n[:2])["id"]
    s = speicher.vorgang_seite(v, jetzt=JETZT)
    assert s["akte"] is None and s["zeitleiste"] == [] and s["beteiligte"] == []


def test_ersetzter_extrakt_steht_nicht_in_der_zeitleiste(monat):
    speicher, _ = monat
    _, n, v, _ = _aufbau(speicher)
    speicher.extrakt_setzen(n[0], "Neuer Wortlaut.", vorgang=v)
    assert "Neuer Wortlaut." in [z["text"] for z in speicher.vorgang_seite(v, jetzt=JETZT)["zeitleiste"]]
    assert "Der Umzug ist für März geplant." not in [z["text"] for z in speicher.vorgang_seite(v, jetzt=JETZT)["zeitleiste"]]


def test_unbekannter_vorgang(monat):
    speicher, _ = monat
    for nummer in (9999, 0, "x", None):
        with pytest.raises(Fehler) as f:
            speicher.vorgang_seite(nummer)
        assert f.value.code == "unbekannt"


# ---- Nicht für Claude -----------------------------------------------------------------------------------------------

def test_ausgenommenes_bleibt_fuer_den_betreiber_sichtbar_aber_nie_fuer_claude(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    speicher.akte_schreiben("vorgang", v, "Stand.", n[:1])
    konto = speicher.unterhaltung(u)["konto"]["id"]
    speicher.konto_nicht_fuer_claude(konto, True)
    zeile = [z for z in speicher.vorgaenge_seite(jetzt=JETZT) if z["id"] == v][0]
    assert zeile["fuer_claude"] is False
    s = speicher.vorgang_seite(v, jetzt=JETZT)
    assert s["fuer_claude"] is False and s["akte"]["text"] == "Stand." and len(s["zeitleiste"]) == 2
    # die Wege für Claude bleiben zu
    assert speicher.vorgaenge(fuer_claude=True) == []
    with pytest.raises(Fehler):
        speicher.vorgang(v, fuer_claude=True)
    assert speicher.akten(fuer_claude=True) == []


def test_die_seiten_sind_kein_werkzeug_des_konnektors():
    quelle = open(konnektor.__file__, encoding="utf-8").read()
    assert "vorgaenge_seite" not in quelle and "vorgang_seite" not in quelle and "person_akte_seite" not in quelle


# ---- Akte der Person ------------------------------------------------------------------------------------------------

def test_person_akte_mit_vorgaengen(monat):
    speicher, _ = monat
    u, n, v, p = _aufbau(speicher)
    speicher.akte_schreiben("person", p, "Sie meldet sich oft.", n[:1])
    a = speicher.person_akte_seite(p, jetzt=JETZT)
    assert a["person"]["id"] == p and a["akte"]["text"] == "Sie meldet sich oft." and a["akte"]["fassungen"] == []
    assert [z["id"] for z in a["vorgaenge"]] == [v]
    assert [z["text"] for z in a["auszuege"]] == ["Der Umzug ist für März geplant."]


def test_person_ohne_akte(monat):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    a = speicher.person_akte_seite(p, jetzt=JETZT)
    assert a["akte"] is None and a["vorgaenge"] == [] and a["auszuege"] == []


def test_zusammengefuehrte_person_zeigt_auszuege_beider(monat):
    speicher, _ = monat
    _, n, v, p = _aufbau(speicher)
    anderer = [x["id"] for x in speicher.personen(fuer_claude=True) if x["id"] != p][0]
    speicher.extrakt_setzen(n[1], "Angebot fehlt noch.", person=anderer, vorgang=v)
    speicher.personen_zusammenfuehren(p, anderer)
    a = speicher.person_akte_seite(p, jetzt=JETZT)
    assert sorted(z["text"] for z in a["auszuege"]) == ["Angebot fehlt noch.", "Der Umzug ist für März geplant."]
    with pytest.raises(Fehler) as f:
        speicher.person_akte_seite(anderer)  # aufgegangen: gibt es nicht mehr
    assert f.value.code == "unbekannt"
    with pytest.raises(Fehler):
        speicher.person_akte_seite(9999)


# ---- Web ------------------------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher)
    return await aiohttp_client(app), speicher


async def lesen(client, pfad, status=200):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_web_liste_vorgang_und_akte(dienst):
    client, speicher = dienst
    u, n, v, p = _aufbau(speicher)
    speicher.akte_schreiben("vorgang", v, "Stand.", n[:1])
    speicher.akte_schreiben("person", p, "Person.", n[:1])
    liste = (await lesen(client, "/api/vorgaenge"))["vorgaenge"]
    assert [z["name"] for z in liste] == ["Büroumzug"]
    seite = (await lesen(client, f"/api/vorgaenge/{v}"))["vorgang"]
    assert seite["akte"]["text"] == "Stand." and len(seite["zeitleiste"]) == 2
    akte = await lesen(client, f"/api/personen/{p}/akte")
    assert akte["akte"]["text"] == "Person." and [z["id"] for z in akte["vorgaenge"]] == [v]


async def test_web_fehler_und_anmeldung(dienst):
    client, _ = dienst
    await lesen(client, "/api/vorgaenge/9999", 404)
    await lesen(client, "/api/personen/9999/akte", 404)
    await lesen(client, "/api/vorgaenge?x=1", 400)
    for pfad in ("/api/vorgaenge", "/api/vorgaenge/1", "/api/personen/1/akte"):
        assert (await client.get(pfad)).status == 401


async def test_web_schreibt_nichts(dienst):
    client, speicher = dienst
    _, _, v, p = _aufbau(speicher)
    vorher = speicher.db.execute("SELECT COUNT(*) FROM verlauf").fetchone()[0]
    for pfad in ("/api/vorgaenge", f"/api/vorgaenge/{v}", f"/api/personen/{p}/akte"):
        assert (await client.post(pfad, json={}, headers=MIT)).status in (404, 405)
        assert (await client.delete(pfad, headers=MIT)).status in (404, 405)
    await lesen(client, "/api/vorgaenge")
    assert speicher.db.execute("SELECT COUNT(*) FROM verlauf").fetchone()[0] == vorher


# ---- Lesemarke (#333): „neu“ zählt ab dem letzten Öffnen -----------------------------------------------------------

def _eingehend(speicher, u, n):
    msgs = [m for m in speicher.nachrichten(u, anzahl=200)["nachrichten"] if m["id"] in n[:2] and m["richtung"] == "eingehend"]
    return len(msgs), max(m["zeit"] for m in msgs)


def test_oeffnen_setzt_die_lesemarke_und_neu_zaehlt_danach(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    anzahl, zeit = _eingehend(speicher, u, n)
    assert anzahl and speicher.vorgaenge_seite(jetzt=zeit)[0]["neu"] == anzahl  # vor dem ersten Öffnen: die letzten 7 Tage
    speicher.vorgang_geoeffnet(v, jetzt=zeit)
    assert speicher.vorgaenge_seite(jetzt=zeit)[0]["neu"] == 0
    assert speicher.vorgang_seite(v, jetzt=zeit)["neu"] == 0


def test_neu_zaehlt_nach_der_marke_auch_jenseits_von_sieben_tagen(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    anzahl, _ = _eingehend(speicher, u, n)
    speicher.vorgang_geoeffnet(v, jetzt="2000-01-01T00:00:00Z")
    assert speicher.vorgaenge_seite(jetzt="2099-01-01T00:00:00Z")[0]["neu"] == anzahl


def test_oeffnen_aendert_nichts_an_den_quellen_und_kennt_nur_vorhandene(monat):
    speicher, _ = monat
    _, _, v, _ = _aufbau(speicher)
    vorher = [tuple(z) for z in speicher.db.execute("SELECT * FROM nachrichten ORDER BY id")]
    speicher.vorgang_geoeffnet(v)
    assert [tuple(z) for z in speicher.db.execute("SELECT * FROM nachrichten ORDER BY id")] == vorher
    with pytest.raises(Fehler) as f:
        speicher.vorgang_geoeffnet(9999)
    assert f.value.code == "unbekannt"


async def test_web_oeffnen_setzt_die_marke(dienst):
    client, speicher = dienst
    u, n, v, _ = _aufbau(speicher)
    assert (await lesen(client, "/api/vorgaenge"))["vorgaenge"][0]["neu"] >= 0
    antwort = await client.post(f"/api/vorgaenge/{v}/geoeffnet", json={}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["vorgang"]["id"] == v
    assert (await lesen(client, "/api/vorgaenge"))["vorgaenge"][0]["neu"] == 0
    assert (await client.post("/api/vorgaenge/9999/geoeffnet", json={}, headers=MIT)).status == 404
    assert (await client.post(f"/api/vorgaenge/{v}/geoeffnet", json={})).status == 401

def test_person_akte_nennt_zu_jedem_beleg_die_unterhaltung(monat):  # #334: Verweise der Akte auf der Personenseite
    speicher, _ = monat
    u, n, _, p = _aufbau(speicher)
    speicher.akte_schreiben("person", p, "Sie meldet sich oft.", n[:2])
    verweise = speicher.person_akte_seite(p, jetzt=JETZT)["akte"]["beleg_verweise"]
    assert [v["nachricht"] for v in verweise] == sorted(n[:2]) and {v["unterhaltung"] for v in verweise} == {u}
    assert all(v["zeit"] for v in verweise)


# ---- Entwurf am Vorgang (#420) ---------------------------------------------------------------------------------------

def test_vorgang_nennt_den_offenen_entwurf_seiner_nachrichten(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    assert speicher.vorgang_seite(v, JETZT)["entwurf"] is None
    e = speicher.entwurf_anlegen(n[1], "Guten Tag, anbei der Grundriss.", "ich")
    assert speicher.vorgang_seite(v, JETZT)["entwurf"] == {"id": e["id"], "unterhaltung": u, "nachricht": n[1]}
    speicher.entwurf_verwerfen(e["id"], "ich")
    assert speicher.vorgang_seite(v, JETZT)["entwurf"] is None
