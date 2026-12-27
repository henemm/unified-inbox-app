"""Der Eingang nach Dringlichkeit (Issue #293, Bauschritt 4 von #287, Entwurf A): `Speicher.bereiche` liefert `ordnung`,
jede Unterhaltung trägt ihre geltende Bewertung, „Stimmt nicht“ nimmt sie zurück, jede Nachricht trägt einen Regel-Auszug.
Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest

from inbox.regeln import Fehler
from test_dienst import MIT

GRUPPEN = ("meldung", "braucht_dich", "antworten", "zur_kenntnis", "sammel", "uebrige")


def _bewerten(speicher, unterhaltung, einschaetzung, wichtig=False, kurz="Kurzfassung von Claude, erfunden.", antwort=None):
    belege = [n["id"] for n in speicher.nachrichten(unterhaltung, anzahl=200)["nachrichten"]]
    angaben = {"kurzfassung": kurz, "einschaetzung": einschaetzung, "wichtig": wichtig, "grund": "erfundener Grund"}
    if antwort:
        angaben["antwort"] = antwort
    return speicher.bewertung_setzen(unterhaltung, angaben, belege)


def _ids(gruppe) -> set[int]:
    return {u["id"] for u in gruppe["unterhaltungen"]}


def _alle(o) -> list[int]:
    return [u["id"] for g in GRUPPEN for u in o[g]["unterhaltungen"]]


def _sichtbar(speicher, unterhaltungen) -> list[int]:
    """Nummern aus der Liste, die Claude sehen darf (nur sie lassen sich bewerten)."""
    ok = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    return [u["id"] for u in unterhaltungen if u["id"] in ok]


def _je_verlauf(speicher, nummern) -> list[int]:
    """Höchstens eine Unterhaltung je Verlauf (#381): Eine Bewertung gilt für den ganzen Verlauf und ersetzt die davor."""
    gesehen, ergebnis = set(), []
    for n in nummern:
        if min(speicher._verlauf_ids(n)) not in gesehen:
            gesehen.add(min(speicher._verlauf_ids(n)))
            ergebnis.append(n)
    return ergebnis


def _fremd(speicher) -> int:
    """Eine Unterhaltung mit einem unbekannten Absender (keine Person, nicht festgelegt), die Claude sehen darf."""
    konto = next(k["id"] for k in speicher.konten(fuer_claude=True) if k["kanal"] == "mail")
    roh = {"kennung": "<fremd.1@erfunden.example>", "unterhaltung": {"kennung": "faden:fremd", "titel": "Neuer Hörbuch-Katalog", "art": "direkt"},
           "zeit": "2027-01-12T09:00:00Z", "von": {"art": "mail", "wert": "katalog@hoerbuch-lindenau.example", "name": "Hörbuch Lindenau"},
           "an": [{"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}], "betreff": "Neuer Hörbuch-Katalog",
           "text": "Erfundener Text.", "original": "INBOX/fremd.1"}
    return speicher.rohnachricht_aufnehmen(konto, roh)["unterhaltung"]


@pytest.fixture
def b(monat):
    speicher, _ = monat
    return speicher, speicher.bereiche(anzahl=200)


def test_ordnung_ohne_bewertung_folgt_den_festen_regeln_und_verliert_nichts(b):
    speicher, alt = b
    o = alt["ordnung"]
    assert set(o) == set(GRUPPEN) | {"neueste"}
    assert _ids(o["braucht_dich"]) == _ids(alt["wartet"]) and _ids(o["uebrige"]) == _ids(alt["persoenlich_neu"])
    assert _ids(o["sammel"]) == _ids(alt["rundschreiben"]) | {u["id"] for u in alt["meldungen"]["nichts_zu_tun"]}
    assert _ids(o["meldung"]) == {u["id"] for u in alt["fehler"]}
    assert len(_alle(o)) == len(set(_alle(o)))  # jede Unterhaltung in genau einer Gruppe
    assert o["sammel"]["unbewertet"] == o["sammel"]["zahl"] and o["sammel"]["wichtig"] == 0 and o["sammel"]["beispiele"] == []
    assert all(u["bewertung"] is None for g in GRUPPEN for u in o[g]["unterhaltungen"])


def test_einschaetzung_von_claude_bestimmt_die_gruppe(b):
    speicher, alt = b
    ziele = {"wartet_auf_dich": "braucht_dich", "antwort_auf_dich": "antworten", "zur_kenntnis": "zur_kenntnis", "meldung_braucht_dich": "meldung"}
    frei = _je_verlauf(speicher, _sichtbar(speicher, alt["persoenlich_neu"]["unterhaltungen"] + alt["wartet"]["unterhaltungen"]))[:len(ziele)]
    assert len(frei) == len(ziele)
    for nummer, einschaetzung in zip(frei, ziele):
        _bewerten(speicher, nummer, einschaetzung, kurz=f"Satz zu {einschaetzung}")
    o = speicher.bereiche(anzahl=200)["ordnung"]
    for nummer, (einschaetzung, gruppe) in zip(frei, ziele.items()):
        assert nummer in _ids(o[gruppe]), einschaetzung
        zeile = next(u for u in o[gruppe]["unterhaltungen"] if u["id"] == nummer)
        assert zeile["bewertung"]["kurzfassung"] == f"Satz zu {einschaetzung}"
    assert len(_alle(o)) == len(set(_alle(o)))
    assert "Satz zu zur_kenntnis" in o["zur_kenntnis"]["beispiele"]
    fremd = _fremd(speicher)
    _bewerten(speicher, fremd, "meldung")
    assert fremd in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


def test_rundschreiben_nach_listen_kennzeichen_bleibt_in_der_sammelzeile_auch_wenn_claude_anderes_meint(b):
    speicher, alt = b
    nummer = _sichtbar(speicher, alt["rundschreiben"]["unterhaltungen"])[0]
    _bewerten(speicher, nummer, "wartet_auf_dich")
    assert nummer in _ids(speicher.bereiche(anzahl=200)["ordnung"]["sammel"])


def test_claude_kann_eine_regel_meldung_entwarnen_und_ein_rundschreiben_im_persoenlichen_erkennen(b):
    speicher, alt = b
    fehler, persoenlich = _fremd(speicher), _sichtbar(speicher, alt["persoenlich_neu"]["unterhaltungen"])[0]
    _bewerten(speicher, fehler, "meldung_braucht_dich", kurz="Alarm")
    assert fehler in _ids(speicher.bereiche(anzahl=200)["ordnung"]["meldung"])
    _bewerten(speicher, fehler, "meldung", kurz="Entwarnung kam")
    _bewerten(speicher, persoenlich, "zur_kenntnis", wichtig=True)
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert fehler in _ids(o["sammel"]) and fehler not in _ids(o["meldung"])
    assert persoenlich in _ids(o["zur_kenntnis"])


def test_eine_veraltete_bewertung_zeigt_die_regel_fassung(b):
    speicher, alt = b
    u = _sichtbar(speicher, alt["wartet"]["unterhaltungen"])[0]
    _bewerten(speicher, u, "zur_kenntnis")
    assert u in _ids(speicher.bereiche(anzahl=200)["ordnung"]["zur_kenntnis"])
    # Eine neuere Nachricht, die die Bewertung nicht kannte
    n = speicher.nachrichten(u, anzahl=1)["nachrichten"][0]
    with speicher._schreiben() as db:
        db.execute("INSERT INTO nachrichten (konto_id, unterhaltung_id, quelle_kennung, zeit, richtung, absender_id, text, aufgenommen) "
                   "SELECT konto_id, unterhaltung_id, 'neu-1', '2099-01-01T10:00:00Z', 'eingehend', absender_id, 'Neu.', aufgenommen FROM nachrichten WHERE id = ?",
                   (n["id"],))
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert u not in _ids(o["zur_kenntnis"]) and next(z for g in GRUPPEN for z in o[g]["unterhaltungen"] if z["id"] == u)["bewertung"] is None


def test_was_der_betreiber_persoenlich_gemacht_hat_ueberstimmt_claude_nicht(b):
    speicher, alt = b
    zeilen = alt["meldungen"]["nichts_zu_tun"]
    ok = set(_sichtbar(speicher, zeilen))
    kandidat = next(u for u in zeilen if u["id"] in ok and u["art"] != "gruppe")
    speicher.handgriff("doch_persoenlich", kandidat["id"])
    _bewerten(speicher, kandidat["id"], "rundschreiben", wichtig=True)
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert kandidat["id"] not in _ids(o["sammel"]) and kandidat["id"] in _alle_ids(o)
    assert o["sammel"]["wichtig"] == 0
    fremd = _fremd(speicher)
    _bewerten(speicher, fremd, "rundschreiben", wichtig=True)
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert fremd in _ids(o["uebrige"]) or fremd in _ids(o["sammel"])


def _alle_ids(o) -> set[int]:
    return {u["id"] for g in GRUPPEN for u in o[g]["unterhaltungen"]}


def _sichtbar_zeilen(speicher, unterhaltungen) -> list[dict]:
    ok = set(_sichtbar(speicher, unterhaltungen))
    return [u for u in unterhaltungen if u["id"] in ok]


def test_zeile_sagt_ob_claude_die_unterhaltung_sehen_darf(b):
    speicher, alt = b
    ok = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    zeilen = [u for g in GRUPPEN for u in alt["ordnung"][g]["unterhaltungen"]]
    assert any(u["id"] not in ok for u in zeilen) and all(u["claude_sieht"] == (u["id"] in ok) for u in zeilen)


def test_wichtige_stehen_in_ihrer_gruppe_zuerst(b):
    speicher, alt = b
    liste = _je_verlauf(speicher, _sichtbar(speicher, alt["persoenlich_neu"]["unterhaltungen"]))[:3]
    for nummer in liste:
        _bewerten(speicher, nummer, "zur_kenntnis", wichtig=nummer == liste[-1])
    zeilen = speicher.bereiche(anzahl=200)["ordnung"]["zur_kenntnis"]["unterhaltungen"]
    assert zeilen[0]["id"] == liste[-1]


def test_zahl_zaehlt_alle_die_liste_hoechstens_einen_abschnitt(b):
    speicher, alt = b
    o = speicher.bereiche(anzahl=1)["ordnung"]
    assert o["uebrige"]["zahl"] == alt["persoenlich_neu"]["zahl"] and len(o["uebrige"]["unterhaltungen"]) == 1
    assert len(o["meldung"]["unterhaltungen"]) == o["meldung"]["zahl"]  # Meldungen nie gekürzt


def test_stimmt_nicht_nimmt_die_bewertung_zurueck(b):
    speicher, alt = b
    u = _sichtbar(speicher, alt["wartet"]["unterhaltungen"])[0]
    bewertung = _bewerten(speicher, u, "zur_kenntnis")
    assert speicher.unterhaltung(u)["bewertung"]["id"] == bewertung["id"]
    assert speicher.bewertung_verwerfen(bewertung["id"]) == {"id": bewertung["id"]}
    assert speicher.unterhaltung(u)["bewertung"] is None and speicher.bewertung(u, fuer_claude=True) is None
    assert u in _ids(speicher.bereiche(anzahl=200)["ordnung"]["braucht_dich"])
    assert speicher.db.execute("SELECT stand FROM bewertungen WHERE id = ?", (bewertung["id"],)).fetchone()[0] == "verworfen"
    assert speicher.db.execute("SELECT art FROM verlauf WHERE gegenstand = 'bewertung' AND gegenstand_id = ? ORDER BY id DESC LIMIT 1",
                               (bewertung["id"],)).fetchone()[0] == "verworfen"
    with pytest.raises(Fehler) as f:
        speicher.bewertung_verwerfen(bewertung["id"])  # schon verworfen
    assert f.value.code == "unbekannt"


def test_nur_der_betreiber_verwirft_eine_bewertung(b):
    speicher, alt = b
    bewertung = _bewerten(speicher, _sichtbar(speicher, alt["wartet"]["unterhaltungen"])[0], "zur_kenntnis")
    with pytest.raises(Fehler):
        speicher.bewertung_verwerfen(bewertung["id"], wer="claude")
    for ungueltig in (0, -1, 99999, "x"):
        with pytest.raises(Fehler):
            speicher.bewertung_verwerfen(ungueltig)


def test_claude_sieht_keine_ordnung_und_keine_bewertung_in_zeilen(b):
    speicher, alt = b
    nummer = _sichtbar(speicher, alt["wartet"]["unterhaltungen"])[0]
    _bewerten(speicher, nummer, "zur_kenntnis")
    for u in speicher.bereiche(anzahl=200, fuer_claude=True)["ordnung"]["braucht_dich"]["unterhaltungen"]:
        assert "bewertung" not in u  # Claude liest seine Bewertung über bewertung_lesen


async def test_web_schnittstelle_verwirft_und_liefert_die_ordnung(aiohttp_client, monat):
    from inbox.dienst import app_bauen
    from inbox.einstellungen import Einstellungen
    from test_dienst import SCHLUESSEL
    speicher, _ = monat
    dienst = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))
    antwort = await dienst.get("/api/eingang/bereiche?anzahl=50", headers=MIT)
    assert antwort.status == 200 and set((await antwort.json())["ordnung"]) == set(GRUPPEN) | {"neueste"}
    nummer = (await antwort.json())["ordnung"]["braucht_dich"]["unterhaltungen"][0]["id"]
    bewertung = _bewerten(speicher, nummer, "zur_kenntnis")
    assert (await dienst.post(f"/api/bewertungen/{bewertung['id']}/verwerfen", headers=MIT)).status == 200
    assert (await dienst.post(f"/api/bewertungen/{bewertung['id']}/verwerfen", headers=MIT)).status == 404
    assert speicher.bewertung(nummer) is None


def test_jede_nachricht_traegt_einen_regel_auszug(b):
    speicher, alt = b
    u = _sichtbar(speicher, alt["wartet"]["unterhaltungen"])[0]
    for n in speicher.nachrichten(u, anzahl=50)["nachrichten"]:
        assert isinstance(n["auszug"], str) and len(n["auszug"]) <= 140


def test_neueste_zuerst_ist_eine_liste_streng_nach_zeit_mit_der_einordnung_als_marke(b):  # #357
    speicher, alt = b
    frei = _sichtbar(speicher, alt["persoenlich_neu"]["unterhaltungen"])
    _bewerten(speicher, frei[0], "zur_kenntnis", wichtig=True)
    _bewerten(speicher, frei[1], "wartet_auf_dich")
    fremd = _fremd(speicher)
    _bewerten(speicher, fremd, "rundschreiben")
    o = speicher.bereiche(anzahl=200)["ordnung"]
    n = o["neueste"]
    zeiten = [(u["letzte_zeit"], u["id"]) for u in n["unterhaltungen"]]
    assert zeiten == sorted(zeiten, reverse=True) and n["zahl"] == len(zeiten)
    assert {u["id"] for u in n["unterhaltungen"]} == _alle_ids(o) - _ids(o["sammel"])  # nichts fehlt außer der Sammelzeile (#448)
    marke = {u["id"]: (u["einordnung"], u["wichtig_claude"]) for u in n["unterhaltungen"]}
    assert marke[frei[0]] == ("zur_kenntnis", True) and marke[frei[1]] == ("braucht_dich", False)
    assert fremd not in marke and fremd in _ids(o["sammel"])  # Rundschreiben nach Claude: in der Sammelzeile (#448)
    entwarnt = _sichtbar(speicher, alt["persoenlich_neu"]["unterhaltungen"])[2]
    _bewerten(speicher, entwarnt, "meldung")
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert entwarnt in _ids(o["sammel"]) and entwarnt not in {u["id"] for u in o["neueste"]["unterhaltungen"]}
    assert all("einordnung" not in u for u in speicher.bereiche(anzahl=200, fuer_claude=True)["ordnung"]["neueste"]["unterhaltungen"])


def test_meldungen_werden_wie_die_anderen_gruppen_gekuerzt(b):  # #357
    speicher, _ = b
    o = speicher.bereiche(anzahl=1)["ordnung"]
    assert all(len(g["unterhaltungen"]) <= 1 for g in o.values())


def test_werbung_nach_claude_steht_in_der_sammelzeile_mit_marke_und_doch_persoenlich_holt_sie_zurueck(b):  # #448 (ersetzt #357)
    speicher, _ = b
    u = {"id": _fremd(speicher)}  # eine direkte Mail eines Anbieters
    _bewerten(speicher, u["id"], "rundschreiben")
    o = speicher.bereiche(anzahl=200)["ordnung"]
    zeile = next(z for z in o["sammel"]["unterhaltungen"] if z["id"] == u["id"])
    assert zeile["werbung_claude"] is True
    assert u["id"] not in {z["id"] for z in o["neueste"]["unterhaltungen"]}  # die Sammelzeile steht unten, nicht in der Liste
    speicher.handgriff("doch_persoenlich", u["id"])
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert u["id"] not in _ids(o["sammel"]) and u["id"] in {z["id"] for z in o["neueste"]["unterhaltungen"]}
