"""Heute aus festen Regeln (Speicher.heute, Issue #23, AC-1 bis AC-4, AC-7, AC-8). Alle Daten sind erfunden."""
from zoneinfo import ZoneInfo

import pytest

import beispiel
from inbox.regeln import Fehler
from inbox.speicher import Speicher

JETZT = "2026-12-24T10:00:00Z"
TAG = "2026-12-24"
MORGEN = "2026-12-25"


@pytest.fixture
def kalender(speicher) -> int:
    return speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal", "bezeichnung": "Kalender"})["id"]


def termin(speicher, konto: int, kennung: str, beginn: str, ende: str, **kw) -> int:
    # Termine ganz ohne Beteiligte zeigt Heute nicht mehr (#412); ohne Angabe lädt ein Externer ein
    roh = {"kennung": kennung + "@kalender.example", "titel": "Termin " + kennung, "beginn": beginn, "ende": ende,
           "teilnehmer": [{"art": "mail", "wert": "gast@gast.example", "name": "Gast"}], **kw}
    ergebnis = speicher.termin_aufnehmen(konto, roh)
    assert ergebnis["aufgenommen"]
    return ergebnis["termin"]


def titel(liste: list[dict]) -> list[str]:
    return [t["titel"] for t in liste]


def wartende(speicher, anzahl: int) -> int:
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa", "bezeichnung": "WhatsApp"})["id"]
    for i in range(anzahl):
        gegenueber = {"art": "telefon", "wert": f"+4917100000{i:02d}", "name": f"Gegenüber {i}"}
        speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"chat{i}:1", "unterhaltung": {"kennung": f"chat{i}", "titel": f"Chat {i}", "art": "direkt", "beteiligte": [gegenueber]},
            "zeit": f"2026-12-01T{8 + i:02d}:00:00Z", "richtung": "eingehend", "von": gegenueber, "an": [], "text": f"Hallo {i}"})
    return konto


# ---- AC-1 ------------------------------------------------------------------------------------------------------------

def test_ac1_zwoelf_wartende_zaehlt_alle_und_nennt_zehn_neueste_zuerst(speicher):
    wartende(speicher, 12)
    w = speicher.heute(tag=TAG, jetzt=JETZT)["wartet_auf_mich"]
    erwartet = speicher.wartet_auf_mich(anzahl=200, jetzt=JETZT)["unterhaltungen"]
    assert len(erwartet) == 12
    assert w["anzahl"] == 12 and w["mehr"] is True and len(w["unterhaltungen"]) == 10
    assert [u["id"] for u in w["unterhaltungen"]] == [u["id"] for u in erwartet[:10]]
    assert w["unterhaltungen"][0]["titel"] == "Chat 11"


def test_ac1_genau_zehn_hat_kein_mehr_und_keine_gibt_leere_liste(speicher):
    assert speicher.heute(tag=TAG, jetzt=JETZT)["wartet_auf_mich"] == {"anzahl": 0, "unterhaltungen": [], "mehr": False}
    wartende(speicher, 10)
    w = speicher.heute(tag=TAG, jetzt=JETZT)["wartet_auf_mich"]
    assert (w["anzahl"], len(w["unterhaltungen"]), w["mehr"]) == (10, 10, False)


def test_ac1_aufbau_der_antwort(speicher):
    h = speicher.heute(tag=TAG, jetzt=JETZT)
    assert set(h) == {"tag", "morgen", "zeitzone", "wartet_auf_mich", "ich_warte", "zusagen", "termine", "quellen", "meldungen"}  # Meldungen: #177
    assert (h["tag"], h["morgen"], h["zeitzone"]) == (TAG, MORGEN, "Europe/Berlin")
    assert h["termine"] == {"heute": [], "morgen": []} and h["quellen"] == []


def test_ac1_im_beispielmonat_zaehlt_wie_wartet_auf_mich(monat):
    speicher, _ = monat
    jetzt = "2026-12-01T10:00:00Z"
    w = speicher.heute(tag="2026-12-01", jetzt=jetzt)["wartet_auf_mich"]
    erwartet = speicher.wartet_auf_mich(anzahl=200, jetzt=jetzt)["unterhaltungen"]
    assert w["anzahl"] == len(erwartet) and [u["id"] for u in w["unterhaltungen"]] == [u["id"] for u in erwartet[:10]]


# ---- AC-2 ------------------------------------------------------------------------------------------------------------

def test_ac2_termine_unter_jedem_beruehrten_tag_nach_beginn(speicher, kalender):
    # Berlin im Dezember: UTC plus eine Stunde; heute ist von 2026-12-23T23:00Z bis 2026-12-24T23:00Z.
    termin(speicher, kalender, "a-ueber-mitternacht", "2026-12-23T22:00:00Z", "2026-12-24T00:00:00Z")
    termin(speicher, kalender, "b-mittag", "2026-12-24T09:00:00Z", "2026-12-24T10:00:00Z")
    termin(speicher, kalender, "c-heute-bis-morgen", "2026-12-24T22:00:00Z", "2026-12-25T01:00:00Z")
    termin(speicher, kalender, "d-endet-um-null-uhr", "2026-12-23T22:00:00Z", "2026-12-23T23:00:00Z")
    termin(speicher, kalender, "e-nur-morgen", "2026-12-25T10:00:00Z", "2026-12-25T11:00:00Z")
    termin(speicher, kalender, "f-anderer-tag", "2026-12-27T10:00:00Z", "2026-12-27T11:00:00Z")
    termin(speicher, kalender, "g-gestern", "2026-12-22T10:00:00Z", "2026-12-22T11:00:00Z")
    termin(speicher, kalender, "h-abgesagt", "2026-12-24T12:00:00Z", "2026-12-24T13:00:00Z", abgesagt=True)
    termin(speicher, kalender, "i-ohne-ende-heute", "2026-12-24T12:00:00Z", "2026-12-24T12:00:00Z")
    termin(speicher, kalender, "j-ohne-ende-morgens", "2026-12-24T23:30:00Z", "2026-12-24T23:30:00Z")
    t = speicher.heute(tag=TAG, jetzt=JETZT)["termine"]
    assert titel(t["heute"]) == ["Termin a-ueber-mitternacht", "Termin b-mittag", "Termin i-ohne-ende-heute", "Termin c-heute-bis-morgen"]
    assert titel(t["morgen"]) == ["Termin c-heute-bis-morgen", "Termin j-ohne-ende-morgens", "Termin e-nur-morgen"]


def test_ac2_mehrtaegiger_termin_der_gestern_begann_steht_unter_heute_und_morgen(speicher, kalender):
    termin(speicher, kalender, "lang", "2026-12-22T10:00:00Z", "2026-12-26T10:00:00Z")
    t = speicher.heute(tag=TAG, jetzt=JETZT)["termine"]
    assert titel(t["heute"]) == titel(t["morgen"]) == ["Termin lang"]


def test_ac2_ganztaegig_vom_ersten_bis_zum_letzten_tag_einschliesslich(speicher, kalender):
    termin(speicher, kalender, "bis-heute", "2026-12-22", "2026-12-24", ganztags=True)
    termin(speicher, kalender, "nur-gestern", "2026-12-23", "2026-12-23", ganztags=True)
    termin(speicher, kalender, "nur-morgen", "2026-12-25", "2026-12-25", ganztags=True)
    termin(speicher, kalender, "heute-bis-uebermorgen", "2026-12-24", "2026-12-26", ganztags=True)
    t = speicher.heute(tag=TAG, jetzt=JETZT)["termine"]
    assert titel(t["heute"]) == ["Termin bis-heute", "Termin heute-bis-uebermorgen"]
    assert titel(t["morgen"]) == ["Termin heute-bis-uebermorgen", "Termin nur-morgen"]
    assert all(e["ganztags"] for e in t["heute"])


def test_ac2_termin_ist_schlank_mit_herkunft(monat):
    speicher, _ = monat
    t = speicher.heute(tag="2026-11-12", jetzt="2026-11-12T08:00:00Z")["termine"]["heute"]
    assert titel(t) == ["Baubesprechung Lindenhof"]
    assert set(t[0]) == {"id", "titel", "beginn", "ende", "ganztags", "ort", "konto", "herkunft", "herkunft_stufe",
                         "teilnehmer_unbekannt", "teilnehmer_woher"}
    assert t[0]["herkunft_stufe"] == "sicher" and t[0]["herkunft"] and t[0]["herkunft"][0]["nachricht"]["id"]
    assert t[0]["konto"]["bezeichnung"] == "Kalender Büro"


# ---- AC-3 ------------------------------------------------------------------------------------------------------------

def test_ac3_quellen_nur_gestoert_und_angehalten(speicher):
    ids = {n: speicher.konto_anlegen({"kanal": "mail", "kurzname": n, "bezeichnung": "Konto " + n})["id"]
           for n in ("laeuft", "gestoert", "angehalten", "neu")}
    speicher.konto_zustand_setzen(ids["laeuft"], "laeuft")
    gestoert = speicher.konto_zustand_setzen(ids["gestoert"], "gestoert", "verbindung")
    speicher.konto_zustand_setzen(ids["angehalten"], "angehalten")
    q = speicher.heute(tag=TAG, jetzt=JETZT)["quellen"]
    assert sorted(x["id"] for x in q) == sorted((ids["gestoert"], ids["angehalten"]))
    z = next(x for x in q if x["id"] == ids["gestoert"])
    assert (z["zustand"], z["grund"], z["seit"], z["kanal"], z["bezeichnung"]) == ("gestoert", "verbindung", gestoert["zustand_seit"], "mail", "Konto gestoert")
    assert "letzter_abruf" in z
    assert next(x for x in q if x["id"] == ids["angehalten"])["zustand"] == "angehalten"


# ---- AC-4 ------------------------------------------------------------------------------------------------------------

def test_ac4_fuer_claude_ohne_ausgenommene_unterhaltungen_termine_und_quellen(monat):
    speicher, n = monat
    jetzt = "2026-12-01T10:00:00Z"
    alle = speicher.heute(tag="2026-12-01", jetzt=jetzt)
    sichtbar = speicher.heute(tag="2026-12-01", jetzt=jetzt, fuer_claude=True)
    assert alle["wartet_auf_mich"]["anzahl"] == len(speicher.wartet_auf_mich(anzahl=200, jetzt=jetzt)["unterhaltungen"])
    assert sichtbar["wartet_auf_mich"]["anzahl"] == len(speicher.wartet_auf_mich(anzahl=200, jetzt=jetzt, fuer_claude=True)["unterhaltungen"])
    assert sichtbar["wartet_auf_mich"]["anzahl"] < alle["wartet_auf_mich"]["anzahl"]  # eine wartet im Konto „Mail Beirat“
    speicher.konto_zustand_setzen(n["konten"]["mail-beirat"], "gestoert", "verbindung")
    assert [q["bezeichnung"] for q in speicher.heute(tag="2026-12-01", jetzt=jetzt)["quellen"]] == ["Mail Beirat"]
    assert speicher.heute(tag="2026-12-01", jetzt=jetzt, fuer_claude=True)["quellen"] == []


def test_ac4_termine_mit_verborgener_person_oder_konto_fehlen_nur_fuer_claude(monat):
    speicher, n = monat
    beirat = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal-beirat", "bezeichnung": "Kalender Beirat", "nicht_fuer_claude": True})["id"]
    speicher.termin_aufnehmen(beirat, {"kennung": "beirat-sitzung@beirat-lindenau.example", "titel": "Beiratssitzung",
                                                          "beginn": "2026-11-24T17:00:00Z", "ende": "2026-11-24T18:00:00Z",
                                                          "teilnehmer": [{"art": "mail", "wert": "gast@gast.example", "name": "Gast"}]})
    jetzt = "2026-11-24T08:00:00Z"
    alle = titel(speicher.heute(tag="2026-11-24", jetzt=jetzt)["termine"]["heute"])
    sichtbar = titel(speicher.heute(tag="2026-11-24", jetzt=jetzt, fuer_claude=True)["termine"]["heute"])
    assert {"Besprechung Steuererklärung", "Beiratssitzung"} <= set(alle)
    assert not {"Besprechung Steuererklärung", "Beiratssitzung"} & set(sichtbar)


def test_ac4_herkunft_aus_verborgener_unterhaltung_fehlt_nur_fuer_claude(monat):
    speicher, n = monat
    versteckt = speicher.rohnachricht_aufnehmen(n["konten"]["mail-beirat"], {
        "kennung": "<beirat-einl.1@beirat-lindenau.example>", "unterhaltung": {"kennung": "faden:beirat-einl", "titel": "Beirat Einladung", "art": "direkt"},
        "zeit": "2026-11-11T09:00:00+01:00", "von": {"art": "mail", "wert": "fred@muster-beirat.example", "name": "Fred Muster"},
        "an": [{"art": "mail", "wert": beispiel.ICH_BEIRAT, "name": beispiel.ICH}], "betreff": "Einladung", "text": "Bitte kommen.",
        "original": "INBOX/versteckt", "anhaenge": [], "termin_kennung": beispiel.EINLADUNG})["nachricht"]
    jetzt = "2026-11-12T08:00:00Z"
    ohne = speicher.heute(tag="2026-11-12", jetzt=jetzt)["termine"]["heute"][0]
    mit = speicher.heute(tag="2026-11-12", jetzt=jetzt, fuer_claude=True)["termine"]["heute"][0]
    assert versteckt in {h["nachricht"]["id"] for h in ohne["herkunft"]}
    assert versteckt not in {h["nachricht"]["id"] for h in mit["herkunft"]} and mit["herkunft"]


# ---- AC-7 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("tag", ["gestern", "2026-13-45", "2026-12-24T10:00", "24.12.2026", "", 5])
def test_ac7_ungueltiger_tag_wird_mit_datum_abgelehnt(speicher, tag):
    with pytest.raises(Fehler, match="^datum$"):
        speicher.heute(tag=tag, jetzt=JETZT)


# ---- AC-8 ------------------------------------------------------------------------------------------------------------

def test_ac8_kurz_nach_mitternacht_ortszeit_gilt_schon_der_neue_tag():
    jetzt = "2026-12-23T23:30:00Z"  # 00:30 am 24.12. in Berlin
    berlin = Speicher(":memory:", zeitzone="Europe/Berlin")
    utc = Speicher(":memory:", zeitzone="UTC")
    try:
        h = berlin.heute(jetzt=jetzt)
        assert (h["tag"], h["morgen"], h["zeitzone"]) == ("2026-12-24", "2026-12-25", "Europe/Berlin")
        h = utc.heute(jetzt=jetzt)
        assert (h["tag"], h["morgen"], h["zeitzone"]) == ("2026-12-23", "2026-12-24", "UTC")
    finally:
        berlin.schliessen()
        utc.schliessen()


def test_ac8_zeitzone_ist_in_der_vorgabe_berlin(speicher):
    assert speicher.heute(jetzt="2026-07-01T22:30:00Z")["tag"] == "2026-07-02"  # Sommerzeit: 00:30 Ortszeit


def test_ac8_tag_mit_25_stunden_bei_der_zeitumstellung_im_herbst(speicher, kalender):
    # 25.10.2026: heute ist von 2026-10-24T22:00Z bis 2026-10-25T23:00Z.
    termin(speicher, kalender, "spaet", "2026-10-25T22:30:00Z", "2026-10-25T22:45:00Z")  # 23:30 Ortszeit am 25.
    termin(speicher, kalender, "frueh", "2026-10-24T22:30:00Z", "2026-10-24T23:00:00Z")  # 00:30 Ortszeit am 25.
    termin(speicher, kalender, "naechster", "2026-10-25T23:30:00Z", "2026-10-25T23:45:00Z")  # 00:30 am 26.
    t = speicher.heute(tag="2026-10-25", jetzt="2026-10-25T10:00:00Z")["termine"]
    assert titel(t["heute"]) == ["Termin frueh", "Termin spaet"]
    assert titel(t["morgen"]) == ["Termin naechster"]


def test_ac8_tag_mit_23_stunden_bei_der_zeitumstellung_im_fruehjahr(speicher, kalender):
    # 28.03.2027: heute ist von 2027-03-27T23:00Z bis 2027-03-28T22:00Z.
    termin(speicher, kalender, "spaet", "2027-03-28T21:30:00Z", "2027-03-28T21:45:00Z")  # 23:30 Ortszeit am 28.
    termin(speicher, kalender, "naechster", "2027-03-28T23:30:00Z", "2027-03-28T23:45:00Z")  # 01:30 Ortszeit am 29.
    termin(speicher, kalender, "frueh", "2027-03-27T23:30:00Z", "2027-03-27T23:45:00Z")  # 00:30 Ortszeit am 28.
    t = speicher.heute(tag="2027-03-28", jetzt="2027-03-28T10:00:00Z")["termine"]
    assert titel(t["heute"]) == ["Termin frueh", "Termin spaet"]
    assert titel(t["morgen"]) == ["Termin naechster"]


def test_ac8_ungueltige_zeitzone_verhindert_den_start():
    with pytest.raises(Fehler, match="^zeitzone$"):
        Speicher(":memory:", zeitzone="Nowhere/Land")
    s = Speicher(":memory:", zeitzone="Europe/Vienna")
    try:
        assert s.zeitzone == ZoneInfo("Europe/Vienna")
    finally:
        s.schliessen()


# ---- #91: „Du wartest“ und Zusagen (docs/specs/feature/heute-zusagen.md, AC-1 bis AC-4, AC-11) -------------------------

ICH = {"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": "Ich"}


def ich_wartende(speicher, anzahl: int, ausnahme: bool = False) -> list[tuple[int, int]]:
    """Direkte Unterhaltungen, deren letzte Nachricht von mir ist (älter als 48 Stunden, mit Fragezeichen): [(Unterhaltung, Nachricht)]."""
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wb" + ("x" if ausnahme else ""), "bezeichnung": "WhatsApp zwei"})["id"]
    ergebnis = []
    for i in range(anzahl):
        gegenueber = {"art": "telefon", "wert": f"+4917200000{i:02d}", "name": f"Partner {i}"}
        if ausnahme:
            speicher.person_anlegen({"name": f"Partner {i}", "nicht_fuer_claude": True, "kennungen": [gegenueber]})
        r = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"ich{i}:1", "unterhaltung": {"kennung": f"ich{i}", "titel": f"Ich {i}", "art": "direkt", "beteiligte": [gegenueber]},
            "zeit": f"2026-12-01T{8 + i:02d}:00:00Z", "richtung": "ausgehend", "von": ICH, "an": [gegenueber], "text": f"Passt dir das {i}?"})
        ergebnis.append((r["unterhaltung"], r["nachricht"]))
    return ergebnis


def zusagen_anlegen(speicher, anzahl: int, richtung: str = "von_mir", mit_bis: bool = False) -> list[dict]:
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wzvon" if richtung == "von_mir" else "wzan", "bezeichnung": "WhatsApp Zusagen"})["id"]
    ergebnis = []
    for i in range(anzahl):
        gegenueber = {"art": "telefon", "wert": f"+4917300000{i:02d}" if richtung == "von_mir" else f"+4917400000{i:02d}", "name": f"Zusager {richtung} {i}"}
        speicher.person_anlegen({"name": gegenueber["name"], "kennungen": [gegenueber]})
        r = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"z{i}:1", "unterhaltung": {"kennung": f"z{i}", "titel": f"Zusage {i}", "art": "direkt", "beteiligte": [gegenueber]},
            "zeit": f"2026-12-20T{8 + i:02d}:00:00Z", "richtung": "eingehend", "von": gegenueber, "an": [], "text": f"Hallo {i}"})
        angaben = {"bis": f"2026-12-{10 + i:02d}"} if mit_bis else None
        ergebnis.append(speicher.einordnung_setzen("zusage", {"unterhaltung": r["unterhaltung"]}, richtung, f"Zusage {richtung} {i}", [r["nachricht"]],
                                                   angaben=angaben))
    return ergebnis


def test_ac1_ich_warte_zaehlt_alle_nennt_zehn_neueste_zuerst(speicher):
    assert speicher.heute(tag=TAG, jetzt=JETZT)["ich_warte"] == {"anzahl": 0, "unterhaltungen": [], "mehr": False}
    ich_wartende(speicher, 12)
    w = speicher.heute(tag=TAG, jetzt=JETZT)["ich_warte"]
    erwartet = speicher.ich_warte(anzahl=200, jetzt=JETZT)["unterhaltungen"]
    assert len(erwartet) == 12 and w["anzahl"] == 12 and w["mehr"] is True and len(w["unterhaltungen"]) == 10
    assert [u["id"] for u in w["unterhaltungen"]] == [u["id"] for u in erwartet[:10]] and w["unterhaltungen"][0]["titel"] == "Ich 11"


def test_ac1_jung_ohne_markierung_zaehlt_nicht(speicher):
    ich_wartende(speicher, 2)
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wj", "bezeichnung": "WhatsApp jung"})["id"]
    g = {"art": "telefon", "wert": "+491725555555", "name": "Jung"}
    speicher.rohnachricht_aufnehmen(konto, {"kennung": "j:1", "unterhaltung": {"kennung": "j", "titel": "Jung", "art": "direkt", "beteiligte": [g]},
                                            "zeit": "2026-12-24T09:00:00Z", "richtung": "ausgehend", "von": ICH, "an": [g], "text": "Passt das?"})
    w = speicher.heute(tag=TAG, jetzt=JETZT)["ich_warte"]
    assert w["anzahl"] == 2 and {u["titel"] for u in w["unterhaltungen"]} == {"Ich 0", "Ich 1"}


def test_ac2_zusagen_beide_richtungen_nur_offene_mit_bis_zuerst(speicher):
    von_mir = zusagen_anlegen(speicher, 2, "von_mir", mit_bis=True)
    an_mich = zusagen_anlegen(speicher, 2, "an_mich")
    speicher.zusage_abhaken(an_mich[0]["id"], True)
    z = speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]
    assert z["anzahl"] == 3 and z["mehr"] is False
    assert [e["id"] for e in z["eintraege"]] == [von_mir[0]["id"], von_mir[1]["id"], an_mich[1]["id"]]
    assert [e["bis"] for e in z["eintraege"]] == ["2026-12-10", "2026-12-11", None]
    assert [e["richtung"] for e in z["eintraege"]] == ["von_mir", "von_mir", "an_mich"] and z["eintraege"][0]["text"] == "Zusage von_mir 0"


def test_ac2_zwoelf_zusagen_nennen_zehn(speicher):
    zusagen_anlegen(speicher, 12)
    z = speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]
    assert (z["anzahl"], len(z["eintraege"]), z["mehr"]) == (12, 10, True)
    assert [e["id"] for e in z["eintraege"]] == sorted(e["id"] for e in z["eintraege"])  # ohne bis: ältere Nummern zuerst


def test_ac3_bezug_unterhaltung_mit_person_und_nur_person(speicher):
    mit_u, = zusagen_anlegen(speicher, 1)
    ida = next(p["id"] for p in speicher.personen() if p["name"] == "Zusager von_mir 0")
    nur_p = {"id": speicher.db.execute("INSERT INTO einordnungen (art, person_id, wert, text, angaben, stand, wer, am) VALUES"
                                       " ('zusage', ?, 'an_mich', 'Rückruf', '{}', 'gilt', 'claude', '2026-12-20T00:00:00Z')", (ida,)).lastrowid}
    e = {x["id"]: x for x in speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]["eintraege"]}
    assert e[mit_u["id"]]["unterhaltung"]["titel"] == "Zusage 0" and e[mit_u["id"]]["person"] == {"id": ida, "name": "Zusager von_mir 0"}
    assert e[nur_p["id"]]["unterhaltung"] is None and e[nur_p["id"]]["person"] == {"id": ida, "name": "Zusager von_mir 0"}


def test_ac4_fuer_claude_ohne_ausgenommene_unterhaltungen_termine_und_quellen(monat):
    speicher, n = monat
    jetzt = "2026-12-01T10:00:00Z"
    alle = speicher.heute(tag="2026-12-01", jetzt=jetzt)
    sichtbar = speicher.heute(tag="2026-12-01", jetzt=jetzt, fuer_claude=True)
    assert alle["wartet_auf_mich"]["anzahl"] == len(speicher.wartet_auf_mich(anzahl=200, jetzt=jetzt)["unterhaltungen"])
    assert sichtbar["wartet_auf_mich"]["anzahl"] == len(speicher.wartet_auf_mich(anzahl=200, jetzt=jetzt, fuer_claude=True)["unterhaltungen"])
    assert sichtbar["wartet_auf_mich"]["anzahl"] < alle["wartet_auf_mich"]["anzahl"]  # eine wartet im Konto „Mail Beirat“
    speicher.konto_zustand_setzen(n["konten"]["mail-beirat"], "gestoert", "verbindung")
    assert [q["bezeichnung"] for q in speicher.heute(tag="2026-12-01", jetzt=jetzt)["quellen"]] == ["Mail Beirat"]
    assert speicher.heute(tag="2026-12-01", jetzt=jetzt, fuer_claude=True)["quellen"] == []


def test_ac4_termine_mit_verborgener_person_oder_konto_fehlen_nur_fuer_claude(monat):
    speicher, n = monat
    beirat = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal-beirat", "bezeichnung": "Kalender Beirat", "nicht_fuer_claude": True})["id"]
    speicher.termin_aufnehmen(beirat, {"kennung": "beirat-sitzung@beirat-lindenau.example", "titel": "Beiratssitzung",
                                                          "beginn": "2026-11-24T17:00:00Z", "ende": "2026-11-24T18:00:00Z",
                                                          "teilnehmer": [{"art": "mail", "wert": "gast@gast.example", "name": "Gast"}]})
    jetzt = "2026-11-24T08:00:00Z"
    alle = titel(speicher.heute(tag="2026-11-24", jetzt=jetzt)["termine"]["heute"])
    sichtbar = titel(speicher.heute(tag="2026-11-24", jetzt=jetzt, fuer_claude=True)["termine"]["heute"])
    assert {"Besprechung Steuererklärung", "Beiratssitzung"} <= set(alle)
    assert not {"Besprechung Steuererklärung", "Beiratssitzung"} & set(sichtbar)


def test_ac4_herkunft_aus_verborgener_unterhaltung_fehlt_nur_fuer_claude(monat):
    speicher, n = monat
    versteckt = speicher.rohnachricht_aufnehmen(n["konten"]["mail-beirat"], {
        "kennung": "<beirat-einl.1@beirat-lindenau.example>", "unterhaltung": {"kennung": "faden:beirat-einl", "titel": "Beirat Einladung", "art": "direkt"},
        "zeit": "2026-11-11T09:00:00+01:00", "von": {"art": "mail", "wert": "fred@muster-beirat.example", "name": "Fred Muster"},
        "an": [{"art": "mail", "wert": beispiel.ICH_BEIRAT, "name": beispiel.ICH}], "betreff": "Einladung", "text": "Bitte kommen.",
        "original": "INBOX/versteckt", "anhaenge": [], "termin_kennung": beispiel.EINLADUNG})["nachricht"]
    jetzt = "2026-11-12T08:00:00Z"
    ohne = speicher.heute(tag="2026-11-12", jetzt=jetzt)["termine"]["heute"][0]
    mit = speicher.heute(tag="2026-11-12", jetzt=jetzt, fuer_claude=True)["termine"]["heute"][0]
    assert versteckt in {h["nachricht"]["id"] for h in ohne["herkunft"]}
    assert versteckt not in {h["nachricht"]["id"] for h in mit["herkunft"]} and mit["herkunft"]


# ---- AC-7 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("tag", ["gestern", "2026-13-45", "2026-12-24T10:00", "24.12.2026", "", 5])
def test_ac7_ungueltiger_tag_wird_mit_datum_abgelehnt(speicher, tag):
    with pytest.raises(Fehler, match="^datum$"):
        speicher.heute(tag=tag, jetzt=JETZT)


# ---- AC-8 ------------------------------------------------------------------------------------------------------------

def test_ac8_kurz_nach_mitternacht_ortszeit_gilt_schon_der_neue_tag():
    jetzt = "2026-12-23T23:30:00Z"  # 00:30 am 24.12. in Berlin
    berlin = Speicher(":memory:", zeitzone="Europe/Berlin")
    utc = Speicher(":memory:", zeitzone="UTC")
    try:
        h = berlin.heute(jetzt=jetzt)
        assert (h["tag"], h["morgen"], h["zeitzone"]) == ("2026-12-24", "2026-12-25", "Europe/Berlin")
        h = utc.heute(jetzt=jetzt)
        assert (h["tag"], h["morgen"], h["zeitzone"]) == ("2026-12-23", "2026-12-24", "UTC")
    finally:
        berlin.schliessen()
        utc.schliessen()


def test_ac8_zeitzone_ist_in_der_vorgabe_berlin(speicher):
    assert speicher.heute(jetzt="2026-07-01T22:30:00Z")["tag"] == "2026-07-02"  # Sommerzeit: 00:30 Ortszeit


def test_ac8_tag_mit_25_stunden_bei_der_zeitumstellung_im_herbst(speicher, kalender):
    # 25.10.2026: heute ist von 2026-10-24T22:00Z bis 2026-10-25T23:00Z.
    termin(speicher, kalender, "spaet", "2026-10-25T22:30:00Z", "2026-10-25T22:45:00Z")  # 23:30 Ortszeit am 25.
    termin(speicher, kalender, "frueh", "2026-10-24T22:30:00Z", "2026-10-24T23:00:00Z")  # 00:30 Ortszeit am 25.
    termin(speicher, kalender, "naechster", "2026-10-25T23:30:00Z", "2026-10-25T23:45:00Z")  # 00:30 am 26.
    t = speicher.heute(tag="2026-10-25", jetzt="2026-10-25T10:00:00Z")["termine"]
    assert titel(t["heute"]) == ["Termin frueh", "Termin spaet"]
    assert titel(t["morgen"]) == ["Termin naechster"]


def test_ac8_tag_mit_23_stunden_bei_der_zeitumstellung_im_fruehjahr(speicher, kalender):
    # 28.03.2027: heute ist von 2027-03-27T23:00Z bis 2027-03-28T22:00Z.
    termin(speicher, kalender, "spaet", "2027-03-28T21:30:00Z", "2027-03-28T21:45:00Z")  # 23:30 Ortszeit am 28.
    termin(speicher, kalender, "naechster", "2027-03-28T23:30:00Z", "2027-03-28T23:45:00Z")  # 01:30 Ortszeit am 29.
    termin(speicher, kalender, "frueh", "2027-03-27T23:30:00Z", "2027-03-27T23:45:00Z")  # 00:30 Ortszeit am 28.
    t = speicher.heute(tag="2027-03-28", jetzt="2027-03-28T10:00:00Z")["termine"]
    assert titel(t["heute"]) == ["Termin frueh", "Termin spaet"]
    assert titel(t["morgen"]) == ["Termin naechster"]


def test_ac8_ungueltige_zeitzone_verhindert_den_start():
    with pytest.raises(Fehler, match="^zeitzone$"):
        Speicher(":memory:", zeitzone="Nowhere/Land")
    s = Speicher(":memory:", zeitzone="Europe/Vienna")
    try:
        assert s.zeitzone == ZoneInfo("Europe/Vienna")
    finally:
        s.schliessen()


# ---- #91: „Du wartest“ und Zusagen (docs/specs/feature/heute-zusagen.md, AC-1 bis AC-4, AC-11) -------------------------

ICH = {"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": "Ich"}


def ich_wartende(speicher, anzahl: int, ausnahme: bool = False) -> list[tuple[int, int]]:
    """Direkte Unterhaltungen, deren letzte Nachricht von mir ist (älter als 48 Stunden, mit Fragezeichen): [(Unterhaltung, Nachricht)]."""
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wb" + ("x" if ausnahme else ""), "bezeichnung": "WhatsApp zwei"})["id"]
    ergebnis = []
    for i in range(anzahl):
        gegenueber = {"art": "telefon", "wert": f"+4917200000{i:02d}", "name": f"Partner {i}"}
        if ausnahme:
            speicher.person_anlegen({"name": f"Partner {i}", "nicht_fuer_claude": True, "kennungen": [gegenueber]})
        r = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"ich{i}:1", "unterhaltung": {"kennung": f"ich{i}", "titel": f"Ich {i}", "art": "direkt", "beteiligte": [gegenueber]},
            "zeit": f"2026-12-01T{8 + i:02d}:00:00Z", "richtung": "ausgehend", "von": ICH, "an": [gegenueber], "text": f"Passt dir das {i}?"})
        ergebnis.append((r["unterhaltung"], r["nachricht"]))
    return ergebnis


def zusagen_anlegen(speicher, anzahl: int, richtung: str = "von_mir", mit_bis: bool = False) -> list[dict]:
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wzvon" if richtung == "von_mir" else "wzan", "bezeichnung": "WhatsApp Zusagen"})["id"]
    ergebnis = []
    for i in range(anzahl):
        gegenueber = {"art": "telefon", "wert": f"+4917300000{i:02d}" if richtung == "von_mir" else f"+4917400000{i:02d}", "name": f"Zusager {richtung} {i}"}
        speicher.person_anlegen({"name": gegenueber["name"], "kennungen": [gegenueber]})
        r = speicher.rohnachricht_aufnehmen(konto, {
            "kennung": f"z{i}:1", "unterhaltung": {"kennung": f"z{i}", "titel": f"Zusage {i}", "art": "direkt", "beteiligte": [gegenueber]},
            "zeit": f"2026-12-20T{8 + i:02d}:00:00Z", "richtung": "eingehend", "von": gegenueber, "an": [], "text": f"Hallo {i}"})
        angaben = {"bis": f"2026-12-{10 + i:02d}"} if mit_bis else None
        ergebnis.append(speicher.einordnung_setzen("zusage", {"unterhaltung": r["unterhaltung"]}, richtung, f"Zusage {richtung} {i}", [r["nachricht"]],
                                                   angaben=angaben))
    return ergebnis


def test_ac1_ich_warte_zaehlt_alle_nennt_zehn_neueste_zuerst(speicher):
    assert speicher.heute(tag=TAG, jetzt=JETZT)["ich_warte"] == {"anzahl": 0, "unterhaltungen": [], "mehr": False}
    ich_wartende(speicher, 12)
    w = speicher.heute(tag=TAG, jetzt=JETZT)["ich_warte"]
    erwartet = speicher.ich_warte(anzahl=200, jetzt=JETZT)["unterhaltungen"]
    assert len(erwartet) == 12 and w["anzahl"] == 12 and w["mehr"] is True and len(w["unterhaltungen"]) == 10
    assert [u["id"] for u in w["unterhaltungen"]] == [u["id"] for u in erwartet[:10]] and w["unterhaltungen"][0]["titel"] == "Ich 11"


def test_ac1_jung_ohne_markierung_zaehlt_nicht(speicher):
    ich_wartende(speicher, 2)
    konto = speicher.konto_anlegen({"kanal": "whatsapp", "kurzname": "wj", "bezeichnung": "WhatsApp jung"})["id"]
    g = {"art": "telefon", "wert": "+491725555555", "name": "Jung"}
    speicher.rohnachricht_aufnehmen(konto, {"kennung": "j:1", "unterhaltung": {"kennung": "j", "titel": "Jung", "art": "direkt", "beteiligte": [g]},
                                            "zeit": "2026-12-24T09:00:00Z", "richtung": "ausgehend", "von": ICH, "an": [g], "text": "Passt das?"})
    w = speicher.heute(tag=TAG, jetzt=JETZT)["ich_warte"]
    assert w["anzahl"] == 2 and {u["titel"] for u in w["unterhaltungen"]} == {"Ich 0", "Ich 1"}


def test_ac2_zusagen_beide_richtungen_nur_offene_mit_bis_zuerst(speicher):
    von_mir = zusagen_anlegen(speicher, 2, "von_mir", mit_bis=True)
    an_mich = zusagen_anlegen(speicher, 2, "an_mich")
    speicher.zusage_abhaken(an_mich[0]["id"], True)
    z = speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]
    assert z["anzahl"] == 3 and z["mehr"] is False
    assert [e["id"] for e in z["eintraege"]] == [von_mir[0]["id"], von_mir[1]["id"], an_mich[1]["id"]]
    assert [e["bis"] for e in z["eintraege"]] == ["2026-12-10", "2026-12-11", None]
    assert [e["richtung"] for e in z["eintraege"]] == ["von_mir", "von_mir", "an_mich"] and z["eintraege"][0]["text"] == "Zusage von_mir 0"


def test_ac2_zwoelf_zusagen_nennen_zehn(speicher):
    zusagen_anlegen(speicher, 12)
    z = speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]
    assert (z["anzahl"], len(z["eintraege"]), z["mehr"]) == (12, 10, True)
    assert [e["id"] for e in z["eintraege"]] == sorted(e["id"] for e in z["eintraege"])  # ohne bis: ältere Nummern zuerst


def test_ac3_bezug_unterhaltung_mit_person_und_nur_person(speicher):
    mit_u, = zusagen_anlegen(speicher, 1)
    ida = speicher.person_anlegen({"name": "Ida Nurperson", "kennungen": [{"art": "mail", "wert": "ida.nur@beispiel.test"}]})["id"]
    nur_p = {"id": speicher.db.execute("INSERT INTO einordnungen (art, person_id, wert, text, angaben, stand, wer, am) VALUES"
                                       " ('zusage', ?, 'an_mich', 'Rückruf', '{}', 'gilt', 'claude', '2026-12-20T00:00:00Z')", (ida,)).lastrowid}
    e = {x["id"]: x for x in speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]["eintraege"]}
    assert e[mit_u["id"]]["unterhaltung"]["titel"] == "Zusage 0" and e[mit_u["id"]]["person"]["name"] == "Zusager von_mir 0"
    assert set(e[mit_u["id"]]["person"]) == {"id", "name", "rufname"}
    assert e[nur_p["id"]]["unterhaltung"] is None and e[nur_p["id"]]["person"] == {"id": ida, "name": "Ida Nurperson"}


def test_ac4_fuer_claude_ohne_ausgenommenes_betreiber_sieht_alles(speicher):
    ich_wartende(speicher, 2, ausnahme=True)
    ich_wartende(speicher, 1)
    zusagen_anlegen(speicher, 1)
    sperre = speicher.person_anlegen({"name": "Gesperrt Zusage", "nicht_fuer_claude": True, "kennungen": [{"art": "mail", "wert": "gesperrt@beispiel.test"}]})["id"]
    speicher.db.execute("INSERT INTO einordnungen (art, person_id, wert, text, angaben, stand, wer, am) VALUES ('zusage', ?, 'von_mir', 'Geheim', '{}', 'gilt', 'claude', '2026-12-20T00:00:00Z')", (sperre,))
    ich_alle = speicher.heute(tag=TAG, jetzt=JETZT)
    ich_claude = speicher.heute(tag=TAG, jetzt=JETZT, fuer_claude=True)
    assert ich_alle["ich_warte"]["anzahl"] > ich_claude["ich_warte"]["anzahl"]
    assert ich_alle["zusagen"]["anzahl"] == 2 and ich_claude["zusagen"]["anzahl"] == 1
    assert "Geheim" not in str(ich_claude) and "Geheim" in str(ich_alle)


def test_ac11_alle_hebt_die_grenze_nur_der_genannten_liste_auf(speicher):
    ich_wartende(speicher, 12)
    zusagen_anlegen(speicher, 12)
    a = speicher.heute(tag=TAG, jetzt=JETZT, alle="ich_warte")
    assert (len(a["ich_warte"]["unterhaltungen"]), a["ich_warte"]["mehr"]) == (12, False)
    assert (len(a["zusagen"]["eintraege"]), a["zusagen"]["mehr"]) == (10, True)
    b = speicher.heute(tag=TAG, jetzt=JETZT, alle="zusagen")
    assert (len(b["zusagen"]["eintraege"]), b["zusagen"]["mehr"]) == (12, False)
    assert (len(b["ich_warte"]["unterhaltungen"]), b["ich_warte"]["mehr"]) == (10, True)
    with pytest.raises(Fehler):
        speicher.heute(tag=TAG, jetzt=JETZT, alle="sonstwas")


def _zusage_an_person(speicher, person_id: int) -> int:
    return speicher.db.execute("INSERT INTO einordnungen (art, person_id, wert, text, angaben, stand, wer, am) VALUES"
                               " ('zusage', ?, 'von_mir', 'Unterlagen schicken', '{}', 'gilt', 'claude', '2026-12-20T00:00:00Z')",
                               (person_id,)).lastrowid


def test_ac3_zusage_an_zusammengefuehrte_person_nennt_die_zielperson(speicher):
    a = speicher.person_anlegen({"name": "Quelle Probe", "kennungen": [{"art": "telefon", "wert": "+491730000901"}]})["id"]
    b = speicher.person_anlegen({"name": "Ziel Probe", "kennungen": [{"art": "telefon", "wert": "+491730000902"}]})["id"]
    zid = _zusage_an_person(speicher, a)
    speicher.personen_zusammenfuehren(b, a)
    e = {x["id"]: x for x in speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]["eintraege"]}
    assert e[zid]["unterhaltung"] is None and e[zid]["person"] == {"id": b, "name": "Ziel Probe"}


def test_ac3_zusage_an_nicht_auffindbare_person_hat_keine_person(speicher):
    a = speicher.person_anlegen({"name": "Quelle Kreis", "kennungen": [{"art": "telefon", "wert": "+491730000903"}]})["id"]
    b = speicher.person_anlegen({"name": "Ziel Kreis", "kennungen": [{"art": "telefon", "wert": "+491730000904"}]})["id"]
    zid = _zusage_an_person(speicher, a)
    speicher.db.execute("UPDATE personen SET aufgegangen_in = ? WHERE id = ?", (b, a))
    speicher.db.execute("UPDATE personen SET aufgegangen_in = ? WHERE id = ?", (a, b))  # kaputte Kette: Kreis ohne Ziel
    e = {x["id"]: x for x in speicher.heute(tag=TAG, jetzt=JETZT)["zusagen"]["eintraege"]}
    assert e[zid]["unterhaltung"] is None and e[zid]["person"] is None
