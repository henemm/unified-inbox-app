"""Der Eingang nach Dringlichkeit (Issue #293, Bauschritt 4 von #287, Entwurf A): `Speicher.bereiche` liefert `ordnung`,
jede Unterhaltung trägt ihre geltende Bewertung, „Stimmt nicht“ nimmt sie zurück, jede Nachricht trägt einen Regel-Auszug.
Alle Daten sind erfunden (tests/beispiel.py)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from inbox import vorrat
from inbox.regeln import Fehler
from test_dienst import MIT

GRUPPEN = ("braucht_dich", "antworten", "zur_kenntnis", "uebrige")  # #716: keine Meldungen, keine Sammelzeile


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


def test_ordnung_zeigt_nur_persoenliches_und_nichts_persoenliches_fehlt(b):  # #716
    speicher, alt = b
    o = alt["ordnung"]
    assert set(o) == set(GRUPPEN) | {"neueste"}
    assert _ids(o["braucht_dich"]) == _ids(alt["wartet"]) and _ids(o["uebrige"]) >= _ids(alt["persoenlich_neu"])
    automatisch = _ids(alt["rundschreiben"]) | {u["id"] for u in alt["meldungen"]["nichts_zu_tun"]} | {u["id"] for u in alt["fehler"]}
    assert automatisch - _alle_ids(o)  # Meldungen und Rundschreiben stehen nicht in der Inbox
    assert automatisch & _alle_ids(o) <= speicher._inbox_geschuetzt()  # nur, was geschützt ist
    assert len(_alle(o)) == len(set(_alle(o)))  # jede Unterhaltung in genau einer Gruppe
    assert o["neueste"]["zahl"] == len(_alle_ids(o))
    assert all(u["bewertung"] is None for g in GRUPPEN for u in o[g]["unterhaltungen"])


def test_einschaetzung_von_claude_bestimmt_die_gruppe(b):
    speicher, alt = b
    ziele = {"wartet_auf_dich": "braucht_dich", "antwort_auf_dich": "antworten", "zur_kenntnis": "zur_kenntnis"}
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


def test_rundschreiben_nach_listen_kennzeichen_bleibt_draussen_auch_wenn_claude_anderes_meint(b):
    speicher, alt = b
    nummer = next(n for n in _sichtbar(speicher, alt["rundschreiben"]["unterhaltungen"]) if n not in speicher._inbox_geschuetzt())
    _bewerten(speicher, nummer, "wartet_auf_dich")
    assert nummer not in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


@pytest.mark.parametrize("einschaetzung", ["rundschreiben", "meldung", "meldung_braucht_dich"])
def test_was_claude_als_automatisch_einstuft_steht_nicht_in_der_inbox(b, einschaetzung):  # #716
    speicher, alt = b
    fremd = _fremd(speicher)
    jetzt = "2027-01-13T00:00:00Z"  # damit die Nachricht ungesehen ist und in der Zahl an „Inbox“ zählt
    vorher = speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"]["neueste"]
    assert fremd in {u["id"] for u in vorher["unterhaltungen"]}
    _bewerten(speicher, fremd, einschaetzung, wichtig=True)
    o = speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"]
    assert fremd not in _alle_ids(o) and fremd not in {u["id"] for u in o["neueste"]["unterhaltungen"]}
    assert o["neueste"]["zahl"] == vorher["zahl"] - 1 and o["neueste"]["neu_zahl"] == vorher["neu_zahl"] - 1
    assert speicher.unterhaltung(fremd)["id"] == fremd  # nichts gelöscht: Suche und Absender öffnen sie weiter


def test_stimmt_nicht_holt_eine_als_meldung_eingestufte_zurueck(b):  # #716
    speicher, _ = b
    fremd = _fremd(speicher)
    bewertung = _bewerten(speicher, fremd, "meldung")
    speicher.bewertung_verwerfen(bewertung["id"])
    assert fremd in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


def test_zur_kenntnis_bleibt_in_der_inbox(b):  # #716
    speicher, _ = b
    fremd = _fremd(speicher)
    _bewerten(speicher, fremd, "zur_kenntnis")
    assert fremd in _ids(speicher.bereiche(anzahl=200)["ordnung"]["zur_kenntnis"])


def _mit_antwort(speicher) -> int:
    """Die fremde Unterhaltung, in der der Betreiber selbst geschrieben hat."""
    nummer = _fremd(speicher)
    with speicher._schreiben() as db:
        db.execute("INSERT INTO nachrichten (konto_id, unterhaltung_id, quelle_kennung, zeit, richtung, absender_id, text, aufgenommen) "
                   "SELECT konto_id, unterhaltung_id, 'antwort-1', '2027-01-12T08:00:00Z', 'ausgehend', absender_id, 'Gern.', aufgenommen"
                   " FROM nachrichten WHERE unterhaltung_id = ?", (nummer,))
    return nummer


def _mit_kontakt(speicher) -> int:
    """Die fremde Unterhaltung, deren Absender ein vom Betreiber bestätigter Kontakt ist."""
    nummer = _fremd(speicher)
    person = speicher.db.execute("SELECT id FROM personen WHERE aufgegangen_in IS NULL LIMIT 1").fetchone()[0]
    with speicher._schreiben() as db:
        db.execute("UPDATE kennungen SET person_id = ?, stand = 'bestaetigt' WHERE wert = 'katalog@hoerbuch-lindenau.example'", (person,))
    return nummer


@pytest.mark.parametrize("geschuetzt", [_mit_antwort, _mit_kontakt])
def test_eigene_antwort_und_bestaetigter_kontakt_gehen_claude_vor(b, geschuetzt):  # #716, Schutz wie beim Eingang (#704)
    speicher, _ = b
    nummer = geschuetzt(speicher)
    _bewerten(speicher, nummer, "meldung")
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert nummer in _alle_ids(o)
    speicher.handgriff("nicht_persoenlich", nummer)  # die eigene Wahl geht dem Schutz vor
    assert nummer not in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


@pytest.mark.parametrize("handgriff", ["wichtig", "doch_persoenlich"])
def test_eigene_handgriffe_gehen_claude_vor(b, handgriff):  # #716
    speicher, _ = b
    fremd = _fremd(speicher)
    speicher.handgriff(handgriff, fremd)
    _bewerten(speicher, fremd, "rundschreiben")
    assert fremd in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


def test_wieder_da_bleibt_sichtbar_auch_wenn_claude_es_als_meldung_sieht(b):  # #716: nichts verschwindet still
    speicher, _ = b
    fremd = _fremd(speicher)
    bald = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    speicher.handgriff("spaeter", fremd, bis=bald)
    with speicher._schreiben() as db:
        db.execute("UPDATE handgriffe SET bis = '2026-01-01T08:00:00Z' WHERE unterhaltung_id = ? AND art = 'spaeter'", (fremd,))
    _bewerten(speicher, fremd, "meldung")
    assert fremd in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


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
    assert kandidat["id"] in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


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
    assert {u["id"] for u in n["unterhaltungen"]} == _alle_ids(o)  # nichts Persönliches fehlt
    marke = {u["id"]: (u["einordnung"], u["wichtig_claude"]) for u in n["unterhaltungen"]}
    assert marke[frei[0]] == ("zur_kenntnis", True) and marke[frei[1]] == ("braucht_dich", False)
    assert fremd not in marke  # Rundschreiben nach Claude: nicht in der Inbox (#716)
    benutzt = {min(speicher._verlauf_ids(n)) for n in (frei[0], frei[1], fremd)}
    entwarnt = next(n for n in _sichtbar(speicher, [u for u in o["neueste"]["unterhaltungen"] if u["konto"]["kanal"] != "linkedin"])  # LinkedIn bleibt (#749)
                    if min(speicher._verlauf_ids(n)) not in benutzt and speicher._inbox_geschuetzt().isdisjoint(speicher._verlauf_ids(n)))
    _bewerten(speicher, entwarnt, "meldung")
    o = speicher.bereiche(anzahl=200)["ordnung"]
    assert entwarnt not in {u["id"] for u in o["neueste"]["unterhaltungen"]} | _alle_ids(o)
    assert all("einordnung" not in u for u in speicher.bereiche(anzahl=200, fuer_claude=True)["ordnung"]["neueste"]["unterhaltungen"])


def test_meldungen_werden_wie_die_anderen_gruppen_gekuerzt(b):  # #357
    speicher, _ = b
    o = speicher.bereiche(anzahl=1)["ordnung"]
    assert all(len(g["unterhaltungen"]) <= 1 for g in o.values())


# ---- Befunde der Gegenprüfung (#716): Verlauf, gelernte Regel, Vorrat ----------------------------------------------

def _faden(speicher, faden: str, betreff: str, zeit: str) -> int:
    konto = next(k["id"] for k in speicher.konten(fuer_claude=True) if k["kanal"] == "mail")
    return speicher.rohnachricht_aufnehmen(konto, {
        "kennung": f"<{faden}@erfunden.example>", "unterhaltung": {"kennung": "faden:" + faden, "titel": betreff, "art": "direkt"},
        "zeit": zeit, "von": {"art": "mail", "wert": "kim@erfunden.example", "name": "Kim Erfunden"},
        "an": [{"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}], "betreff": betreff,
        "text": "Kommst du am Freitag?", "original": "INBOX/" + faden})["unterhaltung"]


def _antworten(speicher, unterhaltung: int):
    with speicher._schreiben() as db:
        db.execute("INSERT INTO nachrichten (konto_id, unterhaltung_id, quelle_kennung, zeit, richtung, absender_id, text, aufgenommen) "
                   "SELECT konto_id, unterhaltung_id, 'antwort-' || id, '2027-01-12T07:10:00Z', 'ausgehend', absender_id, 'Ja.',"
                   " aufgenommen FROM nachrichten WHERE unterhaltung_id = ?", (unterhaltung,))


def test_betreff_regel_am_neuen_faden_versteckt_nicht_das_beantwortete_gespraech(b):
    speicher, _ = b
    alt = _faden(speicher, "alt", "Freitag?", "2027-01-12T07:00:00Z")
    _antworten(speicher, alt)
    neu = _faden(speicher, "neu", "Wochenbrief Garten", "2027-01-12T09:00:00Z")
    assert neu in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])
    speicher.regel_muster_anlegen({"art": "betreff", "wert": "Wochenbrief Garten"})
    assert neu in _alle_ids(speicher.bereiche(anzahl=200)["ordnung"])


@pytest.mark.parametrize("fall", ["doch_persoenlich", "antwort", "meldung_ungeschuetzt"])
def test_vorrat_sagt_je_zeile_was_der_dienst_zeigt(b, fall):
    speicher, _ = b
    u = _fremd(speicher)
    if fall == "doch_persoenlich":
        speicher.handgriff("doch_persoenlich", u)
    elif fall == "antwort":
        _antworten(speicher, u)
    _bewerten(speicher, u, "meldung")
    jetzt = "2027-01-13T00:00:00Z"
    zeile = next(z for z in vorrat.schnappschuss(speicher, jetzt)["unterhaltungen"] if z["id"] == u)
    assert zeile["inbox_bleibt"] is (u in _alle_ids(speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"]))
    assert zeile["inbox_bleibt"] is (fall != "meldung_ungeschuetzt")


def test_vorrat_format_ist_neu_damit_geraete_die_neue_angabe_holen():
    js = (Path(vorrat.__file__).parent / "oberflaeche" / "vorrat.js").read_text(encoding="utf-8")
    assert vorrat.FORMAT >= 6 and f"const FORMAT = {vorrat.FORMAT};" in js


# ---- LinkedIn-Direktnachrichten bleiben, auch wenn Claude sie für Werbung hält (#749) -------------------------------

def _linkedin(speicher, art="direkt", zeit="2027-01-12T09:00:00Z", faden="li-werbung") -> int:
    """Eine ungelesene LinkedIn-Nachricht einer unbekannten Person (alles erfunden)."""
    konto = next(k["id"] for k in speicher.konten(fuer_claude=True) if k["kanal"] == "linkedin")
    person = {"art": "linkedin", "wert": "mira-tannhof-erfunden", "name": "Mira Tannhof"}
    return speicher.rohnachricht_aufnehmen(konto, {
        "kennung": faden + "-1", "unterhaltung": {"kennung": faden, "titel": "Mira Tannhof", "art": art, "beteiligte": [person]},
        "zeit": zeit, "richtung": "eingehend", "von": person, "text": "Darf ich dir unser Programm vorstellen?"})["unterhaltung"]


AUTOMATISCH = ["rundschreiben", "meldung", "meldung_braucht_dich"]


@pytest.mark.parametrize("einschaetzung", AUTOMATISCH)
def test_linkedin_direktnachricht_bleibt_ruhig_in_der_inbox(b, einschaetzung):  # #749
    speicher, _ = b
    u, jetzt = _linkedin(speicher), "2027-01-13T12:00:00Z"
    vorher = speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"]
    assert u in _ids(vorher["braucht_dich"])  # ohne Bewertung wartet sie nach den festen Regeln
    _bewerten(speicher, u, einschaetzung)
    o = speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"]
    assert u in _ids(o["zur_kenntnis"]) and u not in _ids(o["braucht_dich"])
    zeile = next(z for z in o["neueste"]["unterhaltungen"] if z["id"] == u)
    assert zeile["einordnung"] == "zur_kenntnis" and zeile["wartet_auf_dich"] is False
    assert next(z for z in o["zur_kenntnis"]["unterhaltungen"] if z["id"] == u)["wartet_auf_dich"] is False
    assert (o["neueste"]["zahl"], o["neueste"]["neu_zahl"]) == (vorher["neueste"]["zahl"], vorher["neueste"]["neu_zahl"])
    assert next(z for z in vorrat.schnappschuss(speicher, jetzt)["unterhaltungen"] if z["id"] == u)["inbox_bleibt"] is True


def test_linkedin_steht_auch_nach_eigener_antwort_ruhig(b):  # #749: derselbe Platz, ob geschützt oder nicht
    speicher, _ = b
    u = _linkedin(speicher)
    _antworten(speicher, u)
    _bewerten(speicher, u, "rundschreiben")
    assert u in _ids(speicher.bereiche(anzahl=200, jetzt="2027-01-13T12:00:00Z")["ordnung"]["zur_kenntnis"])


def test_aus_inbox_entfernen_und_gelernte_regel_nehmen_linkedin_heraus(b):  # #749
    speicher, _ = b
    u, jetzt = _linkedin(speicher), "2027-01-13T12:00:00Z"
    _bewerten(speicher, u, "rundschreiben")
    assert u in _alle_ids(speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"])
    speicher.handgriff("nicht_persoenlich", u)
    assert u not in _alle_ids(speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"])
    zeilen = {z["id"]: z for z in vorrat.schnappschuss(speicher, jetzt)["unterhaltungen"]}
    assert u not in zeilen or zeilen[u]["inbox_bleibt"] is False


def test_linkedin_mit_absender_regel_bleibt_draussen(b):  # #749
    speicher, _ = b
    u = _linkedin(speicher)
    _bewerten(speicher, u, "rundschreiben")
    with speicher._schreiben() as db:
        db.execute("INSERT INTO absender_regeln (kennung_id, ziel, zeit) SELECT absender_id, 'rundschreiben', '2027-01-12T10:00:00Z'"
                   " FROM nachrichten WHERE unterhaltung_id = ?", (u,))
    assert u not in _alle_ids(speicher.bereiche(anzahl=200, jetzt="2027-01-13T12:00:00Z")["ordnung"])
