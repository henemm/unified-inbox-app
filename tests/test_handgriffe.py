"""Protokoll der Handgriffe im Eingang (#192, Teil von #168). Alle Daten sind erfunden."""
import itertools
from datetime import datetime, timedelta, timezone

import pytest

from inbox import regeln, speicher as speicher_modul, texte, texte_de, texte_en
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL
from test_personen import HANDELNDE, fehler

_NR = itertools.count(1)
ARTEN = ("erledigt", "spaeter", "nicht_persoenlich", "doch_persoenlich", "wichtig", "original_antworten", "stimmt_nicht")


def eingehend(s, konto, von, betreff="Rechnung 2026-117 liegt bereit", text="Geheimer Nachrichtentext quark", faden=None, ausgehend=False):
    nr = next(_NR)
    ich, er = {"art": "mail", "wert": "robin@keller.example"}, {"art": "mail", "wert": von}
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<h{nr}@test.example>", "unterhaltung": {"kennung": faden or f"faden-{nr}", "art": "direkt"},
        "zeit": f"2026-12-0{1 + nr % 8}T10:00:00Z", "von": ich if ausgehend else er, "an": [er if ausgehend else ich],
        "betreff": betreff, "text": text})


@pytest.fixture
def welt():
    s = Speicher(":memory:")
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    yield s, konto
    s.schliessen()


def liste(s, **filter_):
    return s.handgriffe(**filter_)["handgriffe"]


def bis_in(**dauer) -> str:
    """Ein Zeitpunkt von jetzt aus, als UTC wie im Speicher (#206)."""
    return (datetime.now(timezone.utc) + timedelta(**dauer)).strftime("%Y-%m-%dT%H:%M:%SZ")


def zusatz(art) -> dict:
    """Später braucht ein bis (#206); die übrigen Arten nichts."""
    return {"bis": bis_in(days=2)} if art == "spaeter" else {}


def frueher(s):
    """Die bisherigen Nachrichten kamen vor dem Handgriff an (sonst fiele ihre Ankunft in dieselbe Sekunde)."""
    s.db.execute("UPDATE nachrichten SET aufgenommen = '2026-12-01T00:00:00Z'")


def test_regel_betreff_muster_zeigt_die_form_nicht_den_inhalt():
    assert regeln.betreff_muster("Rechnung 2026-117 liegt bereit") == "rechnung # # liegt bereit"
    assert regeln.betreff_muster("  Re:  AW:  Ihre Bestellung   Nr. 55 ") == "ihre bestellung nr. #"
    assert regeln.betreff_muster("") == "" and regeln.betreff_muster(None) == ""
    assert len(regeln.betreff_muster("wort " * 100)) <= 60


@pytest.mark.parametrize("art", ARTEN)
def test_jeder_handgriff_erzeugt_genau_einen_eintrag_mit_den_merkmalen(welt, art):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    assert liste(s) == []
    extra = zusatz(art)  # einmal berechnet: zwei Aufrufe können in verschiedene Sekunden fallen
    eintrag = s.handgriff(art, u, **extra)
    alle = liste(s)
    assert len(alle) == 1 and alle[0]["id"] == eintrag["id"]
    assert eintrag["art"] == art and eintrag["unterhaltung"] == u
    assert eintrag["absender"] == {"art": "mail", "wert": "anna@beirat.example"}
    assert eintrag["konto"] == konto and eintrag["kanal"] == "mail"
    assert eintrag["betreff_muster"] == "rechnung # # liegt bereit"
    assert eintrag["geantwortet"] is False and eintrag["zurueckgenommen"] is None and eintrag["zeit"]
    assert eintrag["bis"] == extra.get("bis") and eintrag["ohne_antwort"] is False  # AC-8


def test_ob_geantwortet_wurde_wird_festgehalten(welt):
    s, konto = welt
    eingehend(s, konto, "anna@beirat.example", faden="f")
    eingehend(s, konto, "anna@beirat.example", faden="f", ausgehend=True)
    u = eingehend(s, konto, "anna@beirat.example", faden="f")["unterhaltung"]
    assert s.handgriff("wichtig", u)["geantwortet"] is True


def test_kein_nachrichtentext_im_protokoll(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    for art in ARTEN:
        s.handgriff(art, u, **zusatz(art))
    zeilen = [tuple(z) for z in s.db.execute("SELECT * FROM handgriffe")]
    assert zeilen and not any("quark" in str(wert) or "Geheimer" in str(wert) for z in zeilen for wert in z)


def test_oeffnen_und_lesen_erzeugen_keinen_eintrag(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    s.unterhaltung(u), s.unterhaltungen(), s.eingang(), s.wartet_auf_mich(), s.eintraege(unterhaltung=u)
    assert liste(s) == [] and s.db.execute("SELECT COUNT(*) FROM handgriffe").fetchone()[0] == 0
    with fehler("handgriff_art"):
        s.handgriff("oeffnen", u)  # Öffnen ist kein Handgriff
    assert liste(s) == []


def test_erledigt_wirkt_wie_bisher_und_ruecknahme_nimmt_beides_zurueck(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    eintrag = s.handgriff("erledigt", u)
    assert s.unterhaltung(u)["erledigt"] is True and len(liste(s)) == 1
    assert s.handgriff("erledigt", u)["id"] == eintrag["id"] and len(liste(s)) == 1  # zweimal dasselbe ändert nichts
    zurueck = s.handgriff_zuruecknehmen(eintrag["id"])
    assert zurueck["zurueckgenommen"] and s.unterhaltung(u)["erledigt"] is False
    assert liste(s) == [] and len(liste(s, zurueckgenommene=True)) == 1
    with fehler("handgriff_zurueck"):
        s.handgriff_zuruecknehmen(eintrag["id"])


def test_altes_abhaken_von_hand_wird_ebenfalls_protokolliert_und_zurueckgenommen(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    s.unterhaltung_erledigt(u, True)
    assert [e["art"] for e in liste(s)] == ["erledigt"]
    s.unterhaltung_erledigt(u, False)  # das ist selbst Rückgängig: kein neuer Eintrag, der alte ist zurückgenommen
    assert liste(s) == [] and len(liste(s, zurueckgenommene=True)) == 1


def test_neues_abhaken_loest_das_alte_ab(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example", faden="abl")["unterhaltung"]
    e1 = s.handgriff("erledigt", u)
    s.rohnachricht_aufnehmen(konto, {  # eine spätere eingehende Nachricht hebt das Abhaken von selbst auf
        "kennung": "<spaeter@test.example>", "unterhaltung": {"kennung": "abl", "art": "direkt"}, "zeit": "2026-12-20T10:00:00Z",
        "von": {"art": "mail", "wert": "anna@beirat.example"}, "an": [{"art": "mail", "wert": "robin@keller.example"}],
        "betreff": "Noch eine Frage", "text": "Erfundener Text"})
    assert s.unterhaltung(u)["erledigt"] is False
    e2 = s.handgriff("erledigt", u)
    assert e2["id"] != e1["id"] and [e["id"] for e in liste(s)] == [e2["id"]]  # e1 ist abgelöst
    with fehler("handgriff_zurueck"):
        s.handgriff_zuruecknehmen(e1["id"])
    assert s.unterhaltung(u)["erledigt"] is True  # die Rücknahme von e1 hebt e2 nicht auf
    s.handgriff_zuruecknehmen(e2["id"])
    assert s.unterhaltung(u)["erledigt"] is False


def test_ohne_unterhaltung_folgt_der_kanal_der_kennung(welt):
    s, _ = welt
    for kennung in ({"art": "mail", "wert": "neu@laden.example"}, {"art": "telefon", "wert": "+4915112345678"}):
        s.absender_persoenlich(kennung, True)
        eintrag = liste(s)[0]
        assert eintrag["absender"]["art"] == kennung["art"] and eintrag["kanal"] == kennung["art"]
        assert eintrag["unterhaltung"] is None and eintrag["konto"] is None and eintrag["betreff_muster"] == ""


def test_wirkungsloses_gegenteil_ist_kein_rueckgaengig(welt):
    s, konto = welt
    u = eingehend(s, konto, "info@laden.example")["unterhaltung"]
    kennung = {"art": "mail", "wert": "info@laden.example"}
    ohne = s.handgriff("nicht_persoenlich", u)  # nichts festgelegt: der Eintrag hat keine Wirkung
    s.absender_persoenlich(kennung, True)  # also kein Rückgängig davon, sondern ein neuer Eintrag
    alle = liste(s)
    assert [e["art"] for e in alle] == ["doch_persoenlich", "nicht_persoenlich"] and alle[1]["id"] == ohne["id"]
    s.handgriff_zuruecknehmen(alle[0]["id"])
    assert s.absender_persoenlich_liste() == []


def test_doch_persoenlich_legt_den_absender_fest_und_ruecknahme_hebt_es_auf(welt):
    s, konto = welt
    u = eingehend(s, konto, "info@laden.example")["unterhaltung"]
    eintrag = s.handgriff("doch_persoenlich", u)
    assert s.absender_persoenlich_liste() == [{"art": "mail", "wert": "info@laden.example"}]
    s.handgriff_zuruecknehmen(eintrag["id"])
    assert s.absender_persoenlich_liste() == [] and liste(s) == []


def test_absender_persoenlich_aufheben_ist_nicht_persoenlich_und_ruecknahme_stellt_wieder_her(welt):
    s, konto = welt
    eingehend(s, konto, "info@laden.example")
    kennung = {"art": "mail", "wert": "info@laden.example"}
    s.absender_persoenlich(kennung, False)  # nichts festgelegt, nichts geändert: kein Eintrag
    assert liste(s) == []
    s.absender_persoenlich(kennung, True)
    s.absender_persoenlich(kennung, False)  # nimmt das Doch persönlich zurück: der Eintrag ist zurückgenommen
    assert liste(s) == [] and len(liste(s, zurueckgenommene=True)) == 1
    s.absender_persoenlich(kennung, True)
    s.db.execute("UPDATE handgriffe SET zurueck = '2026-12-01T00:00:00Z'")  # Festlegung ohne gültigen Eintrag, z. B. alt
    s.absender_persoenlich(kennung, False)
    eintrag = liste(s)[0]
    assert eintrag["art"] == "nicht_persoenlich" and eintrag["absender"] == kennung
    s.handgriff_zuruecknehmen(eintrag["id"])
    assert s.absender_persoenlich_liste() == [kennung]


def test_doch_persoenlich_ohne_fremden_absender_geht_nicht(welt):
    s, konto = welt
    u = eingehend(s, konto, "robin@keller.example", ausgehend=True)["unterhaltung"]
    with fehler("handgriff_ohne_absender"):
        s.handgriff("doch_persoenlich", u)
    assert liste(s) == []


def test_nur_der_betreiber_und_nur_bekanntes(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.handgriff("wichtig", u, wer=wer)
    eintrag = s.handgriff("wichtig", u)
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.handgriff_zuruecknehmen(eintrag["id"], wer=wer)
    with fehler("unbekannt"):
        s.handgriff("wichtig", 999)
    with fehler("unbekannt"):
        s.handgriff_zuruecknehmen(999)
    for falsch in (None, 3, "", "Erledigt"):
        with fehler("handgriff_art"):
            s.handgriff(falsch, u)
    assert len(liste(s)) == 1


def test_ruecknahme_ohne_wirkung_markiert_nur_und_liste_filtert(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    a, b = s.handgriff("original_antworten", u), s.handgriff("spaeter", u, bis=bis_in(days=1))  # beide halten nur fest (wichtig wirkt seit #207)
    assert [e["id"] for e in liste(s)] == [b["id"], a["id"]]  # neueste zuerst
    assert [e["id"] for e in liste(s, art="original_antworten")] == [a["id"]] and [e["id"] for e in liste(s, unterhaltung=u)] == [b["id"], a["id"]]
    s.handgriff_zuruecknehmen(b["id"])
    assert [e["id"] for e in liste(s)] == [a["id"]]
    erste = s.handgriffe(anzahl=1)
    assert len(erste["handgriffe"]) == 1 and erste["weiter"] is None
    s.handgriff("stimmt_nicht", u)
    erste = s.handgriffe(anzahl=1)
    assert erste["weiter"] and [e["id"] for e in s.handgriffe(vor=erste["weiter"], anzahl=5)["handgriffe"]] == [a["id"]]


def test_unterhaltung_und_absender_weg_loescht_den_eintrag_nicht_unterhaltung(welt):
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    s.handgriff("wichtig", u)
    s.db.execute("DELETE FROM unterhaltungen WHERE id = ?", (u,))
    eintrag = liste(s)[0]
    assert eintrag["unterhaltung"] is None and eintrag["kanal"] == "mail" and eintrag["betreff_muster"]


def test_bestehende_datenbank_wird_ohne_verlust_migriert(tmp_path, monkeypatch):
    pfad = str(tmp_path / "alt.db")
    stufe = next(i for i, sql in enumerate(speicher_modul.SCHEMA) if "CREATE TABLE handgriffe" in sql)  # vor Stufe 25
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:stufe])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
        alt.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
        u = eingehend(alt, konto, "anna@beirat.example")["unterhaltung"]
        alt.unterhaltung_erledigt(u, True)
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == stufe
        vorher = {t: [tuple(z) for z in alt.db.execute(f"SELECT * FROM {t}")] for t in ("konten", "kennungen", "unterhaltungen", "nachrichten", "erledigt", "verlauf")}
        alt.schliessen()
    neu = Speicher(pfad)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) > stufe
    # Spätere Stufen hängen Spalten hinten an (z. B. nachrichten.automatisch, #286): verglichen wird, was vorher da war.
    assert {t: [tuple(z)[:len(v[0])] for z in neu.db.execute(f"SELECT * FROM {t}")] if v else [] for t, v in vorher.items()} == vorher
    assert neu.handgriffe() == {"handgriffe": [], "weiter": None}
    assert neu.unterhaltung(u)["erledigt"] is True
    neu.schliessen()


# ---- Später mit Wiedervorlage (#206) -------------------------------------------------------------------------------

def test_spaeter_setzen_traegt_bis_und_zeigt_die_marke(welt):  # AC-1
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    frueher(s)
    assert s.unterhaltung(u)["spaeter"] is None
    bis = (datetime.now(timezone.utc) + timedelta(days=3)).astimezone(timezone(timedelta(hours=1))).isoformat(timespec="seconds")
    eintrag = s.handgriff("spaeter", u, bis=bis)
    utc = regeln.zeitpunkt_lesen(bis)
    assert eintrag["art"] == "spaeter" and eintrag["bis"] == utc and eintrag["ohne_antwort"] is False
    assert s.db.execute("SELECT wirkung, bis, ohne_antwort FROM handgriffe WHERE id = ?", (eintrag["id"],)).fetchone()[:] == (1, utc, 0)
    assert s.unterhaltung(u)["spaeter"] == {"handgriff": eintrag["id"], "bis": utc, "ohne_antwort": False, "wieder_da": False}


@pytest.mark.parametrize("bis", [None, "morgen", "2026-13-40T10:00:00Z", "2027-01-05T10:00:00", 5, True,
                                 bis_in(hours=-1), bis_in(seconds=-1), bis_in(days=400)])
def test_spaeter_ohne_gueltiges_bis_wird_abgelehnt(welt, bis):  # AC-2
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    with fehler("handgriff_bis"):
        s.handgriff("spaeter", u, bis=bis)
    assert liste(s) == [] and s.unterhaltung(u)["spaeter"] is None


def test_spaeter_ohne_bis_und_bis_bei_anderer_art(welt):  # AC-2
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    with fehler("handgriff_bis"):
        s.handgriff("spaeter", u)
    for art in ARTEN:
        if art != "spaeter":
            with fehler("handgriff_bis"):
                s.handgriff(art, u, bis=bis_in(days=1))
    assert liste(s) == []
    assert s.handgriff("spaeter", u, bis=bis_in(days=364))["bis"]  # knapp ein Jahr geht


def test_ohne_antwort_nur_wenn_die_letzte_nachricht_ausgehend_ist(welt):  # AC-3
    s, konto = welt
    eingehend(s, konto, "anna@beirat.example", faden="oa")
    u = eingehend(s, konto, "anna@beirat.example", faden="oa")["unterhaltung"]
    with fehler("handgriff_ohne_antwort"):
        s.handgriff("spaeter", u, bis=bis_in(days=2), ohne_antwort=True)
    with fehler("handgriff_ohne_antwort"):
        s.handgriff("wichtig", u, ohne_antwort=True)
    with fehler("eingabe"):
        s.handgriff("spaeter", u, bis=bis_in(days=2), ohne_antwort="ja")
    assert liste(s) == []
    eingehend(s, konto, "anna@beirat.example", faden="oa", ausgehend=True)
    s.db.execute("UPDATE nachrichten SET zeit = '2026-12-30T10:00:00Z' WHERE richtung = 'ausgehend'")  # meine Antwort ist die letzte
    frueher(s)
    eintrag = s.handgriff("spaeter", u, bis=bis_in(days=2), ohne_antwort=True)
    assert eintrag["ohne_antwort"] is True and s.unterhaltung(u)["spaeter"]["ohne_antwort"] is True


def test_rueckkehr_wenn_bis_erreicht_ist(welt):  # AC-5
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    frueher(s)
    eintrag = s.handgriff("spaeter", u, bis=bis_in(days=2))
    s.db.execute("UPDATE handgriffe SET bis = ? WHERE id = ?", (bis_in(seconds=-1), eintrag["id"]))  # die Zeit ist um
    marke = s.unterhaltung(u)["spaeter"]
    assert marke["wieder_da"] is True and marke["handgriff"] == eintrag["id"]
    assert [e["id"] for e in liste(s)] == [eintrag["id"]]  # nichts wird von selbst eingetragen


def test_rueckkehr_bei_neuer_eingehender_nachricht_aber_nicht_bei_eigener(welt):  # AC-5
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example", faden="neu")["unterhaltung"]
    frueher(s)
    s.handgriff("spaeter", u, bis=bis_in(days=5))
    eingehend(s, konto, "anna@beirat.example", faden="neu", ausgehend=True)
    assert s.unterhaltung(u)["spaeter"]["wieder_da"] is False
    eingehend(s, konto, "anna@beirat.example", faden="neu")
    assert s.unterhaltung(u)["spaeter"]["wieder_da"] is True


def test_weiterer_handgriff_loest_das_spaeter_ab(welt):  # AC-6
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    frueher(s)
    alt = s.handgriff("spaeter", u, bis=bis_in(days=2))
    neu = s.handgriff("spaeter", u, bis=bis_in(days=9))  # ein erneutes Später ersetzt das alte
    assert s.unterhaltung(u)["spaeter"]["handgriff"] == neu["id"] and s.unterhaltung(u)["spaeter"]["bis"] == neu["bis"]
    assert [e["id"] for e in liste(s, art="spaeter")] == [neu["id"]]
    with fehler("handgriff_zurueck"):
        s.handgriff_zuruecknehmen(alt["id"])
    s.db.execute("UPDATE handgriffe SET bis = ? WHERE id = ?", (bis_in(seconds=-1), neu["id"]))
    assert s.unterhaltung(u)["spaeter"]["wieder_da"] is True
    erledigt = s.handgriff("erledigt", u)
    assert s.unterhaltung(u)["spaeter"] is None and s.unterhaltung(u)["erledigt"] is True
    assert [e["id"] for e in liste(s)] == [erledigt["id"]]
    assert [e["zurueckgenommen"] is not None for e in liste(s, art="spaeter", zurueckgenommene=True)] == [True, True]


def test_ruecknahme_des_spaeter(welt):  # AC-7
    s, konto = welt
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    frueher(s)
    eintrag = s.handgriff("spaeter", u, bis=bis_in(days=2))
    zurueck = s.handgriff_zuruecknehmen(eintrag["id"])
    assert zurueck["zurueckgenommen"] and zurueck["bis"] == eintrag["bis"] and s.unterhaltung(u)["spaeter"] is None
    with fehler("handgriff_zurueck"):
        s.handgriff_zuruecknehmen(eintrag["id"])


def test_fehlertexte_des_spaeter_in_beiden_sprachen():  # AC-9
    for code in ("handgriff_bis", "handgriff_ohne_antwort"):
        schluessel = "fehler." + code
        assert texte_de.TEXTE[schluessel] and texte_en.TEXTE[schluessel], schluessel
        assert texte.text("de", schluessel) != texte.text("en", schluessel)


def test_bestehende_datenbank_wird_ohne_verlust_auf_stufe_26_migriert(tmp_path, monkeypatch):  # AC-9
    pfad = str(tmp_path / "alt.db")
    assert "ohne_antwort" in speicher_modul.SCHEMA[25]  # Stufe 26; spätere Stufen (#182) laufen mit
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:25])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
        alt.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
        u = eingehend(alt, konto, "anna@beirat.example")["unterhaltung"]
        alt.handgriff("wichtig", u)
        alt.unterhaltung_erledigt(u, True)
        vorher = {t: [tuple(z) for z in alt.db.execute(f"SELECT * FROM {t}")] for t in ("unterhaltungen", "nachrichten", "erledigt", "handgriffe")}
        alt.schliessen()
    neu = Speicher(pfad)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
    nachher = {t: [tuple(z) for z in neu.db.execute(f"SELECT * FROM {t}")] for t in vorher}
    assert [z[:-2] for z in nachher.pop("handgriffe")] == vorher.pop("handgriffe")
    assert [z[:-2] for z in nachher.pop("unterhaltungen")] == vorher.pop("unterhaltungen")  # + gruppe_angaben (#404), gelesen (#591)
    assert [z[:-1] for z in nachher.pop("nachrichten")] == vorher.pop("nachrichten") and nachher == vorher  # + automatisch (#286)
    assert [(e["art"], e["bis"], e["ohne_antwort"]) for e in neu.handgriffe()["handgriffe"]] == [("erledigt", None, False), ("wichtig", None, False)]
    assert neu.unterhaltung(u)["spaeter"] is None and neu.unterhaltung(u)["erledigt"] is True
    neu.schliessen()


@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, konto = welt
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s)), s, konto


async def test_dienst_ruft_dieselben_methoden(dienst):
    client, s, konto = dienst
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    antwort = await client.post(f"/api/unterhaltungen/{u}/handgriff", json={"art": "wichtig"}, headers=MIT)
    assert antwort.status == 200
    eintrag = (await antwort.json())["handgriff"]
    assert eintrag["art"] == "wichtig" and liste(s)[0]["id"] == eintrag["id"]
    gelesen = await (await client.get("/api/handgriffe?art=wichtig", headers=MIT)).json()
    assert [e["id"] for e in gelesen["handgriffe"]] == [eintrag["id"]] and gelesen["weiter"] is None
    antwort = await client.post(f"/api/handgriffe/{eintrag['id']}/zurueck", json={}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["handgriff"]["zurueckgenommen"]
    assert (await (await client.get("/api/handgriffe", headers=MIT)).json())["handgriffe"] == []
    assert len((await (await client.get("/api/handgriffe?zurueckgenommene=1", headers=MIT)).json())["handgriffe"]) == 1
    # Falsche Eingaben und Pfade
    assert (await client.post(f"/api/unterhaltungen/{u}/handgriff", json={"art": "oeffnen"}, headers=MIT)).status == 400
    assert (await client.post(f"/api/unterhaltungen/{u}/handgriff", json={}, headers=MIT)).status == 400
    assert (await client.post(f"/api/unterhaltungen/{u}/handgriff", json={"art": "wichtig", "x": 1}, headers=MIT)).status == 400
    assert (await client.post("/api/unterhaltungen/9999/handgriff", json={"art": "wichtig"}, headers=MIT)).status == 404
    assert (await client.post(f"/api/handgriffe/{eintrag['id']}/zurueck", json={}, headers=MIT)).status == 400
    assert (await client.post("/api/handgriffe/9999/zurueck", json={}, headers=MIT)).status == 404
    assert (await client.get("/api/handgriffe?art=oeffnen", headers=MIT)).status == 400
    assert (await client.get("/api/handgriffe")).status in (401, 403)  # ohne Sitzung nichts


async def test_dienst_spaeter_mit_bis_und_ohne_antwort(dienst):  # AC-1, AC-2, AC-3, AC-7, AC-8, AC-9
    client, s, konto = dienst
    u = eingehend(s, konto, "anna@beirat.example")["unterhaltung"]
    frueher(s)
    pfad = f"/api/unterhaltungen/{u}/handgriff"
    for koerper, code in (({"art": "spaeter"}, "handgriff_bis"), ({"art": "spaeter", "bis": "bald"}, "handgriff_bis"),
                          ({"art": "wichtig", "bis": bis_in(days=1)}, "handgriff_bis"),
                          ({"art": "spaeter", "bis": bis_in(days=1), "ohne_antwort": True}, "handgriff_ohne_antwort")):
        for sprache in ("de", "en"):
            antwort = await client.post(pfad, json=koerper, headers=MIT | {"Accept-Language": sprache})
            assert antwort.status == 400
            assert await antwort.json() == {"fehler": code, "meldung": texte.text(sprache, "fehler." + code)}
    assert liste(s) == []
    bis = bis_in(days=2)
    antwort = await client.post(pfad, json={"art": "spaeter", "bis": bis, "ohne_antwort": False}, headers=MIT)
    assert antwort.status == 200
    eintrag = (await antwort.json())["handgriff"]
    assert eintrag["art"] == "spaeter" and eintrag["bis"] == bis and eintrag["ohne_antwort"] is False
    assert s.unterhaltung(u)["spaeter"] == {"handgriff": eintrag["id"], "bis": bis, "ohne_antwort": False, "wieder_da": False}
    s.handgriff("wichtig", u)
    gelesen = (await (await client.get("/api/handgriffe?zurueckgenommene=1", headers=MIT)).json())["handgriffe"]
    assert [(e["art"], e["bis"], e["ohne_antwort"]) for e in gelesen] == [("wichtig", None, False), ("spaeter", bis, False)]
    assert all({"bis", "ohne_antwort"} <= set(e) for e in gelesen) and "quark" not in str(gelesen) and "Geheimer" not in str(gelesen)
    assert (await client.post(f"/api/handgriffe/{eintrag['id']}/zurueck", json={}, headers=MIT)).status == 400  # schon abgelöst
    neu = (await (await client.post(pfad, json={"art": "spaeter", "bis": bis}, headers=MIT)).json())["handgriff"]
    assert (await client.post(f"/api/handgriffe/{neu['id']}/zurueck", json={}, headers=MIT)).status == 200
    assert s.unterhaltung(u)["spaeter"] is None
    zweite = await client.post(f"/api/handgriffe/{neu['id']}/zurueck", json={}, headers=MIT)
    assert zweite.status == 400 and (await zweite.json())["fehler"] == "handgriff_zurueck"


def _bereich_von(s, u) -> str:
    """In welchem Bereich des Eingangs die Unterhaltung steht (wartet, persoenlich_neu, rundschreiben, meldungen)."""
    b = s.bereiche()
    for name in ("wartet", "persoenlich_neu", "rundschreiben"):
        if u in {x["id"] for x in b[name]["unterhaltungen"]}:
            return name
    if u in {x["id"] for x in b["meldungen"]["braucht_dich"] + b["meldungen"]["nichts_zu_tun"]}:
        return "meldungen"
    return "nirgends"


def test_nicht_persoenlich_sortiert_den_ganzen_verlauf_sofort_zu_rundschreiben_auch_ohne_regel(welt):
    """#251, #382: Ohne festgelegten Absender wirkt der Handgriff trotzdem, für alle Unterhaltungen der Zeile (des Verlaufs);
    eine später beginnende Unterhaltung desselben Absenders ist wieder persönlich."""
    s, konto = welt
    u = eingehend(s, konto, "info@laden.example")["unterhaltung"]
    andere = eingehend(s, konto, "info@laden.example")["unterhaltung"]
    zeile = s.verlauf_vertreter(u)
    assert s.verlauf_vertreter(andere) == zeile
    assert _bereich_von(s, zeile) in ("wartet", "persoenlich_neu") and s.unterhaltung(u)["persoenlich"] == "direkt"
    h = s.handgriff("nicht_persoenlich", u)
    assert _bereich_von(s, zeile) == "rundschreiben"
    assert s.unterhaltung(u)["persoenlich"] is None and s.unterhaltung(andere)["persoenlich"] is None
    assert zeile in {x["id"] for x in s.unterhaltungen(persoenlich=False)["unterhaltungen"]}
    assert s.absender_persoenlich_liste() == []
    neu = s.rohnachricht_aufnehmen(konto, {
        "kennung": "<neu@test.example>", "unterhaltung": {"kennung": "faden-neu", "art": "direkt"}, "zeit": "2026-12-20T10:00:00Z",
        "von": {"art": "mail", "wert": "info@laden.example"}, "an": [{"art": "mail", "wert": "robin@keller.example"}],
        "betreff": "Neues Angebot", "text": "Erfundener Text."})["unterhaltung"]
    assert s.verlauf_vertreter(neu) == neu and _bereich_von(s, neu) in ("wartet", "persoenlich_neu")
    s.handgriff_zuruecknehmen(h["id"])  # Rückgängig holt beide zurück
    assert s.unterhaltung(u)["persoenlich"] == "direkt" and s.unterhaltung(andere)["persoenlich"] == "direkt"


def test_nicht_persoenlich_mit_festlegung_ruecknahme_stellt_beides_wieder_her(welt):
    s, konto = welt
    u = eingehend(s, konto, "info@laden.example")["unterhaltung"]
    s.handgriff("doch_persoenlich", u)
    h = s.handgriff("nicht_persoenlich", u)
    assert s.absender_persoenlich_liste() == [] and _bereich_von(s, u) == "rundschreiben"
    s.handgriff_zuruecknehmen(h["id"])
    assert s.absender_persoenlich_liste() == [{"art": "mail", "wert": "info@laden.example"}]
    assert _bereich_von(s, u) in ("wartet", "persoenlich_neu")


def test_doch_persoenlich_geht_dem_einzelnen_nicht_persoenlich_vor(welt):
    s, konto = welt
    u = eingehend(s, konto, "info@laden.example")["unterhaltung"]
    s.handgriff("nicht_persoenlich", u)
    s.handgriff("doch_persoenlich", u)
    assert _bereich_von(s, u) in ("wartet", "persoenlich_neu") and s.unterhaltung(u)["persoenlich"] is not None


def nur_automatisch(s, konto):
    """Eine Unterhaltung, in der es nur automatische Nachrichten gibt (eine Meldung eines Dienstes, #360)."""
    ich, er = {"art": "mail", "wert": "robin@keller.example"}, {"art": "mail", "wert": "dienst@monitoring.example"}
    nr = next(_NR)
    return s.rohnachricht_aufnehmen(konto, {
        "kennung": f"<a{nr}@test.example>", "unterhaltung": {"kennung": "meldung-360", "art": "automatisch", "titel": "Nachtlauf fehlgeschlagen"},
        "zeit": "2026-12-05T10:00:00Z", "von": er, "an": [ich], "betreff": "Fehler im Nachtlauf", "text": "Erfundene Meldung",
        "automatisch": True})["unterhaltung"]


def test_erledigt_an_einer_meldung_ohne_zaehlende_nachricht_wirkt_und_kein_absturz(welt):
    """#360: Gibt es nur automatische Nachrichten, fehlt die zählende letzte; das war ein TypeError (500). Jetzt bezieht sich
    Erledigt auf die letzte Nachricht überhaupt, die Meldung verlässt „Braucht dich“, eine neue Meldung holt sie zurück."""
    s, konto = welt
    u = nur_automatisch(s, konto)
    assert u in braucht(s)
    assert s.unterhaltung(u)["erledigt"] is False
    eintrag = s.handgriff("erledigt", u)
    assert s.unterhaltung(u)["erledigt"] is True
    assert u not in braucht(s)
    s.handgriff_zuruecknehmen(eintrag["id"])
    assert u in braucht(s)
    s.unterhaltung_erledigt(u, True)
    meldung_nachtrag(s, konto, "meldung-360")
    assert u in braucht(s)
    with fehler("wartend_nicht_moeglich"):
        s.unterhaltung_wartend(u, True)  # fachliche Antwort statt Absturz
    for art in ("wichtig", "doch_persoenlich", "nicht_persoenlich", "stimmt_nicht", "original_antworten"):
        s.handgriff(art, u)  # die übrigen Knöpfe funktionieren
    s.handgriff("spaeter", u, bis=bis_in(days=2))


def braucht(s):
    """Nummern der Meldungen, die „Braucht dich“ hätten: seit #716 nur noch im Bereich, nie in der Inbox."""
    b = s.bereiche()
    meldungen = {x["id"] for x in b["meldungen"]["braucht_dich"]}
    assert not meldungen & {x["id"] for x in b["ordnung"]["neueste"]["unterhaltungen"]}
    return meldungen


def meldung_nachtrag(s, konto, faden):
    ich, er = {"art": "mail", "wert": "robin@keller.example"}, {"art": "mail", "wert": "dienst@monitoring.example"}
    s.rohnachricht_aufnehmen(konto, {
        "kennung": "<neu@test.example>", "unterhaltung": {"kennung": faden, "art": "automatisch", "titel": "Nachtlauf fehlgeschlagen"},
        "zeit": "2026-12-06T10:00:00Z", "von": er, "an": [ich], "betreff": "Fehler im Nachtlauf", "text": "Noch eine", "automatisch": True})


async def test_dienst_erledigt_an_meldung_ohne_zaehlende_nachricht(dienst):
    client, s, konto = dienst
    u = nur_automatisch(s, konto)
    antwort = await client.post(f"/api/unterhaltungen/{u}/handgriff", json={"art": "erledigt"}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["handgriff"]["art"] == "erledigt"
