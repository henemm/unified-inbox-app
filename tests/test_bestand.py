"""Automatischen Bestand entfernen (#718): Was vor #704 aufgenommen wurde und der Eingang heute ablehnt, geht; im Zweifel bleibt es.
Alle Daten sind erfunden."""
import sqlite3
from contextlib import closing

import pytest

from inbox import bestand
from inbox.regeln import Fehler
from inbox.speicher import Speicher

from test_automatisch_ablehnen import anzahl, mail

pytestmark = pytest.mark.ablehnen
ICH = "robin@keller.example"
IDA = "ida.sommer@sommer-familie.example"


@pytest.fixture
def post(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH})
    return speicher, konto["id"]


def frueher(s, konto, roh) -> int:
    """Nimmt eine Nachricht auf wie vor #704; Antwort: ihre Unterhaltung."""
    s.automatisches_ablehnen = False
    try:
        ergebnis = s.rohnachricht_aufnehmen(konto, roh)
    finally:
        del s.automatisches_ablehnen
    assert ergebnis["aufgenommen"]
    return ergebnis["unterhaltung"]


def letzte(s, konto) -> int:
    """Etwas Persönliches mit der höchsten Nummer, damit diese Regel die Fälle davor nicht berührt."""
    return frueher(s, konto, mail(59, von="jonas@werkstatt-falk.example", betreff="Umbau", text="Hallo Robin, passt Montag?"))


def nummern(s) -> set:
    return {z[0] for z in s.db.execute("SELECT id FROM unterhaltungen")}


def grund(s, u) -> str:
    """Warum eine einzelne Unterhaltung bleibt (sie muss die einzige gehaltene sein)."""
    ergebnis = bestand.pruefen(s)
    assert u not in dict(ergebnis["entfernen"]) and sum(ergebnis["gehalten"].values()) == 1
    return next(iter(ergebnis["gehalten"]))


RUND = dict(von="news@laden.example", betreff="Angebote der Woche", text="Nur heute 20 Prozent", art="rundschreiben")
AUTO = dict(von="noreply@bahnhof.example", betreff="Ihre Buchung", text="Danke für die Buchung.", art="automatisch", automatisch=True)


@pytest.mark.parametrize("roh, regel", [
    (RUND, "rundschreiben"), (AUTO, "automatisch"), ({}, "sicherheit"),
    (dict(betreff="Ihr Bestätigungscode", text="482913 ist Ihr Code für die Anmeldung."), "einmalcode"),
    (dict(von=ICH, betreff="Sicherung erledigt", text="Alles gesichert.", art="an_mich"), "an_mich"),
])
def test_was_der_eingang_ablehnt_geht_und_kommt_nicht_wieder(post, roh, regel):
    s, konto = post
    weg = frueher(s, konto, mail(1, **roh))
    bleibt = letzte(s, konto)
    ergebnis = bestand.entfernen(s)
    assert ergebnis["entfernen"] == [(weg, regel)] and ergebnis["nachrichten"] == 1
    assert nummern(s) == {bleibt} and anzahl(s, "nachrichten") == 1
    assert s.rohnachricht_aufnehmen(konto, mail(1, **roh))["grund"] == "automatisch"  # der nächste Abruf holt es nicht zurück
    assert bestand.entfernen(s)["entfernen"] == [] and s.db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_sms_ohne_nummer_geht_und_die_nachricht_eines_menschen_bleibt(speicher):
    s, konto = speicher, speicher.konto_anlegen({"kanal": "imessage", "kurzname": "imessage", "bezeichnung": "iMessage"})["id"]

    def sms(nr, art, wert, text):
        return {"kennung": f"sms-{nr}", "unterhaltung": {"kennung": wert, "titel": "", "art": "direkt", "beteiligte": [{"art": art, "wert": wert}]},
                "zeit": f"2026-12-29T10:0{nr}:00+01:00", "richtung": "eingehend", "von": {"art": art, "wert": wert}, "text": text}
    weg = frueher(s, konto, sms(1, "imessage", "SignDienst", "Ihre SignDienst TAN: 123456"))
    frueher(s, konto, sms(2, "imessage", "SignDienst", "Ihr Paket kommt heute"))
    bleibt = frueher(s, konto, sms(3, "telefon", "+4915112345678", "Bin gleich da"))
    assert bestand.entfernen(s)["entfernen"] == [(weg, "sms_ohne_nummer")] and nummern(s) == {bleibt}


def test_pruefen_aendert_nichts(post):
    s, konto = post
    frueher(s, konto, mail(1, **RUND)), letzte(s, konto)
    vorher = list(s.db.iterdump())
    assert len(bestand.pruefen(s)["entfernen"]) == 1 and list(s.db.iterdump()) == vorher


# ---- Angelernte Filter ----------------------------------------------------------------------------------------------

def test_filter_trifft_den_bestand_und_ueberlebt_das_entfernen(post):
    s, konto = post
    verein = dict(von="info@verein-beispiel.example", betreff="Sommerfest", text="Liebe Mitglieder, wir laden ein.")
    weg = frueher(s, konto, mail(1, **verein))
    letzte(s, konto)
    griff = s.handgriff("nicht_persoenlich", weg)
    s.regel_anlegen(griff["id"], {"art": "mail", "wert": verein["von"]})
    assert bestand.entfernen(s)["entfernen"] == [(weg, "filter")]
    assert s.rohnachricht_aufnehmen(konto, mail(2, **verein))["grund"] == "automatisch"


def test_filter_laesst_eine_antwort_auf_unbekanntes_stehen(post):
    s, konto = post
    weg = frueher(s, konto, mail(1, von="team@reisen-beispiel.example", betreff="Re: Anfrage", text="Gern!", verweise=["<fehlt@beispiel.example>"]))
    letzte(s, konto)
    s.regel_muster_anlegen({"art": "domain", "wert": "reisen-beispiel.example"})
    assert grund(s, weg) == "verweis_unbekannt"


# ---- Schutz ---------------------------------------------------------------------------------------------------------

def test_bestaetigter_kontakt_bleibt(post):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    s.person_anlegen({"name": "Laden", "kennungen": [{"art": "mail", "wert": RUND["von"]}]})
    assert grund(s, u) == "bestaetigter_kontakt"


def test_abwesenheitsnotiz_im_eigenen_faden_bleibt(post):
    s, konto = post
    u = frueher(s, konto, mail(1, von=ICH, betreff="Termin", text="Passt Freitag?", an=[{"art": "mail", "wert": IDA}]))
    frueher(s, konto, mail(2, von=IDA, betreff="Automatische Antwort: Termin", art="automatisch", text="Nicht im Büro.",
                           verweise=["<m1@beispiel.example>"], automatisch=True))
    letzte(s, konto)
    assert bestand.pruefen(s)["entfernen"] == [] and u in nummern(s)


def test_wem_ich_geschrieben_habe_dessen_automatisches_bleibt(post):
    s, konto = post
    frueher(s, konto, mail(1, von=ICH, betreff="Frage", text="Hallo", an=[{"art": "mail", "wert": AUTO["von"]}]))
    u = frueher(s, konto, mail(2, **AUTO))
    letzte(s, konto)
    assert grund(s, u) == "angeschrieben"


def test_als_persoenlich_festgelegter_absender_bleibt(post):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    s.absender_persoenlich({"art": "mail", "wert": RUND["von"]}, True)
    assert grund(s, u) == "schutz_des_eingangs"


@pytest.mark.parametrize("art, mehr, name", [("doch_persoenlich", {}, "schutz_des_eingangs"), ("wichtig", {}, "wichtig"),
                                             ("spaeter", {"bis": "2027-01-04T08:00:00+01:00"}, "spaeter")])
def test_handgriffe_des_betreibers_halten(post, art, mehr, name):
    s, konto = post
    u = frueher(s, konto, mail(1, **RUND))
    letzte(s, konto)
    s.handgriff(art, u, **mehr)
    assert grund(s, u) == name


def test_gepflegter_kontakt_bleibt_auch_unbestaetigt(post):
    s, konto = post
    u = frueher(s, konto, mail(1))  # Sicherheitsmeldung der Art „direkt“: Der Dienst hat dazu selbst einen Kontakt angelegt
    letzte(s, konto)
    assert dict(bestand.pruefen(s)["entfernen"]) == {u: "sicherheit"} and bestand.pruefen(s)["mit_kontakt"]["regeln"] == {"sicherheit": 1}
    person = s.db.execute("SELECT person_id FROM kennungen WHERE wert = 'konto@kontoschutz.example'").fetchone()[0]
    s.db.execute("UPDATE personen SET notiz = 'Zugang gehört Ida' WHERE id = ?", (person,))
    assert grund(s, u) == "gepflegter_kontakt" and bestand.pruefen(s)["mit_kontakt"]["gehalten"] == {"gepflegter_kontakt": 1}


def test_gruppe_bleibt(speicher):
    s, konto = speicher, speicher.konto_anlegen({"kanal": "imessage", "kurzname": "imessage", "bezeichnung": "iMessage"})["id"]
    g = s.gruppe_melden(konto, {"kennung": "g1", "titel": "Nachbarn"})
    s.gruppe_waehlen(g["id"] if isinstance(g, dict) else g, True)
    s.rohnachricht_aufnehmen(konto, {"kennung": "g-1", "unterhaltung": {"kennung": "g1", "titel": "Nachbarn", "art": "gruppe"},
                                     "zeit": "2026-12-29T10:00:00+01:00", "richtung": "eingehend",
                                     "von": {"art": "imessage", "wert": "SignDienst"}, "text": "Ihre TAN: 123456"})
    assert anzahl(s, "nachrichten") == 1 and bestand.pruefen(s)["entfernen"] == []


def test_gemischter_faden_bleibt_ganz(post):
    s, konto = post
    u = frueher(s, konto, mail(1, von="buero@praxis-falk.example", betreff="Automatische Antwort: Termin", text="Wir sind im Urlaub.",
                               art="automatisch", automatisch=True))
    assert frueher(s, konto, mail(2, von="buero@praxis-falk.example", betreff="Ihr Termin", text="Freitag passt, bis dann!",
                                  verweise=["<m1@beispiel.example>"])) == u
    letzte(s, konto)
    assert grund(s, u) == "nicht_jede_nachricht"
    bestand.entfernen(s)
    assert anzahl(s, "nachrichten") == 3


def test_hoechste_nummer_bleibt_damit_nummern_nicht_neu_vergeben_werden(post):
    s, konto = post
    weg, hoechste = frueher(s, konto, mail(1, **RUND)), frueher(s, konto, mail(2, **AUTO))
    assert bestand.entfernen(s)["gehalten"] == {"hoechste_nummer": 1} and nummern(s) == {hoechste} and weg != hoechste


# ---- Abhängiges und Zurückholen --------------------------------------------------------------------------------------

@pytest.fixture
def datei(tmp_path):
    """Eine Datenbank als Datei mit je einer Unterhaltung, die geht (samt Bewertung, Anhang, Erledigt), und einer, die bleibt."""
    s = Speicher(str(tmp_path / "inbox.sqlite"))
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": ICH})
    weg = frueher(s, konto, mail(1, **RUND, anhaenge=[{"name": "angebot.pdf", "art": "application/pdf", "groesse": 10}]))
    zweite = frueher(s, konto, mail(2, **AUTO))
    bleibt = letzte(s, konto)
    n = s.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ?", (weg,)).fetchone()[0]
    s.bewertung_setzen(weg, {"kurzfassung": "Werbung", "einschaetzung": "rundschreiben", "wichtig": False, "grund": "Werbung", "kernpunkte": []},
                       [n])
    s.handgriff("erledigt", zweite)
    yield s, konto, weg, zweite, bleibt, str(tmp_path / "bis-20270129.sqlite")
    s.schliessen()


def sichern(s, ziel):
    with closing(sqlite3.connect(ziel)) as z:
        s.db.backup(z)


INHALT = ("unterhaltungen", "nachrichten", "empfaenger", "anhaenge", "beteiligte", "verweise", "signaturen", "erledigt", "bewertungen",
          "bewertung_belege", "bewertung_unterhaltungen", "handgriffe", "extrakte", "kennungen", "personen")


def inhalt(s) -> dict:
    return {t: sorted(map(repr, map(tuple, s.db.execute(f"SELECT * FROM {t}")))) for t in INHALT}


def test_zurueckholen_stellt_den_vorigen_stand_her_und_laesst_neues_stehen(datei):
    s, konto, weg, zweite, bleibt, sicherung = datei
    vorher = inhalt(s)
    assert vorher["bewertungen"] and vorher["anhaenge"] and vorher["erledigt"]
    sichern(s, sicherung)
    assert {u for u, _ in bestand.entfernen(s)["entfernen"]} == {weg, zweite}
    assert not s.suche("Angebote")["treffer"] and anzahl(s, "bewertungen") == anzahl(s, "erledigt") == anzahl(s, "anhaenge") == 0
    assert bestand.zurueckholen(s, sicherung) == {"unterhaltungen": 2, "nachrichten": 2}
    assert inhalt(s) == vorher and s.suche("Angebote")["treffer"]
    assert bestand.zurueckholen(s, sicherung) == {"unterhaltungen": 0, "nachrichten": 0}
    # noch einmal, mit Neuem dazwischen und nur eine der beiden
    bestand.entfernen(s)
    neu = frueher(s, konto, mail(58, von=IDA, betreff="Fest", text="Kommst du?"))
    assert bestand.zurueckholen(s, sicherung, [zweite]) == {"unterhaltungen": 1, "nachrichten": 1}
    assert nummern(s) == {zweite, bleibt, neu} and s.db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_zurueckholen_neben_wieder_eingetroffenem_und_vergebenen_nummern(datei):
    s, konto, weg, zweite, bleibt, sicherung = datei
    sichern(s, sicherung)
    bestand.entfernen(s)
    s.db.execute("DELETE FROM unterhaltungen WHERE id = ?", (bleibt,))  # alle Nummern frei: Neues bekommt die alten
    neu = frueher(s, konto, mail(58, von=IDA, betreff="Fest", text="Kommst du?"))
    assert neu == weg
    wieder = frueher(s, konto, mail(2, **AUTO))
    assert bestand.zurueckholen(s, sicherung) == {"unterhaltungen": 2, "nachrichten": 1}
    je = {tuple(z) for z in s.db.execute("SELECT n.betreff, u.titel, u.anzahl FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id")}
    assert je == {("Fest", "Fest", 1), (RUND["betreff"], RUND["betreff"], 1), (AUTO["betreff"], AUTO["betreff"], 1)} and wieder in nummern(s)


def test_zurueckholen_mit_falscher_datei_aendert_nichts(datei, tmp_path):
    s, _, weg, _, _, sicherung = datei
    sichern(s, sicherung)
    bestand.entfernen(s)
    vorher = inhalt(s)
    (tmp_path / "text.txt").write_text("keine Datenbank, nur Text")
    sichern(s, str(tmp_path / "nachher.sqlite"))  # eine Sicherung, in der schon alles fehlt
    for falsch in ("fehlt.sqlite", "text.txt", "nachher.sqlite"):
        with pytest.raises(Fehler):
            bestand.zurueckholen(s, str(tmp_path / falsch))
    with pytest.raises(Fehler):
        bestand.zurueckholen(s, sicherung, [weg, 999])
    assert inhalt(s) == vorher


def test_scheitert_etwas_bleibt_alles(datei, monkeypatch):
    s, *_ = datei
    vorher = inhalt(s)
    echt, rufe = s._nachrichten_loeschen, []

    def bricht(nummer):
        rufe.append(nummer)
        if len(rufe) == 2:
            raise RuntimeError("Abbruch")
        return echt(nummer)
    monkeypatch.setattr(s, "_nachrichten_loeschen", bricht)
    with pytest.raises(RuntimeError):
        bestand.entfernen(s)
    assert len(rufe) == 2 and inhalt(s) == vorher


def test_befehl_nennt_nur_zahlen(datei):
    s, *_, sicherung = datei
    sichern(s, sicherung)
    pruefen, entfernen = bestand.kommando(s, ["pruefen"]), bestand.kommando(s, ["entfernen"])
    assert "Zu entfernen: 2 (" in pruefen and "rundschreiben 1" in pruefen and "2 mit 2 Nachrichten entfernt" in entfernen
    assert "laden.example" not in pruefen + entfernen and "Angebote" not in pruefen + entfernen
    assert bestand.kommando(s, ["zurueckholen", sicherung]).startswith("2 Unterhaltungen mit 2 Nachrichten")
    for falsch in ([], ["zurueckholen"], ["zurueckholen", sicherung, "x"], ["entfernen", "alles"]):
        with pytest.raises(SystemExit):
            bestand.kommando(s, falsch)
